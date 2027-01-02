# The page: how a message and a view are drawn, the alerts, the arrangements, the fit

Moved word for word from this folder's old long notes file: lines 2060 to 2345, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: The page (stage 3, 2026-11-28) · How a message is drawn · How a view is drawn · The alerts · Dismissed boxes · The arrangements · The fit · Rig controls (plan DX, stage DX-P1) · The room the fit uses (task T524, Dec 9).

## The page (stage 3, 2026-11-28)

Built from [`STATE.md`](../STATE.md) alone, in the chosen mockup's look, with
nothing under 18 px, then reviewed (the page review) and fixed the same day. The renderers, the
arrangements and the choices are all in `web/`; the scratch scripts that drove it (captures,
replays, the probe, the cost measurement, the mutations) are in the git-ignored
`data/handoff/session4/views/` and `views-rig/`, the captures in `data/design/views/`.

**How a message is drawn** (`render()`). Each part is drawn through `guarded()`, which notes a
fault once in the console and lets the others, the tick and the next message go on: the strip
(from `board.strip`, with the joystick block from `state.preflight` as in stage 2), the switcher,
the alerts (from `board.alerts` only), the feed, the plan notice, the view, the desk panel. A
message that is not an object is ignored, a clock that is not usable keeps the last good one, and
an unusable feed time shows a dash (`timeText()`).

