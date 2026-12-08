# The rig reference: design pass after use (T013)

*Written on 2026-12-01 between 3:20 and 3:25 PM (the clock was read) by an Architect of session
SCBOT-1. The captures were taken from 3:08 to 3:20 PM from the tree at `b3aa42d`, with `web/`
unchanged at the time (`git status` was empty for `dashboard/web`). Two Workers were starting on
`web/` meanwhile: a later look may differ.*

## What this is for, and what it is not

The rig reference section (BUILD-HISTORY §4 item 18) is built, in use, and shown on the side monitor since
2026-11-30 (portrait 1080x1920; with the terminal on, its band is 480 px at the bottom). Reviews left
rough spots, and five layout questions of 2026-11-28 were never answered (BUILD-HISTORY, "Questions waiting
for the user", row 9). This file decides each rough spot, settles or re-asks the five questions,
and gives a Worker a brief to build what is decided.

It does not change what any control does, the section's look (Avionics, unchanged), Find or its
actions list (C1, C2), or any other view. The user's words that set the section: "for both
portrait/landscape modes, can i get a tab or section that i can select/switch to with the mouse ...
that shows the reference cards for the moza rig? ... ill let u sort that out, like a quick
reference section". The layout is ours to propose and the user's to approve (`SCBOT.md`, "How I
work"); three proposals below change what the user sees, so they go to the user first (Questions).

## Where it stands

- **Designed here, not built:** decisions D1 to D8 below. The user answered Q1 to Q3 on
  2026-12-01, about 4 PM, each as recommended (Q1 yes, Q2 yes, Q3 keep), so D1 to D3 are built as
  written.
- **Captured:** 360 captures and 648 measured states of the section as built, and 102 captures of
  prototypes laid over the real page with CSS rules (nothing in `web/` was changed). All in the
  git-ignored `data/design/rig/pass/`, listed in its `index.html`.
- **Next:** a Worker builds from "Brief for a Worker" at the end of this file, with the answers
  written into it.

## How it was seen

A test instance as the page tests start one (`test_page_browser.Scene`: `run_a.log` moved to now at
the ARC-L4 field, so the live views show Mining; the terminal's stand-in; a played telemetry stream
seated in a Golem at 186 m/s, so the ship band shows as it does in a ship), headless Edge, the
reference opened with the switcher, then every page under every filter. Shapes: the side monitor
1080x1920 with the terminal off (`side-off`) and on (`side-on`); the main-screen window 1920x1080
off (`main-off`) and on (`main-on`); the small tabs 1280x720 and 820x1000, each off and on. Dark
look all shapes; light look the four main shapes under Flight and Mining; the dark look again
without the band (measured only). Scripts: `.claude/scbot/notes/T013/scripts/` (`cap_pass.py`
measures and captures, `cap_proto.py` lays a prototype over the page with CSSOM rules, which the
page's content policy allows, `summarize.py`, `sheets_index.py`, `cap_soft.py`).

Measured in every state: the view's overflow; the rows out of sight beside the diagram and the
pixels hidden; the diagram's drawn scale; the smallest gap between two drawn numbers; type under
18 px (the page tests' `SMALL_TYPE`); hints cut with an ellipsis; and the art's own raster text,
its ink height on the PNG times the drawn scale, given as the type size it equals (cap height 0.70
em). **[seen 2026-12-01]** unless marked.

### The section as built, the figures that decide

View region sizes with the band: side-off 1080x1618, side-on 1080x1138, main-off 1920x891, main-on
1140x891, the 1280 tab 1280x418 (off) and 755x418 (on), the 820 tab 820x586 (off) and 820x336 (on).
Without the band each is about 97 px (portrait) or 53 px (landscape) taller.

| Page | side-off scale | side-on scale | main-off scale | main-on scale | Rows out of sight (Flight / Mining / Salvage) |
| --- | --- | --- | --- | --- | --- |
| Grip front | 1.47 | 1.18 | 1.40 to 1.55 | 1.28 | side-on 0 / 1 / 1 (20, 52 px); main-on 6 / 7 / 8 (227 to 279 px); elsewhere 0 |
| Grip side | 2.00 | 1.69 | 2.00 | 1.83 (1.28 under All) | 0 |
| Base | 1.95 | **0.99** (41 % of its pane drawn) | 1.40 | 1.07 | 0 |
| Keypad | 2.00 | 2.00 | 2.00 | 2.00 | 0 |
| Dials | 2.00 | 1.74 | 2.00 | 1.61 | 0 |
| Levers | 2.00 | 1.24 | 1.76 | 1.35 | 0 |
| Right module | 2.00 | 1.34 | 1.71 to 1.89 | 1.46 | 0 |
| Left module | 2.00 | 1.58 | 2.00 | 1.71 | 0 |

- **No type under 18 px and no view overflow** in any of the 648 states, both looks, with and
  without the band. Under All, Grip front scrolls in every shape (4 to 11 rows): the designer
  accepted that (each variant takes a line), and it stays accepted.
- Without the band, side-on Grip front fits under all three filters; the band's two lines in
  portrait (97 px) are what push one row out under Mining and Salvage.
- **Numbers that touch or overlap:** right module 49 / 51, 0.2 px apart side-on and 1.6 main-on;
  grip side 22 / 24 (the rocker's boxes) overlap by 0.5 px main-on under All, because the rows took
  width from the diagram past what the boxes allow (the floor counts round numbers only); levers
  32 / 33 3.5 px side-on. Elsewhere 4 px or more.
- **The small tabs:** diagrams at 0.39 (grip front, 1280 off) to 1.3, numbers piled on each other
  (gaps down to -18 px), and on the 1280 tab with the terminal off the large type of the roomy
  landscape shape in a region 418 px high, 19 of 22 grip-front rows out of sight
  (`shots/dark-bandon_tab1280-off_grip_front_mining.png`). The floor is applied only when the rows
  take width from the diagram, never when the region itself is too small.
- **The art's raster text,** as type size equivalent: keypad A1 to A4 20 px wherever it is drawn
  at 2x (all four shapes); the knob's 1 to 5 13.8 (main-on) to 17.1 (at 2x); levers axis words
  17.7 side-on, 19 to 29 elsewhere; levers detent engravings (0 to FULL, DOWN, ARMED) 10.6 to 17;
  base "Slider" and "Dial" 16.9 side-on, 18 to 33 elsewhere; captions in the image ("Right Module",
  "Left Module") 19 to 29; left module X and Y 20 to 26.

## Decisions

Each says what changes, exactly, or why it stays. "Mine" marks a decision this pass made, open to
change; the questions are the user's.

### D1. Grip front scrolls with the terminal on: rows that do nothing in the mode take one line (waits on Q2)

Under Mining or Salvage, a row the mode does not use (`rr--quiet`: gray) keeps its place and its
number but takes one line: its job text on one line, cut with an ellipsis; its hint ("Left hat →")
and its mode tag ("SCAN ONLY", "MISSILE ONLY") not drawn. An opened row (`rr--sel`) shows them whole,
as now. Rows that act in the mode, and every row under Flight and All, are unchanged.

- Measured with a prototype (`proto/quiet_line_*`): side-on Grip front 0 rows out under Flight,
  Mining and Salvage, band on; main-on Mining 7 to 3, Salvage 8 to 6.
- **main-on under Flight keeps scrolling** (6 rows, 227 px) and that is accepted (mine): it is the
  main-screen window with the terminal, not the side monitor; "More below" shows, and a number
  clicked on the diagram brings its row into view. Taking every hint off Grip front's rows as well
  ("tight", `proto/quiet_tight_*`) still left 4 rows out, at the cost of the hints the user reads.
- Considered and rejected: dropping the feed line or the ship band under the reference (a row or
  two in main-on; the band was kept with the reference on purpose in 6b-C); shortening the screen
  wording (it is the generator's `Screen`, worded after the game's labels); splitting Grip front
  into two pages (a tenth tab in a row that already holds nine in 1,060 px).

*As built since T395 (2026-12-07):* the job of a row that does nothing in the mode is no longer held
on one line and cut (DECISIONS RG-7): it takes one line where it fits and more lines where it does not,
whole; the row still leaves out its hint and its mode tag, and its title is its job. Under Mining
js1-17 and js1-19 now take two lines in the four main shapes, one line at 1280x720 and 820x1000
with the terminal on, and three at 820x1000 with it off. The layout search was not changed: it measures
the taller rows as they are. On the side monitor with the terminal and the band on Grip front keeps
every row in sight under Mining and Salvage (drawn at 1.128x, was 1.177x); on the main screen with
the terminal on its list scrolls by one or two more rows under Mining and Salvage, and with a 48 px
alert on the side monitor Salvage leaves 16 px of a row out: the user chose whole words with the
list scrolling (Dec 7). Measured on 336 states before and after (T407).

### D2. Each page in the arrangement that draws its diagram largest (waits on Q1)

In the terminal-on arrangement (either orientation; the only one where it was measured), `fit()`
also lays the page out **stacked**: the diagram above, the rows under it, in two columns when the
region is at least 900 px wide (one below that). It keeps the stacked arrangement when its scale is
at least 10 % larger than side by side and every row is in sight, otherwise side by side. The 10 %
keeps a page where it is on a small difference.

*As built (T144 and its fix round after review T148, 2026-12-01), with the lead's Q-C:* one layout
per page and room for every filter. A page stacks when, every row in sight under each of Flight,
Mining and Salvage, stacking draws it at least 1.10 times larger than side by side under its best
filter and no smaller under its worst; the stacked diagram is drawn at its worst filter's scale.

- Measured (`proto/stack_all_*`, band on, side-on, side by side then stacked): grip side 1.69 to
  1.90 (as built: 1.83x against 1.69x beside, about 8 %, drawn at Flight's scale; 1.90 was Mining's), base 0.99 to 1.64, levers 1.24 to 1.83, right module 1.34 to 1.67, left module 1.58 to 2.00;
  dials 1.74 to 1.78 and keypad 2.00 to 2.00 (stay beside); grip front 1.18 to 0.84 (stays). In
  main-on stacking lost on every page (base 1.07 to 0.97), so nothing changes there. With the
  terminal off nothing changes: side-off is already stacked, and main-off keeps its 40 / 60 split
  (stacking there was not measured; its diagrams are 1.40 to 2.00 already).
- So on the side monitor with the terminal on, five pages draw above their rows and three beside.
- **Stacked rows:** a hint is never cut with an ellipsis; one that does not fit beside its job goes
  on a line of its own, whole (as `.rr__h--dir` does). The page's notes go under the rows where they
  fit (as `.rnote--rows`), never under the diagram.

  *As built since T395 (2026-12-07):* this is now every row's rule, beside or above, in a part's page
  and in Find's control list (DECISIONS RG-7): a name sits on its job's line when it is whole there,
  else on a line of its own, and a name wider than the row's whole line wraps; none is cut (before,
  one stayed beside its job while 7em were free there and was cut when it was wider). The layout
  search was not changed and sees the rows as drawn: no page changed its arrangement; Grip front is
  drawn 2.7 to 4.2 % smaller in portrait and Dials 4.1 % on the main screen with the terminal on and
  the band off. With a 120 px alert on the side monitor (terminal and band on), or the pick bar with a
  48 px alert, Dials is drawn 8.2 % smaller (1.742x to 1.599x), under the 10 % line; with an 80 px
  alert there Grip front keeps 20 of 22 rows in sight under Salvage (21 before) and 12 under All (13
  before), covered by the user's \"Whole words, list scrolls\" (Dec 7) by the lead's ruling.
- **The choice holds while the page is looked at:** it is made when the page is drawn for a region
  size and a filter, and kept in the section's state for that page, filter and size. Opening a row,
  pointing, or a message from the service never changes it; only a new region size or filter does.
  Without this, opening a row on Base could flip it under the pointer.
- This is also what fixes Base drawn small (0.99 to 1.64), the Levers crowding in the side monitor's
  shape (32 / 33 from 3.5 to 18.6 px) and the right module's boxes there (49 / 51 from 0.2 to 4 px).

### D3. The 13 dim numbers on Levers stay (Q3 asks)

Under D2 they have room on the side monitor (gap 18.6 px stacked side-on, 17 to 20 px in side-off
and main-off); main-on keeps 6.4 px. A dim dashed number is the section's one mark for "unbound",
the same as in the rows, and it says which button a detent is. Prototypes of the other two ways
(`q_unbound_levers.png`) show that hiding a number is not free: the art's own disc is solid ink, so
the page must cover it, and the cover reads as a hollow ring (B, C).

### D4. The floor holds in every arrangement (mine)

Today the floor (`p.floor`: the largest of `RIG_ART_MIN`, `scale_18`, and the scale at which the
closest two round numbers keep `RIG_DISC_GAP`) only stops the rows from taking width. It becomes a
rule of the drawing:

- **Bound numbers only set the floor.** Two round numbers keep `RIG_DISC_GAP` (14 px), as now; two
  boxes (a switch position or a rocker) keep a new `RIG_BOX_GAP` = 3 px (they are drawn side by side
  in the art); a number that is unbound only has to keep 2 px from any other (it never sets the
  floor beyond that). Levers' 32 / 33 are both unbound: 27 source px apart, they need 1.19, not 1.63.
- **When the side-by-side diagram would fall under its floor,** the rows column gives width first,
  down to a new `RIG_ROWS_MIN` = 400 px. Right module in main-on: its boxes grow with the scale too
  (each is the art's box plus 2 px, at least 28), and the measured gaps of 49 / 51 were 0.2 px at
  1.34, 1.6 at 1.46, 4.0 at 1.67 and 6 at 2.0, so 3 px needs about 1.6: about 50 px from the rows
  (460 to about 410; its 13 rows had room to spare there) **[verify when built]**.
- **When no arrangement can hold the floor** (only the small tabs), the section scrolls as a whole:
  the diagram at its floor (or larger, by width, up to `--dg-max`), the rows under it, as the narrow
  arrangement (under 860 px) already does, its fixed `420px` diagram row replaced by the drawn art's
  height. No two numbers ever overlap.
- **The roomy landscape shape needs room:** its large row type and 40 / 60 split apply only when the
  view region is at least 640 px high (a container query on `view`); under that the section uses the
  terminal-on arrangement and type. The 1280x720 tab with the terminal off then reads like the
  terminal-on shape instead of 26 px rows in a 418 px region.
- The small tabs matter least (the brief); this is the smallest rule that stops the pile-ups there.

*As built (T144, its fix rounds after review T148, and T150, 2026-12-01), with the lead's Q-A:* beside
its rows, where holding the floor would put rows out of sight, the diagram gives way down to `p.least`
(round numbers 8 px apart, `gave`), first to bring every row into sight; where no rows width does
that, it stays beside at `p.least` or above with the rows width that leaves the most rows in sight,
and the section scrolls only when side by side cannot hold even `p.least`. Grip front on the side
monitor with the terminal and the band on: 1.177x with every row in sight; 1.128x (rows 470 px) with
a 48 px alert, every row; with 80 or 120 px, 20 to 22 of its 22 rows (it scrolled at 2x with none in
sight before T150); in a 1080x1700 window 19 to 22. Main screen with the terminal on: 1.278x as
before; with a 120 px alert 1.170x beside, `gave`.

*T151 (2026-12-01), the lead's rules after review T148's last round:* where the section scrolls, its
diagram is drawn at the largest scale that leaves the most rows in sight under it (as many as at its
floor; every row where they fit), never larger than the section shows whole (it was drawn as tall as
the section). Right module on the side monitor with the terminal and the band on: with a 100 px alert
7 of 13 rows in sight at 1.64x (3 at 2x before; floor 1.587x), 120 px 6 (2), 160 px and a 1080x1700
window 5 (1), 1080x1600 3 (0). In the small tabs no row is in sight under the diagram even at the
floor, so their sizes are unchanged. With the terminal off the same give-way holds
before the scroll: the 40 / 60 split gives the diagram width, then `p.least`; above the rows,
`p.least` with the rows scrolling under it. 1280x1024: 6 of 8 pages beside (1 before; Grip front and
Right module still scroll, as large as the section shows them whole: no width holds even `p.least` in
that height, and no row is in sight under them even at their floor); 1000x1200:
all 8 above their rows with 3 to 8 rows in sight (7 scrolled before, 0 to 2 rows). Stacking now also
wins without the 1.1x gain when side by side leaves rows out of sight and stacking holds the floor.

### D5. The right module's 49 / 50 / 51 (mine)

Fixed by D2 on the side monitor (4.0 px side-on) and by D4's box gap in main-on (1.6 to 3 px, the
rows about 50 px narrower). The three stay three boxes side by side, as the art draws the switch.

### D6. Text inside the art (mine; the generator)

- **Paint out the two captions in the images** ("Right Module", "Left Module"): MOZA's own labels,
  which the page already prints above each diagram ("THROTTLE · RIGHT MODULE"). They are added to
  `READINGS` in `tools/regen_cards.py` (the screen views' list of MOZA's software annotations painted
  out; the printed cards keep them). The trim then gives the two views a little more height to
  scale into. The ink of each, read from the screen PNGs and moved to source pixels of
  `MOZA_MTQ.png` (opacity above 30 of 255): right module (737, 446, 807, 459), left module (737,
  777, 800, 788); the nearest disc is 62 or 65, more than 150 px away. Pad each box by 2 px and
  check the result on the PNG.
- **Cost:** `rig.json` and the two PNGs change (regenerate with `--dashboard-only`); the disc
  fingerprints do not, because `fingerprint()` hashes the *source* art under each disc, and neither
  caption is near a disc; the PNG names stay, so the live service needs no restart. If the disc
  finder's result moves anyway, the run refuses: then the contact sheets are read again by eye
  (root `CLAUDE.md` §8.3 step 6) and the Worker stops and reports.
- **Keep the device's own engravings as drawing:** the keypad's A1 to A4 (20 px equivalent wherever
  drawn), the knob's 1 to 5 (14 to 17 px), the lever detent engravings (11 to 17 px), the base's
  "Slider" and "Dial" and the levers' axis words (18 px or more once D2 draws Base at 1.64 and Levers
  at 1.83 side-on), MOZA's logo. Each fact they carry is also in type at 18 px or more: the row's
  `where` ("Keypad A1", "Mode knob, detent 3 (center)"), the page's own numbers over the discs, and
  the axis rows. Painting them out would remove the match with the engraved hardware the user's hand
  knows; redrawing them as page type needs coordinates the data does not carry and would crowd the
  knob's five numbers. The 18 px rule is held for the page's text; a drawing is a picture of the
  device. Recorded here so a later review does not reopen it without a new reason.

### D7. Diagrams soft at 2x: kept (mine)

The art is MOZA's own (the whole MTQ diagram is 1049x820), so there is no sharper source. A Lanczos
2x file beside the browser's own 2x (`scratch/soft/hats_compare.png`) differs little, and the page
draws its own numbers over every disc, so what is soft is the outline. A 2x image per view would
cost a second image set, a schema field, a service restart for the new names and the tests over
them. `--dg-max` stays 2.

### D8. A page test that pins each row's content (mine)

Today the page tests check each row's class under each filter, not its words. Add: for every row of
`rig.json` under each filter, the drawn number badge, job text, hint, tags and mark are what the
schema's reading rule gives (a Python port of `rigJob`'s text rule and of `rigWhere`, beside the
existing `kind()`), so the page cannot show another row's words, a stale variant or a wrong mark
without a test failing. No literal wording is pinned: the wording is the generator's, and
`test_rig.py` already ties it to `MOZA.xml`.

## The five questions of 2026-11-28 (row 9)

| # | Question | Built | Still the user's? |
| --- | --- | --- | --- |
| 1 | Rows a mode does not change: gray or white | A control that keeps its job white, one that does nothing gray | **Settled by the data.** The designer recommended gray "until the data can say which still act"; schema 2 says so, and the build follows it. |
| 2 | Find's text box | Kept | **Overtaken by C1 and C2:** Find's second list, the game's 769 actions, is reached by typing (the bridge, "Show in Actions"). Removing the box would remove that. |
| 3 | The feed while the reference is open | One line (`RIG_FEED_LINES` "1") | **Settled by use (mine):** two days in use, no word against it, and the user reports what they see (the head overlap of 2026-11-28). It is one constant to change. |
| 4 | Missile in the filter | No entry; missile and scan jobs carry their mode's name under Flight, and Find leads with them | **Settled by use (mine),** as 3. Flight is combat, missile and scan (`LIVE_MODES`). |
| 5 | Unbound controls on the drawings | Dim, dashed numbers | **Still the user's:** Q3 below, with the crowding it was about mostly solved by D2. |

The builder's two departures stay as built, open to change: under Mining and Salvage a control that
keeps its job is white (question 1 above), and the filter takes the live views' mode each time the
reference opens (`RIG_MODE_ON_OPEN = "every"`; the designer had said the first open only).

## Questions for the user

Each stands alone, recommendation first. The sheets are in `dashboard/data/design/rig/pass/`.

**Q1. On the side monitor with the terminal on, should five of the rig reference's eight drawings
sit above their rows instead of beside them, so each is drawn larger?**
- **Yes, recommended:** stick side, base, levers, right module and left module draw 12 to 66 %
  (as built, T144: stick side about 8 %, 1.69x to 1.83x; the user answered yes on the 12 %)
  larger (the base from 0.99x to 1.64x, the levers 1.24x to 1.83x), and the levers' and right
  module's numbers stop touching. Their rows move under the drawing, in two columns. Grip front,
  keypad and dials stay as they are; nothing changes with the terminal off or on the main screen.
- No: the drawings stay beside the rows; the base keeps half its pane empty at 0.99x.
- Sheets: `q_stack_base.png`, `q_stack_levers.png`, `q_stack_right_module.png`.

**Q2. Under Mining or Salvage, should the rows of controls that do nothing in that mode (already
gray) shrink to one line each, dropping their location hint and "scan only" tag, so the grip front
page fits without scrolling on the side monitor with the terminal and ship band on?**
- **Yes, recommended:** the gray rows keep their place and number; a click on one still shows it
  whole. The rows that matter in the mode are unchanged.
- No: the gray rows keep full height and the grip front list scrolls by about one row there.
- Sheet: `q_quiet_rows_grip_front.png`.

**Q3. The rig reference draws unbound buttons as dim, dashed numbers (13 of them on the throttle
levers page: the detent buttons 31 to 43). Keep them?**
- **Keep, recommended:** once the levers draw larger (Q1) they no longer crowd, and a dead button
  stays named as dead, the same mark as in the rows.
- Hollow marks without numbers: a quieter drawing, but you can no longer read which button a detent
  is from the drawing (the row still says).
- Left off the drawing: the art's own disc still shows, so it reads as a hollow ring anyway.
- Sheet: `q_unbound_levers.png` (A as built, B and C prototypes).

## What is not proven

- **Nothing here has been seen on the real panel.** The prototypes are CSS laid over the built page;
  the measured choices of D2 come from those rules, not from the `fit()` code that will make them.
- The band was a Golem in flight (two lines in portrait). A ship whose band takes three lines in
  portrait (the longest values, 145 px) has 48 px less; D1 and D2 were not measured that way.
- The light look was captured as built (Flight and Mining, four shapes); the prototypes only in the
  dark look. No real pointer touched the prototypes.
- D6's caption boxes are read off the art by eye; the Worker measures them.

## Considered and rejected

- A 2x image set for sharper diagrams (D7). A higher `--dg-max` (softer still).
- Hiding unbound numbers by default (D3, Q3).
- Redrawing the art's engravings as page type (D6).
- Stacking every page (grip front drops to 0.84 side-on, everything drops in main-on).
- Taking the hints off every Grip front row (D1).

---

## Brief for a Worker: the rig reference pass (T013's design)

**Goal.** Build D1 to D8 of `dashboard/design/rig/PASS.md` (this file): the rig reference section's
arrangement, floor, quiet rows and row tests in the page, and the two captions painted out of the
art in the generator. **The user's answers to Q1, Q2 and Q3 are** (2026-12-01, about 4 PM, each
the recommendation): **Q1 yes** (stack the five drawings above their rows), **Q2 yes** (quiet rows
on one line), **Q3 keep** (dim, dashed numbers for unbound buttons). Build D2 only on a yes to Q1, D1 only on a yes to Q2; on "keep" for Q3
nothing changes for unbound numbers (another answer: build it as the sheet's B or C, the number in
the mark's `aria-label` and tooltip, never as text drawn under 18 px).

**Read first:** this file whole; `dashboard/CLAUDE.md`, "The page (stage 3)", the rig reference
bullets; `dashboard/RIG.md` (`views[]`, `discs`, "Reading a page filter"); `web/app.js` from
`vReference` to the end of `drawPage` and `more()` (about lines 1613 to 2405 on `b3aa42d`), with
`rigModel`'s floor (about line 1743); `web/style.css`'s rig section (about lines 1165 to 1414);
`tests/test_page_rig.py`, `RigInTheBrowser` and `RigInAFrame`; root `CLAUDE.md` §8.3 and §8.5;
`tools/regen_cards.py`, `READINGS` and the code after "dashboard rig reference". T013's scripts in
`.claude/scbot/notes/T013/scripts/` show how the shapes, the band and the measurements are driven.

**Files you own:** `dashboard/web/app.js` and `dashboard/web/style.css` (the rig reference section
only), `dashboard/tests/test_page_rig.py`, `tools/regen_cards.py` (`READINGS` and its comment only),
the regenerated `dashboard/web/rig/` (`rig.json`, `right_module.png`, `left_module.png`), and the
docs lines that describe what you change: `dashboard/CLAUDE.md` (the rig reference bullets),
`dashboard/RIG.md` (the line on MOZA's text in the art), root `CLAUDE.md` §8.5 (the `READINGS`
bullet). Your notes go in your notes folder.

**Not yours:** every other part of `web/` (Find's actions list, the views, the band, the terminal
panel, the settings), `dashboard/scdash/`, other test files, `MOZA.xml`, the cards (`cards/`), the
card tables and every other literal in `regen_cards.py`, `FINGERPRINTS`, `DISCS`, `RIG_ART`,
`DISC_FINDER`, `dashboard/BUILD-HISTORY.md`. Other Workers may be editing `web/` at the same time: work in
the worktree the lead gives you and leave `changes.patch` in your notes folder.

**What to build:**

1. **D4, the floor** (`app.js`): `p.floor` from bound numbers only: round pairs `RIG_DISC_GAP`, box
   pairs a new `RIG_BOX_GAP` = 3, any pair involving an unbound number only 2 px (never overlapping).
   `fit()`: in the side-by-side arrangement the rows column narrows (in 20 px steps, as `grow()`)
   down to a new `RIG_ROWS_MIN` = 400 px before the diagram goes under its floor; when no
   arrangement holds the floor, add a class that makes the section scroll with the diagram at
   `max(floor, min(by width, --dg-max))` and the rows under it (reuse the under-860 rules; the fixed
   `420px` row becomes the drawn art's height, set with `style.setProperty`). Expose `floor` per page
   in `window.scdash.rig()`'s summary, and the arrangement shown (`"beside"`, `"stacked"`,
   `"scroll"`) in its state.
2. **D4, the roomy landscape shape** (`style.css`): its large type and 40 / 60 split only in a view
   region 640 px high or more (container query on `view`); under that, the terminal-on rules.
3. **D2, both arrangements** (on a yes to Q1): in the terminal-on arrangement, measure the stacked one
   too (a class on `.rig__body`, two synchronous layouts, only in `fit()`, never on the tick) and keep
   it when its scale is at least 1.10 times the side-by-side scale with no row out of sight. Stacked:
   rows in two columns from a 900 px wide region, hints never cut (a line of their own), notes under
   the rows when they fit. Cache the choice per page, filter and region size in the section's state:
   opening a row, pointing, and messages never change it.
4. **D1, quiet rows** (on a yes to Q2): under Mining and Salvage, `rr--quiet` rows not opened take
   one line: job cut with an ellipsis (whole in `title`), no hint, no tag.
5. **D6, the captions** (`regen_cards.py`): two `READINGS` entries for "Right Module" and "Left
   Module" (measure each box on the source PNG; nothing near a disc), the list's comment saying it
   holds MOZA's software annotations, then `python tools/regen_cards.py --dashboard-only` and
   `python -m unittest discover -s dashboard/tests -p "test_rig.py"`. If the run refuses over the
   discs or `FINGERPRINTS`, stop and report: reading the discs again is not yours.
6. **D8, the tests** (`test_page_rig.py`), below.

**Rules easy to break:**

- No inline `style` attribute and no markup from text (the content policy, `test_page_static`):
  classes and `style.setProperty` only. Nothing under 18 px; tokens only, both looks.
- `fit()` runs on a region size change and when a page is drawn, never on the tick; the
  `ResizeObserver` stays keyed on the region's size so the arrangement's own changes cannot loop it.
- The reference keeps its state across a trip to Live; Find and the actions list are untouched.
- Test instances only: temporary folders, free ports, headless Edge, never port 47826, the live
  `dashboard/data` or the real `claude`. Read the clock before writing a time.
- The repo is public: no names, handles or ids in anything tracked.

**Done when** (each can fail):

- `python -m unittest discover -s dashboard/tests -p "test_page_rig.py"` passes, with these new
  tests, each with the band shown (`Scene(stream=True)`, seated) where it says so:
  - every row under every filter: badge, job, hint, tags and mark as the Python port of the reading
    rule gives them (D8);
  - the diagram's scale at or above the page's `floor` (less 0.005) in the four main shapes and the
    four small-tab shapes, every page, every filter; no two drawn numbers overlapping; bound round
    numbers at least `RIG_DISC_GAP` - 0.5 px apart, bound boxes `RIG_BOX_GAP` - 0.5;
  - rows in sight (`scrollHeight <= clientHeight + 1` on `.rows__scroll`), band on and off: every
    page under Flight, Mining and Salvage in side-on, side-off and main-off; every page but Grip
    front in main-on;
  - on a yes to Q1: side-on, band on, Grip side, Base, Levers, Right module and Left module stacked,
    the others beside, Base's scale at least 1.5; opening a row on Base changes neither its
    arrangement nor its scale;
  - on a yes to Q2: side-on, band on, Mining: every gray row one line tall; opened, its hint shown;
  - the existing tests, the head's overlap test with the small tabs added.
- `python -m unittest discover -s dashboard/tests -p "test_rig.py"` and `-p "test_page_static.py"`
  pass; `git diff` on `tools/regen_cards.py` touches only `READINGS`; `FINGERPRINTS` unchanged.
- T013's `cap_pass.py` run again on your tree gives no state with type under 18 px or view overflow,
  and the table above's rows-out and scale columns move as this file says (paste the summary).
- Captures of the four main shapes, every page under Flight and Mining, dark and light, in
  `dashboard/data/design/rig/pass/build/` with an `index.html`, looked at before you report.

**Report** (under 6,000 characters): what was built per decision; the test counts and run times;
the measured table; anything that went against this file and why; what comes back as a question
(a measured choice that does not match D2's figures, a caption box near a disc, a page whose rows
still scroll in a shape this file says they fit).
