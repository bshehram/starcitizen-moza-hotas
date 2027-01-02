# The page: the ship band and the balance, and when the VTOL row is drawn

Moved word for word from this folder's old long notes file: lines 2616 to 2761, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: The ship band and the balance · When the VTOL row is drawn.

Part of "The page (stage 3, 2026-11-28)", which starts in `page-drawing.md`. What was measured of the band is in
`page-measured.md`.

**The ship band and the balance** (stage 6b-C, 2026-11-30; `renderReadouts` in `app.js`, after the
strip's block; the stylesheet's section of the same name). `board.readouts` ([`STATE.md`](../STATE.md),
"`readouts`" and "How the page draws `readouts`") is drawn guarded, after the strip and before the
view, so the view's fit measures the region with the band in it; the view region's
`ResizeObserver` fits it again when the band wraps on a resize (`test_the_band_takes_its_room_from_the_view`).
The balance is a cell of the strip (`#b-bal`, "aUEC"); the band (`#band`) is a row of its own in the
shell's grid between the strip and the alerts, across the terminal's column in landscape, with
its cells made once (`makeBand`) and kept: a message whose block is the same JSON as the last one
drawn changes nothing, and a new one sets only the texts and classes that differ, so a speed that
changes every second rebuilds no node. Nothing of it runs on the tick. A value that is not of the
form the payload sends (`RO_FIGURE`, `RO_PERCENT`, a word of at most `RO_WORD_MAX` = 24
characters) is a dimmed dash, and a block that is not an object is no block. With `view.rule`
"no_game" or "menu" nothing of the block is drawn (`RO_OFF_RULES`: the block is left-over data
there, review T048). Stale: the band and the balance at opacity .45 and the key's words
`RO_KEY_STALE` ("No new readings") with the triangle; otherwise no key, and the band's line ends at
its last cell (as it did before for checked readings). Until T221 (2026-12-03) a fresh band whose
readings were not all checked drew `RO_KEY_UNCHECKED` ("Not yet checked in a ship") with the ring;
the user had both removed ("can we also remove that stupid 'NOT YET TESTED IN GAME' label",
[`DECISIONS.md`](../DECISIONS.md) VW-10), and the page no longer reads `verified`. The service still
sends it: since stage M3 "checked" is the service's `verified` over the readings the band shows (`readouts.shown` and `readouts.verified`, called
by `views.readouts`; [`STATE.md`](../STATE.md), "`verified`"), not over every reading the model uses: QT
counts only while its row is drawn, the jump rule's readings (`readouts.JUMP_RULE`, six since T292) only while the speed's dash stands for a jump or a jump not known, VTOL only while its row is,
the master rule's readings only while the MODE cell draws a master word and the rule is not yet
checked in a ship (since 2026-12-03 it is, `readouts.MASTER_RULE_CHECKED`, so they count only as
Pwr's lamps; 5.0's own reading still counts), the rig's own check only while it draws an operator
(`operatormode.CHECKED`, True since the same flight), and the seat and class readings never. With
today's checks `verified` is false in a ship for MAIN alone, and for QT or the jump rule while drawn. The band goes under the "no
connection" banner (`body.is-offline .band`) and stays with the rig reference open. Layout: cells
wrap whole. Everyday values take one line of 52 px at 1920 wide and two of 48 px at 1080, a VTOL
ship's too, and since M3's rework (below) so do the longest values measured, with every MODE word.
From stage 6b-D (T135, 2026-12-01: Lights, LAMP and QT) until that rework the longest values
(decoupled, gear and VTOL moving) took two lines at 1920, with cells on both, and with wide digits
(1,888 m/s, 188 / 188) three at 1080 (145 px): the user chose (2026-12-01, before noon) to let
the band wrap when its values are long, and it still wraps for a value wider than any measured.
Review T136 then found a VTOL ship's everyday states (VTOL In at 1,236
m/s, landing with VTOL Out, the gear moving, gear and VTOL moving together) taking a second line
that held the key alone, and the user chose (early afternoon) to tighten the cells and let the key
shrink away: the cells' side padding is `--rd-pad`, 20 px at 1920 (no token is 20 px) and 24
(`--s-5`) in the narrow block, with the band's own padding `calc(var(--pad) - var(--rd-pad))` so the
first cell's words stay at `--pad`; and the key (`flex: 1 1 0`, no padding of its own, a container named
`rd-key`, which `frame_problems` allows beside `page`) never forces a line: it takes what its line leaves, shows its words with an ellipsis
above 142 px (at least "NOT YET..." when measured, "NO NEW..." since T221), its icon alone from 45 to
142 (the ring until T221, the stale triangle), and nothing at 44 or less, with `--rd-pad` on its last
shown part so its words end at `--pad` (measured with the ring, "Measured (the ship band, stage
6b-D)" below: its "ring" column is the key's width, the same for the stale key; the tests hold the
line counts, fresh with no key and stale with the key's three widths, each seen,
`test_the_band_s_lines_at_1920_and_1080_nothing_cut`, and the rules as text,
`test_page_static.ShipBand`).
The MODE cell (stage M3, 2026-12-02, the user's choice of place) is the
band's first, made once with the others and always drawn while the band is: `mode.text` as the block
sends it ("SCM/GUN", "MINING", "NAV"), or the band's dimmed dash; it takes no tone and no triangle
(a mode is never a fault: it is not a `word()` cell, and `drawBand` sets no class on it), and it dims
with the band when stale. With the rig's reader off (`rig_input`, until an HID backend) the block
carries the master part alone, so the cell shows SCM, NAV or the dash. As first built, a cell of its
own (116 px with the dash at 1920, 195 with FRACTURE) cost a VTOL ship's everyday states a line at
1920 and most of them one at 1080; the user chose (2026-12-02, about 4:20 PM) to redesign it to fit,
and then (about 5:52 PM) design AB: Flight
is a row under MODE in the first cell, and VTOL a row under Gear, both in the H2 cell's form. Each of
the two cells (`.rd--mode`, `.rd--gear`) is a grid of two columns, label and value, with H2's row gap
and the cell's own `--s-3` between the columns, so its labels share a column and its words start at
the same x; a row is a span of class `rd__row` with `display: contents` (`row()` in `makeBand`), and
`drawWord` puts a row's tone class on the row, never on its cell, so `.rd--warn > .rd__v` colors
Flight's word and never MODE's, Gear's and never VTOL's. VTOL's row is shown and hidden as its cell
was; hidden, the Gear cell is Gear alone, exactly as wide as before. Every count measured is then one
line at 1920 and two at 1080, the longest included ("Measured (the ship band, stage M3)" below), so
the band never changes height with today's values; the tests hold the counts with MODE's dash and
with FRACTURE, its widest word, the longest values at 1,888 m/s and at 1,444 ("4" is this face's
widest proportional digit, not "8": review T187; since T202 every figure is 10.00 px wide)
(`test_the_band_s_lines_at_1920_and_1080_nothing_cut`), and the
rows' geometry and tones (`test_the_two_row_cells`, `test_page_static.ShipBand.test_two_cells_of_two_rows`).
Measure any new MODE word over T177's matrix before it ships: a
word wider than Flight's value (81 px coupled, 132 with the triangle and Decoupled, at 1920) widens
the first cell, and the coupled states' least room in portrait is 54.8 px (T202, tabular figures:
gear and VTOL moving with H2 at 100%, FRACTURE; 64.8 with H2 under 100%, where review T187 measured
66 with proportional figures).
Lights and LAMP are words drawn as Flight is (`drawWord`, no triangle). Since plan T693 stage B3b-2 LAMP's cell takes
a second row, FFB, while the force feedback service is installed ("Force feedback", "The page"; DECISIONS TM-27). QT is stacked under H2 in
the H2 cell, as the user asked ("a QT fuel bar underneath it"): the cell is a grid of three columns
and QT's row (`.rd__qt`, `display: contents`) shares H2's columns, so it adds no width and, the two
rows fitting one line, no height; it is shown only while `qt_fuel` is not null. A "0%" is an
empty tank and is drawn as H2's is, in the block's tone (`drawGauge`). A tone colors only its own element's value and meter (`.rd--warn > .rd__v`),
so H2's red never reaches QT's row. Every figure of the band (the speed, H2 and QT, the two counts,
each one element with the classes `rd__v rd__v--num`) takes tabular figures since T202 (2026-12-02, the lead's
decision under [`DECISIONS.md`](../DECISIONS.md) TM-8): the `font` shorthand of `.rd__v` resets the
page's `tabular-nums`, so the rule sets it again after the shorthand, as the clock's does
(`test_page_static.ShipBand.test_the_band_s_figures_are_tabular`), and the cells after Speed hold
still while its digits change within a length (`test_the_cells_after_speed_hold_still_as_its_digits_change`).
Proportional, they moved up to 10.08 px from 1,000 to 1,111 m/s and 7.25 px from 100 to 111, every
second in flight. Until then only H2 and QT were tabular (`.rd--h2 .rd__v`, folded into `.rd__v`).
T142 (2026-12-01) had kept the figures proportional after measuring every band value in tabular
figures on the band before M3 (a scratch probe not kept in the repo): the longest values grew by 7
px, typical ones by 2 to 28 px, and at 1080 px "1,887 m/s" in the longest state took three lines
instead of two. Its reason, tabular digits wider than "8", does not hold for this face (the extra
width comes from "1": 6.53 px proportional against 10.00 tabular; review T187), and with AB the band
has the room: "Measured (the band's figures tabular, T202)" below. With the balance shown the
place takes the room that is left (`flex-basis: 0`, only then) and the strip takes its two rows
below 1800 px instead of 1554 (a block of its own, held equal to the two-row rules by
`test_page_static.ShipBand`): at 1554 with a 15-digit balance the place had no room and its
label ran into the balance's. An `<svg>` has no `hidden` property, so the band's icons are shown
and hidden through the attribute (`roShow`). The tests are `ReadoutsWithoutAStream`,
`ReadoutsInTheBrowser` and `ReadoutsOnCombat` in `test_page_browser.py` (on `Scene(stream=True)`,
stage 6b-B's `PlayedStream`) and `ShipBand` in `test_page_static.py`.

**When the VTOL row is drawn** (the service's rule, `readouts.Readouts._from`; [`DECISIONS.md`](../DECISIONS.md)
TM-7, TM-17 and TM-19). The block's `vtol` is sent only for a vehicle whose class the stream has shown
moving since the service started: since 2026-12-08 (the user's choice, TM-19) a change of the `vtol`
word within one stay, between two messages read past the stay's settle second (a reading UNSPECIFIED
is no word). The stay's first word alone moves nothing, so a reading that never changes draws no
row, whatever its word: a ship without VTOL always reads DEPLOYED, and the Liberator's reading never
moves (RETRACTED after a bed respawn, DEPLOYED otherwise **[seen 2026-12-07, T461]**). Before, any
word other than DEPLOYED counted, so a stay begun RETRACTED marked the Liberator. A Golem powered up
in its seat changes DEPLOYED to RETRACTING and gets its row. The cost, accepted by the user: a VTOL
ship sat in with its VTOL already in, of a class not yet seen changing in this run, draws no row until
its VTOL moves. Only such a change remembers a class. Since 2026-12-04 (the user's choice,
TM-17) `Readouts` keeps those classes for its whole life, which is the service's run: the row
survives leaving the seat and sitting down again with VTOL out, a seat of another role in the same
ship, one message without the vehicle's name (the settle second still blanks the band, then the row
comes back with it), a lost stream and a restart of the game, and another ship of the same class gets
it at once. Before, the flag went with the vehicle's key and the row came back only when the VTOL
moved again (T265). The key is the class as the band names the ship by (`_class`), never an entity's
or a player's id; the classes live in the object alone, nothing is written to disk or to `status`,
and at most `MAX_VTOL_CLASSES` (64) are kept, the one whose VTOL moved longest ago going first. A
vehicle with no class keeps the old rule: the row once its VTOL has moved since its part appeared,
gone with the seat. `SHOW_VTOL` False hides the row everywhere. Tests: in `test_readouts.py`,
`test_vtol_only_after_it_has_moved`, `test_the_stream_lost_forgets_the_vehicle`, eight for TM-19 (a
reading that starts RETRACTED and never moves, the Liberator of 2026-12-07; a word read in the settle
second; another vehicle's last word; only a change shows the row and remembers the class, these four
failing on main at `8ac7522`; a power-on change; a class remembered shows its row at once; a change
on a message without the class, remembered from the next; each change makes the class the newest),
and six for TM-17
(VTOL out with the seat left and taken again, a message without the vehicle's name, another class
that has not moved, a class that never moved, a vehicle with no class, the cap) and one that only a
class-shaped name is kept, each failing on main at `13e3713`; the one for no class keeps the old
rule, so on main its behavior part passes and only its last line, which reads the memory, errors;
and in the browser
`ReadoutsInTheBrowser.test_vtol_absent_until_it_moved_then_it_stays` (a seat change at the end).
Because the service remembers classes, a browser test that needs no VTOL row on a ship uses a class
no test of its service moves (`TEST_Vtol_Probe`, `ORIG_m80`): the default Golem's VTOL moves in
others. A browser test that needs the row moves the VTOL within its own stay first (since TM-19 a
reading that never changes in a stay draws none), so it holds whatever ran before it, and checks
that the row is drawn: through `_StreamPage.vtol_out_first`, the three that seat the ship of
`LONGEST` (`test_the_band_s_lines_at_1920_and_1080_nothing_cut`,
`test_nothing_under_18_px_with_the_band`, `test_mining_combat_and_now_still_fit_with_the_band`) and
`test_the_two_row_cells`; and in `test_page_rig.py`, `RigLayoutWithTheBand.band("on")` (its Golem's
VTOL out at 185 m/s, then in at 186). The Liberator draws no row (*Known limits*, "The Liberator draws no VTOL row").