**How a view is drawn.** `RENDERERS[name](model, board)` returns a list of blocks,
`B(key, classes, data, build)`; a block is rebuilt only when its data (as JSON) changed, the
others are left alone. A builder registers the texts that count (countdowns from `ready_ms`,
count-ups from `since_ms`, the hangar wait from an alert's `since_ms`) on its block; the
one-second timer runs those and the strip's, and nothing else, and sets its next turn before it
runs any of them. A view's live text that changes its length on a tick (a countdown going from
"10:00:00" to "9:59:59", a count-up gaining a digit) changes what the view holds but not its region,
so no `ResizeObserver` fires: `setText` notes the change of length while the tick runs the view's
texts (`liveResized`), and the tick asks for one fit at the next frame (`queueFit()`); a tick that
changed no length fits nothing (T142, 2026-12-01; `test_page_browser.TickRefit`). Under load that
test failed 3 of 10 runs beside 17 other test processes (review T147 F6): a fit the view region's
`ResizeObserver` asked for, its report coming seconds late (frames starved; once, none for 8 s after
the switch), read as a fit on a tick. Waiting for the fit count to stay still for a second did not
cure it (3 of 10 again); the test now also counts the observer's reports of the view region
(`FIT_COUNT`'s `window.__ro`), and each rise of the fit count while the length holds needs a report
of its own (T149: 0 of 15 failed beside the load, the old test 10 of 25 in the same runs). The view's live figures (`.chip__fig`, `.count__fig`, `.trow__fig`, `.dest__fig`)
take tabular figures again after their `font` shorthand, as the clock does, so a tick that keeps the
length keeps the width (T149, review T147 F5; `test_page_static.LiveFigures`). Measured in the four
main shapes before the change: a tabular figure is never wider than the widest proportional one of
its length, and none leaves its box. A model with `unavailable` draws the view's frame and a quiet line; a renderer
that throws draws a "This view could not be drawn" pane, and the next message tries the view
again. Every text from the log or the plan goes in as a text node (`h()` turns strings into text
nodes, `t()` adds a one-, two-, three- or four-line clamp and the whole text as the title; the Preflight
verdict and its notes get three lines from the stylesheet over `t()`'s two, T211; four lines only for
Now's "Here" line, the plan's instruction for the place the user is at, plan T390 TY-R11, and two for a
Travel leg's reason, `.leg__why`, TY-R9), and
everything inside the view, the panel and the pick bar has `unicode-bidi: isolate`. A view's
main words are a *lead* instead (plan T390, DECISIONS PG-15; stage W1): `lead(tag, cls, text,
role, lines)` builds the node as `t()` does, the whole text as its title, but with no clamp class:
it gets the class `lead`, `data-lead` (its role, a key of `LEADS`), `data-built` (the lines it is
built with) and `data-lines` (the lines it is drawn on, which the stylesheet's `.lead[data-lines]`
rules clamp, 1 to 4). The leads are the three names, Travel's destination (`.dest__name`, one
line), Refinery's station (`.refhero__name`, one line) and Now's place (`.place__name`, two lines),
and since stage W2 the two sentences: the plan's next step (`.next`, three lines, on Now, Cargo and
Idle) and the current objective of every contract card (`.obj--now .obj__t`, three lines; the
compact card's stand-in row `c.current` too, while the objectives that are not current keep `t()`
on two), and since stage W3 Combat's ship name (`.fig__name`, two lines, with and without a contract;
TY-R15, ruling T417). Every other text keeps `t()`. A name's role steps down to `--t-2xl` and may then take a
second line (`LEADS.name`); a cell's name (a name in a column of figures, the role `cell`) steps
down to `--t-m` and may then take one line more than built (`LEADS.cell`), which is never taller than
its two built lines at its own size (three lines at 21 px against two at 32, 24 against 38 in the
*tall* region), so no block of Combat moves for a ship's name; a sentence's steps down to `--t-xl` and may then take one line more
than built (`LEADS.sentence`); where its own size is `--t-xl` already (Now's next step and Now's
compact card outside P-off, the objective of Cargo's and Salvage's cards [seen, W2]; Mining's
compact card by the stylesheet, `.obj--now` at `--t-xl`) it
only gains the fourth line. Since stage W3 no name starts above `--t-4xl` (92 px, 112 in the *tall*
region; DECISIONS PG-15, the user's pick of the type design): `.dest__name` and `.refhero__name`
take it in every region, and `--t-5xl` is gone from the scale (`:root`, the *tall* and *large wide*
blocks); `.dest__name--none` stays at `--t-3xl`. In portrait (keyed by `@container page (orientation:
portrait)`, the page's orientation, not the view's shape: P-on's region is wider than tall) Travel's
pane is a column: the name, its sub lines, then the clock on one row under a hairline (label, figure,
"since ..."), so the name has the pane's whole width; in landscape the clock stays beside it. The
picked sizes [seen, W3's tests]: "Levski", "Mission beacon", "Nyx Gateway (Stanton)", "People's Service
Station Alpha" at 112, 112, 72, 72 px in P-off; 92, 92, 92, 60 in P-on; 92, 92, 60, 60 in L-on; 92 for all
four in L-off; in portrait no name the corpus has is cut. The game's longest ship name (53 characters) is
drawn at 32 px on two lines in L-on and P-on, 30 in P-off and 44 in L-off without a contract, and with one
at 21 on two lines in L-on, 21 and 24 on three in P-on and P-off, 32 on two in L-off (`LeadsWhole`, TY-R15).
A function that calls `lead()` must not hide it behind a local of that
name (vCargo's `lead` did, and its renderer threw until it became `step`; `test_page_static.Leads`).

**The alerts.** At most `ALERTS_SHOWN` (3) are drawn, the most severe first: the first
`FULL_ALERTS` (1) in full, the next as one line each, and past three the rest are a single
"+N more" line naming their kinds. Each shows its time (`t_ms`) beside its kind. The Preflight
view with a failure does not repeat the "Preflight failed" alert above itself
(`HIDE_ALERT_THE_VIEW_SHOWS`).

**Dismissed boxes** (plan DX, stage DX-S, Dec 9; DECISIONS PG-20). Every alert has a `key`
(`scdash/dismiss.py`: `"a"` and 24 hex digits of a SHA-256 over its `id`, `level`, `kind`, `title`,
and for the preflight alert the missing devices' names and labels; never its `text` or `do`). The
plan's note has one too (`board.notice_key`, `"n"`). The user dismisses a box with `POST
/api/dismiss`; the key goes to the user block's `dismissed.keys` (newest last, at most 200).
`alerts.build_alerts(..., dismissed=)` leaves a dismissed alert out before the sort's cut to six;
`alerts.alert_keys` and `alerts.dismissed_now` read the same full list (`_all_alerts`). A key hides
only the box with that very key (H1); whatever is lost shows a box again (H2). The log's alerts' keys are
removed only by the cap; note keys are forgotten by `_update_board`'s fourth step when
`plan.notice_dropped` is true; a stream warning's keys by its fifth, once its reading is good again
(`alerts.stream_over`, stage EA): its id names no occurrence, so one dismissal would otherwise hide it for
good. `board.held_keys` is given the stream's model as `build` is. Tests: `tests/test_dismiss.py` (DX-R1 to R19). The page's x is stage
DX-P2 (`84b3dea`, T523; `tests/test_page_dismiss.py`, DX-R40 to R51): `dismissButton`
puts one button, `.dismiss`, as the last child of each drawn alert that has a `key` (in full or as a line),
of the plan note with a `notice_key`, and of the toast; a click asks the service through `change()`
(`POST /api/dismiss`), and the box goes when a message without it arrives, while the toast's x only hides
the toast. The glyph is the page's `#i-x` at 24 px with a 2 px stroke (as `.set__x`), gray
(`--c-text-3`) on every box, a red alert's included, with no cell at rest (option A); under the mouse a
cell (`--c-pane-2`, a 1 px `--c-br` line) and the glyph in `--c-text`; pressed `--c-line-2`; busy the
page's `[aria-busy]` dimming; keyboard focus a 2 px accent ring inside the cell. Its hit area is 44 px
wide and placed where no text of the box is, so no box grows and no word moves: on a full alert in the
top padding above the title, on a line alert in its right padding (24 to 44 px, so the already cut title
ends 20 px sooner), on the toast in its right padding (the toast 20 px wider, 640 px at most, so its
words keep their lines), at the plan note's end. Every rule that moves anything holds only while the
box has its x (`:has(> .dismiss)`).

**The arrangements.** The page layout (strip, alerts, view, feed, terminal) is chosen by
orientation as in stage 2: since settings stage S2, the frame's orientation ("The frame" below),
which is the window's unless `page.orientation` forces a layout. With the terminal on, its region is a
column down the right in landscape (`--term-w`: 41 % of the frame's width, at most 780 px) and a band
across the bottom in portrait, a quarter of the frame's height (`--term-h: max(25cqh, 300px)`, the one
value to change for another share: 480 of 1920, which leaves the view region 1080 px wide and 1,103
tall with the strip, the alerts and the feed, 1,006 in a seat (under the ship band), 1,017 with the hand-pick bar and
920 with both, still *square* [seen 2026-12-05, measured in the built page; the four frames'
regions, landscape too, are "The regions" under *Measured (the dashboard without a game plan on the
page, stages P4a to P5, 2026-12-06 and 12-07)* below]). The band was 720 px (37.5 %) until T108 (2026-11-30): the user found it too large and asked
for 20 to 25 %. Its floor of 300 px (T142, 2026-12-01) holds only in portrait frames under 1200 px
tall: there a quarter cut the "missing" state's "Enter: look again" by 13 px (900x1000, 700x1000;
`test_page_terminal.PortraitBand`). The side monitor's band is 480 px as before.
The view region is a size container named `view`, and its arrangement
follows its own shape: *square* (terminal on, either way up; the mockup's), *wide* (aspect 1.7 or
more: terminal off in landscape, three control columns, larger figures), *tall* (aspect 0.85 or
less: terminal off in portrait, the view's type tokens a step larger, blocks one after another from
the top, the controls straight after them), *narrow* (under 860 px: one column). On top of these
(since `6fa5dd9`), the room goes to what is acted on, view by view and never by a scale that
follows the window: in a *tall* region panes that sat side by side take one column (Now's next
step and its countdown, which grows to 240 px; Idle; Cargo's lead), and a *large wide* region
(aspect 1.7 or more, at least 2200 x 860 px: the 2560 x 1300 tab) takes type tokens a step larger,
larger countdowns and four control columns. A full contract's objective and Combat's leading one
are a step up in a wide region 700 px high or more, and a step down in a short one: under
1200 x 700 px (a plain tab with the terminal on, an alert and a hand pick) Mission keeps "Go next"
beside its contract, and under 600 px high the leading objective steps down in every view. On Now
a running countdown more than `FAR_TIMER_HOURS` (3) away steps back and the next step leads; the
tick flips it once when it comes within 3 h, and the view is fitted again. The strip takes
two rows in portrait and in landscape windows under 1554 px (1500 until the settings gear of stage
S3 took 54 px of the row), three under 1000 px. No strip text paints past its box (T142, 2026-12-01;
review T100 found the session's label drawn past its cell at 1800 to 1890 px with a 43-character
place, the clock over the state at 1048 px with "Quantum travel" and "other order", and, without the
balance, the switcher's buttons and the joysticks' note out of their cells from 1554 px): every
label, the state word and the "other order" note end in an ellipsis with the whole text as their
title (`setTip()`, and `title` in the markup for the fixed labels); in one row only the place and the
ship give way (the clock, the state, the joysticks, the session and the switcher have
`flex-shrink: 0`); in two rows the clock's cell keeps its clock (`min-width: min-content`, its date
going under it) and the state and the joysticks take the rest up to their own width (`flex: 100 1
96px; max-width: max-content`), so the row never wraps (before, with the balance and those two
texts, row one wrapped at 1000 to 1020 px). The clock takes tabular figures again after its `font`
shorthand, so its block keeps its width from minute to minute (T050). Measured over 760 to 2090 px
with 43- and 53-character places and the table's longest ship, with and without the balance (T142's
probe, a scratch script not kept in the repo): 232 of 1,184 cases painted past a box before, none
after; `ReadoutsInTheBrowser.test_no_strip_text_paints_past_its_box` holds it, and
`test_the_strip_keeps_two_rows_from_1000_px` holds the two-row rule (without it the strip wrapped to
three rows at 1000 to 1090 px in 65 of 106 shapes: review T147, T149). Left as
it was: at 760 to 820 px with a 43- or 53-character place, the 43-character ship and no balance, the
ship wraps to a fourth row (nothing painted). A window of
3000 x 1700 and more (a 4K screen at 100 %) is zoomed 1.5 as a whole: the same layout as 2560 x
1300; every smaller window keeps its sizes. The feed is 3 lines in landscape on an activity view
(`SHORT_FEED`), 4 on Now, 6 in portrait, 3 in a portrait window 1400 px high or less, and 1 under
the rig reference (`RIG_FEED_LINES`).

**The fit.** After each change and each resize of the view region (a `ResizeObserver`, never on
the tick), `fit()` first steps a row of large figures (the Mining view's scan readings,
`fitFigures()`) down together when one is wider than its column, never under 18 px. Next, with
every block still drawn, `fitText()` fits the leads (plan T390 §5): each starts from the
stylesheet (no inline size, `data-lines` back to `data-built`, no `data-cut-text`); one that is not
whole takes the next smaller step of its ladder until it is (the ladder: its own size, then each
`--t-*` token of `LEAD_TOKENS` (`4xl` down to `m`) under it and not under its role's floor, all read on the element, so
the *tall* region's larger tokens apply; written to `data-ladder`), then its extra lines at the
floor, and only then is it left cut, marked `data-cut-text`. "Whole" is one measure,
`wholeLead()`: on one line the painted width of the text (a `Range` over its contents, which an
ellipsis does not shorten) against the lead's box, both divided by the drawn scale; under a clamp,
less than half a line hidden. A lead in a block that is not drawn is skipped and sized at the next
fit that draws it. `window.scdash.leads()` reports every lead in the view (`cls`, `role`, `text`,
`size`, `lines`, `cut`, `drawn`), and `test_page_browser.LeadsWhole` holds the rules (TY-R1 to R6,
R8 to R11) over the corpus of plan T390 §4, with the sentence leads drawn in models of the test's
own (`sent_*`), the net (TY-R6: no text of 32 px or more cut without `data-cut-text` in any view's
fixture in the four shapes, `CUT_BY_DESIGN` empty; and the game's longest ship name in Combat's
`.fig__name`, which W2's build cut in L-on, P-on and P-off both with a contract and without, and
which since stage W3 is a lead of the role `cell`, drawn smaller and whole: `NET_CORPUS_CUTS` is
empty, and a cut there is news for the Architect), and the inline sizes (TY-R5: only `.lead`, `.read__fig` and the rig reference's discs
`.dn`, `SIZED_BY_SCRIPT`). A drop can widen a lead's line (`.act__main`, `.duo` and
`.travel__body` become one column when their second child is dropped), so the height pass ends,
only when it dropped something, with `growLeads()` (TY-R4): each drawn lead under its stylesheet
size tries the next larger step of its `data-ladder` on its built lines and keeps it only while it
is whole and the view does not overflow, else takes back the size and lines it had and stops; a
lead still marked cut that is now whole loses the mark. No height pass follows it, so nothing
loops. Seen in Combat with a contract, whose objective (`--t-2xl`) is stepped down beside the law
pane: when the pane is dropped the card spans the row and the objective grows back from 32 to 44 px
in P-on and L-on, on its built lines, and in L-on with eight controls the larger step would overflow
the view, so it stays at 32 (`GROW_SCENES`). Cargo's and Salvage's objective is at its floor there, so a
drop cannot grow it; but S-long in Salvage's card in P-on with the pick bar is cut and marked on four
lines beside the sell pane and whole once the pane is dropped, and the grow-back takes the mark off. With the service's clock label ("Since the target was
set") Travel's clock column is as wide as the label, so a count-up gaining a digit does not narrow
the destination's line in landscape [seen, T399], and in portrait the clock is under the name; the
tick's refit is tested in L-on under a shorter label, where it does ("Nyx Gateway (Stanton)" at 92 px,
whole beside "9:59:59", stepped to 60 beside "10:00:00": `LEAD_AT_LIMIT`). Then, while
the region overflows, it drops the block with the highest `data-cut` (later ones first), then puts
back, most important first, any dropped block the region has room for. The order, high to low: a
control past the first six (7; in Mining 2.45, after every card line: DECISIONS PG-13, Dec 8), the head's timer chip and the haul's "unverified" lines (6), notes
and other contracts (5), reference panes and the keys line (4), the controls strip and the compact
contract (3), the main pair of panes and objectives other than the current one (2). At one value
a block later in the page goes first, so the objectives go before the pane that holds them
(Salvage's and Cargo's `act__main`, also 2, which comes earlier); inside a list the rows' own order
(`data-drop`, set by `countRow()`) takes their places: those after the current objective the last
first, then those above it the first first, so each side's cut rows are a run at its end (T149,
review T147 F1: T142 had put the rows above at 1.99, below the pane, and in 15 of 180 Salvage shapes,
1920 x 1080 with the terminal on among them, the fit dropped the pane, the current objective and its
whole contract with it, before trying them). In Combat
with a contract the contract comes first and has no `data-cut`, its objective the largest type on
the view; the tally follows in smaller figures and is dropped at 4, before the controls (3).
Without a contract the tally is the hero. A downed view draws no controls and drops its tally at 3.
The scan readings list (T063; `scanBlock()`, block key `scan`) is 2 on Mining,
after the hero and before the main pair, so the pair goes first and the list before the second and
third ore; its foot is 5, and the one-line note at a spot the ore table lacks (`scanNote()`) is 2.
On Salvage it is 3 (with `scan--words`), after "Next": the sell pane (4) and the controls (3,
later) go before it. While the list or its note is drawn, Mining draws no look-alike pane. The
list's key names two plan targets that read alike (`scan.pairs`, "Gold, Bexalite within 1%"), so it
never says "none within 1%" while two do; the key wraps at the right inside its pane while the title
keeps its own width (up to 60%); on Salvage the number column is 3.8em, not 3.3em, for a
Pyro scrap field's "10,000+" (review T134).
What has no `data-cut` (the head, the hero, the current objective, a countdown) is never dropped;
if a very small window still cannot hold it, the view scrolls (`is-over`) rather than cut a block
in half. A row of a list that the fit drops is counted (T142, 2026-12-01: "a view picked by hand
cuts objectives without saying how many it cut"; the pick bar was only where it was seen, by the 86
px it takes from the region: at 1920 x 950 with the terminal on a Mission of six objectives lost two
with the bar and none without it, and a 1280 x 720 window lost five either way). `countRow()` marks
the row, `moreLine()` makes the quiet line of its list, and `writeMore()` writes every line before
each of the fit's measures, so the room a line takes is counted: the objectives' "N more above" and
"+ N more" (the service's `before` and `after` with the fit's own), the controls' "+ N more" in their
head (no line of its own), the other contracts' "+ N more" (the ones the service did not list too;
said by the head alone when every listed one is dropped), the sell lines' and the Idle notes' "+ N
more", and an ore the fit drops named on the Mining view's "Also:" line before the ones past
`MAX_ORES` (`test_page_browser.CountedRowsInTheBrowser`, which also holds that a view overflowing
with its lines drawn says so, `is-over`). The put-back keeps each list's cut rows one run beside its
line: once a counted row stays cut, the rows of its run (its list, and the side of the current
objective it is on) dropped before it stay cut too (T149, review T147 F2: a short row put back above a
taller cut one left a gap, "1 more above" over a drawn row, in 44 of 600 Mission shapes; held by
`test_cut_objectives_of_mixed_lengths_stay_runs`). A control's name and job wrap and are never cut
(since T221, 2026-12-03: a 2-line clamp on the job and a 1-line one on the name cut Combat's "Left
wing 1 / 2 / 3" third job and three of Cargo's rows in portrait, seen by the README review T219), so
a long row takes more height and the fit drops whole rows past `CTL_KEEP` sooner; Idle's figures'
labels take two lines ("aUEC from sales" was cut at 143 px in portrait). Held by
`test_page_browser.ChecksAreNotDrawn.test_every_control_and_idle_figure_drawn_whole` (the controls of
Travel (since review T231), Mining, Salvage, Combat and Cargo, and Idle, in the four shapes). The page draws no "not yet confirmed" marking (T221,
[`DECISIONS.md`](../DECISIONS.md) VW-10, the user's choice): the controls' key ("not yet confirmed in a
ship"), the ring and the dimmer words on a row whose `status` is unverified or trial, the ring on
Cargo's drop-offs and its "This stop" caption, Cargo's foot note of `unverified` and the ring after
Combat's "Destroyed" all went; the payload keeps every one of those fields
(`test_page_static.NoCheckMarks`, `test_page_browser.ChecksAreNotDrawn.test_no_check_marking_anywhere`).
Selling's `unverified` note (how to read a sale's quantity) is still drawn. The rig reference is
not fitted: it scrolls its own rows.

**Rig controls (plan DX, stage DX-P1).** `service.page.controls` hides the controls block on Travel,
Mining, Salvage, Combat and Cargo. `applyPage(pg)` keeps the word in one variable, `ctlWord`, set
there before the layout's early returns (only the text `"show"` shows, since Dec 12, T673: a message
without `service.page` or without `controls` hides the block, the service's default since then), and `controlsBlock()` returns null while it is
`"hide"`, so no call site changes and a renderer added later follows by itself: `drawBlocks` drops the
block and `fit()` gives its room to the view in the render of the message that carries the word (no
reload; `applyPage` runs before `renderView`). The two single lines about the rig go with it since Dec 25 (the user's yes),
through `rigHidden()`: Cargo's "At a stop" line (`m.keys`, a block of its own) and Travel's step "Turn the mode knob to ..."
(`KNOB_STEP`, the exact sentence of `views._arrive_list`: change both together); the rig reference is not touched. Tests: `tests/test_page_controls.py` (`Static`: DX-R33 and the
part's markup; `SwitchInTheBrowser`: DX-R30 to R32 and R34 to R36, one real service, a hook that
writes the word into each message). Run alone with
`python -m unittest discover -s dashboard/tests -p "test_page_controls.py"` (about 125 s).

**The room the fit uses (task T524, Dec 9).** Two rules in `fit()`, in every view. A block of the
view the fit left with nothing to draw (every element in it dropped or itself left with nothing, and
no text of its own: `hollow()`, class `is-hollow`) takes no room, so the gap before it and the height
it grew to count as room. And when something stays dropped, the view's bottom padding may give up to
`SNUG_PX` (8 px: 24 to 16) so that a dropped block or line comes back whole, never for nothing (a type
step alone does not count) and no more than it must (the lead's ruling, Dec 9): the snug pass tries
the blocks and lines still dropped back once more with the padding given, the most important first,
with the same runs, the last one dropped tried too. It only adds: nothing drawn is dropped and no type
step moves, so the controls' text keeps its size (a first version re-ran the whole second pass and, in
`test_page_mining_mixed`'s tall shape, traded the controls' 18 px for a QUALITY line). It keeps the
padding given only when one comes back, then raises it a pixel at a time while the view still fits;
otherwise the padding is put back. The view's `ResizeObserver` watches
its border box, so the padding given is not a change of the region. On the test scene (run_a,
Laranite 600+ and Titanium) [seen, Dec 9]: Mining, 1080x1920, band on, Hide brings MOST back on both
cards with the padding at 23 px (before, the row of panes with its Refine pane dropped stood 21 px
tall after a 16 px gap, and MOST was 18 px short); with the controls shown in that frame SELL now
stands on both cards and the Readings foot gives way, by the kinds' level; Show with the band off
(1080x1920 and 1920x1080) brings the Readings foot back. Travel and Cargo with the block hidden drop
nothing, so their spare room stays empty. Tests: `SwitchInTheBrowser.test_t524_*` in
`tests/test_page_controls.py`.
