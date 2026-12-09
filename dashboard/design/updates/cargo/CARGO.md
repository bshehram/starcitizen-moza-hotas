# Cargo with contracts held, Cargo with trade, and the goods table: the design to build

The tracked design of UPDATES phase 4's Cargo (stage CG-D), for the builder of CG2 (filed Dec 9 2026, task T512). Chosen by
the user on Dec 9 (about 7:53 AM, through the lead), from the side-by-side captures after review T500's confirming round:
**Q1 A**, the stop list by place (a heading per place, each row tagged with its contract when more than one is held), and
**Q2 A**, the picked goods as half cards (PG-17's half cards widened from picked ores to picked goods). Told to the user with
the questions, with no objection: D8, on Cargo only the contract card's title gives way last (level 1.9)
(`.claude/scbot/notes/UPD4/RULINGS.md`, "The user's choice of the Cargo design"). Drawn by T496 from
`.claude/scbot/notes/UPD4/briefs/CG-D.design.brief.md` and the rulings U97 to U115; review T500's findings answered in fix
round 1 (T504, its section near the end), and the review's confirming round READY. Drawn on the built look
(`dashboard/web/style.css` at `2dff1ad`), the chosen Combat design's `combat.css` (`dashboard/design/updates/combat/`) and
`design/type/TYPE.md`'s rule; what is new is `cargo.css` alone. The data is the models' shapes (CG1a "The model", CG1b
"Part M"). Drawn and measured in a mockup, which stays git-ignored in `dashboard/data/design/updates/cargo/` (54 screens,
432 captures and the 8 side-by-side ones the user chose from, the two options not chosen among them). **Drawn, not built:** no screen here has been seen on the real panel,
and no pointer has touched the table. Every text is invented.

## What it is for

Three things the user looks at. **Cargo with contracts held:** every held cargo contract's stops, by place, so that from the
seat the eye reads, in this order, the stop under way, whether what is still to deliver fits the grid, where the other stops
are, and then the game's own record of the haul. **Cargo with trade:** with no contract, the picked goods as cards (where each
is cheapest, where it pays most, the margin, an estimate for a full grid, the price here), or at a terminal with nothing
picked what it sells that pays more elsewhere, and the session's trades added up. **The goods table:** where up to six goods
are picked, with the mouse, before or after flying. Travel and Selling each gain a few lines.

## What wins

- **With a contract, the lead does not move.** The hero (the built `.act__hero.figs`) keeps "This stop" as its first and
  largest figure (`--hero`, 120 px; "you are here" in the accent when `this_stop.here`), and the contract card keeps its place
  and its built look, its current objective the sentence lead (TYPE.md's rule, `.obj--now .obj__t`).
- **Second: the grid's answer, in the hero.** The hero's third figure is the manifest's `grid` (its title, the grid's size, and
  `grid.sub`: "room to spare", "exactly full", "8 SCU more than the grid", "?", "cargo grid"). It is read right after the stop,
  before any list. When the model sends `tone` "warn" its sub is the records' toned line (`.cln--warn`, combat.css: pane fill, a
  4 px `--c-warn` bar, the warn icon) inside the figure; otherwise the built plain `.fig__sub`. "?" is always plain.
- **Between them, what the grid answers to.** The hero's middle figure (where the built "Contract" figure stood) is
  **Still to deliver**: `left.scu` large, and "at least" on the figure's own line before the number when `left.at_least` ("at
  least 46 SCU"; where the column is too narrow for both, "at least" stands whole above the number), "?" alone when `left.scu`
  is null; under it **IN ALL** and `total.text`, a caption word and the model's words. So the whole size reads as
  the measure of the hauls and the large figure as the one the grid compares, never as two totals. Absent when `total` is null
  (couriers only: H4).
- **Third: the manifest**, beside the card in the side column (where Combat's records pane stands), "Stops by place".
- **Fourth: the record** (`brief`), the records pane under the manifest, captioned "From the game's records": its one line,
  then each order. It gives way first.
- **With no contract, the trade leads**: the picked goods' cards (G1), else what this terminal sells that pays more elsewhere
  (G3), else after a buy today's "Bought" sentence (G4); the session's trades follow.
- **H6, a haul and a trade at once:** the haul wins. The cards and the trades stand after the contract row and give way before
  everything of the haul and before the controls; the first card goes last of them.

## Layout

One column, the built order. Portrait first (1080 x 1920 at 100 %), landscape kept working.

**Cargo with a contract (H):** head (`CARGO` · where) · hero (three figures, equal columns, as built) · the row (built
`.act__main` with its built columns, 1.25 : 1, and 1.5 : 1 from aspect 1.7; `.cg-main`): the contract card, and a side pane (`.act__ref.frame.cg-side`) holding the
manifest (`.cman`) and under it the record (`.cbr.cg-rec`) · in H6 the goods cards and the trades · the controls (built, level
3, its type steps first). In every frame the row keeps two columns: the view region is 1080 px or wider.

**Cargo with trade (G):** head · the cards (`.act__hero.gcards.frame`, the picks' line over the cards with `goods_from` at its
right and the switch when there is one) or the buy-here table (`.selltab.cg-bh`) or today's "Bought" lead · the trades
(`.act__ref.frame.cg-trades`) · the controls.

**Travel (V):** the built destination pane · (with a plan) the built `travel__body` (legs, the plan's "On arrival") · the two new
small blocks in one row (`.cg-there`: "Your stops there", "Prices there"; side by side from a 1000 px view, so in every frame; stacked below) ·
the place's own "On arrival" small block when there is no plan list · the controls.

**Selling (V3, V4):** head · **Your goods** (the built `.selltab` and its `.sr--p` rows, a `why` tag in the row's first cell) ·
the built table for the place or the plan.

**The goods table (T):** a layer over the view region (built `.layer`, `.otab`), the ore table's look with other columns.

## Each element

### The hero with a contract (H)

| Figure | Caption | Large | Under it | Example (mockup) |
| --- | --- | --- | --- | --- |
| This stop (built) | "This stop", "This stop · you are here" (accent) | `this_stop.big` + `unit` | `this_stop.sub` | "12 SCU off", "Titanium, at Example Station" (H2); a word as the figure, "Data Probe · to drop off" (H4, built `fig--word`) |
| Still to deliver (new use of the built `.fig`) | "Still to deliver" | "at least" (`.fig__al`: the unit's size, 500, `--c-text`) before `left.scu` + "SCU" on the figure's line when `left.at_least`; the line wraps (`.fig__line--al`), so "at least" goes whole above the number where both do not fit (H6, H8); "?" alone when `left.scu` is null | "IN ALL" (`.fig__k`, the caption's look) + `total.text` | "STILL TO DELIVER / at least 46 SCU / IN ALL at least 58 SCU" (H2); "at least / 2,456 SCU / IN ALL at least 3,488 SCU" (H6); "? / IN ALL ?" (H7) |
| The grid (built `.fig`) | `grid.title` | `grid.big` + `grid.unit` | `grid.sub`, plain; toned (`.fig__sub--warn`, a `.cln--warn`) only when `grid.tone` is "warn" | "Drake Golem OX grid 64 SCU · room to spare" (H1); "8 SCU more than the grid", toned (H3 before) |

With `this_stop` null (H7) the hero is the built `.cargo__lead`: "No stop under way" and "No pickup or drop-off is under way."
with the two manifest figures beside it (`.cargo__figs`), whose
captions wrap to a second line there rather than the built one-line cut (fix round 1). With the manifest null (no cargo contract held) the hero is today's.
**The manifest's figures replace today's "Contract" and grid figures whenever the manifest is drawn** (from one contract):
`contract_total` and `grid` stay in the model untouched (U98) and are not drawn then.

### The contract card (built `contractCard(c, "normal")`)

As built, with one change: **the manifest replaces the card's stop list always, from one contract on** (the brief's question).
The card then draws its objectives as it does when a contract has no stops (the current one the sentence lead, the others at
cut 2 as built). **On Cargo the card's title has a level, 1.9** (fix round 1): it is the last unit to give way, after the
card's other objectives, and goes only where nothing else is left (H6 in L-on with the bar). With one contract the manifest says what the stop list said, by place; drawing it from two on would move the
stops from the card to the side pane the moment a second haul is accepted, a jump the eye has to follow. "Delivery window: ?"
stays on the card's count line (the block's own; Cargo's `brief` does not repeat it).

### The manifest (`.cman`, new; its rows are the built `.stop`)

- **Head:** the caption "Stops by place". No count words: the card's "Contract 1 of 3" says how many.
- **"Pickup: ?"** (`pickup.text`, the model's words) first, a plain line with the pin icon (`.cln`, never toned).
- **A place:** the pin icon, the place's name (`clamp1`, 21 px, 600), and "YOU ARE HERE" in the accent cap when `here`
  (the built hero's words). A place whose `place` is null reads "?" beside its pin (H8): the place has a fixed slot.
- **A stop** (the built `.stop` grid in three columns: the 32 px mark, the words, the figure). **The figure** is the built
  `.stop__scu` ("0/12 SCU" for a drop-off, from `done` and `scu`; a pickup's `scu` alone, "18 SCU", as the built list draws
  them), `--t-l`, never shrinking and never cut. **The words:** `what` (`clamp1`, the only part that clamps), and under it the
  kind line: "DROP OFF" / "PICK UP" (the built `.stop__kind`) and, when `contracts` is above 1, "· CONTRACT 2" (cap style,
  `--c-text-3`). Where the kind and the tag do not fit beside the figure the tag goes whole under the kind, a third line (H6's
  "1,024/2,816" in portrait), never cut. **A stop with no SCU figure** (`scu` null: a courier's item, "0 of 12 boxes") draws
  the model's `text` whole on up to two lines (`clamp2`): its figure is inside the text, which is never split. A stop whose
  `text` is null shows its kind line alone (H8): *mine*, no "?" there, since the kind already says what the stop is.
- **The four states** (`state`, the model's word, never the text):

| `state` | Mark | Row | Kind word |
| --- | --- | --- | --- |
| now | `i-now`, accent | pane fill, a 3 px accent inset bar, words 600 in `--c-text`, the figure accent | accent |
| open | `i-dot`, `--c-text-3` | plain, words `--c-text` | `--c-text-3` (built) |
| done | `i-check`, `--c-ok` | words `--c-text-3` | `--c-text-3` |
| failed | `i-x`, `--c-bad` | words and figure `--c-bad`, struck through 1 px | `--c-bad` |

- **`notes`** at the pane's foot, under a hairline, each a plain `.cln` with the dot icon, the model's words. *Mine:* the
  `no_pickup` note is not drawn while `pickup` stands and `contracts` is 1: it says "Pickup: ?" a second time (H1, H7).
- **"+N more"** (`.cman__more`): the model's `more` plus the rows the fit dropped, as built lists count them.

### The record (`brief`, the records pane's look)

The caption (`brief.caption`), then the record's line (`brief.line`, `clamp2`, the doc icon), then one line per order
("Quartz 24 SCU"; with a box size "Titanium 34 SCU · boxes up to 16 SCU"; an order with no `what` reads its text alone, "3
items"), `clamp1`, the box icon; "+N more" counts `orders_more` and the dropped orders. **`orders_line` is not drawn**: the order
lines say the same, one each. Absent with `brief` null (H5): nothing stands in its place.

### The goods cards (G1, G2, G5, H6)

The picks' card (`.ore`, combat.css's `.fams__top` line over them): the line "Your picks · 4:11 PM" (the picks' text) with
`goods_from` at its right ("UEX, newest Dec 2", once per block) and, in G5, the switch. A card: the good's name (`.ore__name`)
and at the head's right its margin (`margin.text`, 32 px, `--c-text-3` when `margin.value` is below 0); under it `for_ship`
whole (it starts "est."; plain `--c-text-2`, never a warning look); then label rows (`.ofacts`, one column):

| Label | Value | Example |
| --- | --- | --- |
| BUY AT | `buy.price` (`buy.date`) at `buy.at`, `buy.system`; "HERE" (accent cap) after the date, before the place, when `buy.here` | "**7,100** (Dec 2) at Example Mining Outpost, Stanton" |
| SELL AT | the same from `sell` | "**9,400** (Nov 26) at Example City, Stanton" |
| BUY HERE | `at_here.buy.price` (`date`) | "**7,300** (Dec 1)" |
| SELL HERE | `at_here.sell.price` (`date`) | "**6,900** (Nov 28)" |

**Whose side a price is on.** The labels are verbs of the user's: BUY AT is where the user buys it cheapest (the model's
`buy`, what a terminal charges), SELL AT where the user sells it best (`sell`, what a terminal pays), BUY HERE and SELL HERE
the same at the terminal the user stands at (`at_here.buy`, `at_here.sell`). Selling's tags and the table's heads use the same
verbs ("Buy at", "Sell at", "Buy here", "Sell here"). Only Travel's lines speak from the terminal's side, in T277's own words
("Buys Titanium at 9,400" is a price the user sells at), and they stand under the caption "What terminals there buy and sell" (the block called "Prices there" in this file), which says
whose side they speak from.

A row is absent where its source is null; a card with no price at all is its name alone (G2, G6 with no price table). One to
three goods are full cards; four to six are half cards (two to a row, three where the view is 1500 px wide or more): the
user's choice (Q2 A, Dec 9), which widens PG-17's half cards from picked ores to picked goods.

### Buy here (G3: at a terminal, nothing picked)

The built Selling table's look (`.selltab`, `.sr` rows) with a fourth column: caption "Sold here, pays more elsewhere", the
source once (`buy_here.from`) and the way to the goods table ("Goods table", quiet, U111) in its head; columns WHAT (the
name, and under it `for_ship`), BUY HERE (`buy` with its `date`), SELL AT ("**9,400** (Nov 26) at Example City, Stanton", the
place last so the clamp cuts it, never the date), MARGIN. `where` is the head's place (the view's where line).

### The trades (G4, G7, H6)

Caption "Trades this session", "as logged" at its right. The fixed columns are in `em` of the row's size (fix round 1), so they
grow with the tall frame's type step. A row: BOUGHT / SOLD (cap), what (500), the quantity ("64 SCU", or
the model's "8 as logged"), the amount, the place (`--c-text-3`; on its own second line below a 1100 px view), the time. Then
SPENT, EARNED, NET (the model's words, NET with its sign) on one line under a hairline; absent when the model sends them null
(G4 "the list was cut": the rows stand with no sum). Then `open` lines and `last_session` as plain `.cln` lines (coin and clock
icons), the model's words ("Titanium: Bought 4:12 PM, no sale logged since").

### Travel's two groups (V1, V2) and Selling's goods (V3, V4)

"Your stops there" (`stops_there`, the box icon) and "Prices there" (`goods_there`, the sell icon, asof "each dated"), each the
built small block (`hBlock`, one line a row, `clamp1`), the place as the first block's asof. They stand after the plan's
`travel__body` and before the place's own "On arrival". "Prices there" is captioned **"What terminals there buy and sell"**
(fix round 1): T277's lines speak from the terminal's side, and the caption says so. Its lines wrap to two (`clamp2`): the
longest, "Sells Recycled Material Composite at 123,456 (Nov 26)", keeps its figure and date in P-off. Selling: **Your goods** above the place's or the plan's table, the
row's `why` as a tag under its name ("BOUGHT" in the accent, "PICKED" in `--c-text-3`); a commodity standing in both tables
keeps both rows (U109, V3: Titanium).

### The goods table (T) and "Picked" (P1)

The ore table's component (`.otab`, `.orow`, `.colh`, `.tick`, `.seg`), title `GOODS` with the box icon, "124 goods with a
price · at Example Mining Outpost" (the count and `picks.goods.here_name`), `prices_from` once at the right. The bar: the
system filter (Nyx, Pyro, Stanton, All), "Sold here" and "Bought here" (checkboxes, built `.seg`; drawn only when
`picks.goods.here` is not null), the count ("3 of 6 picked"), the send ("Show 3 goods"), Back. The first time, one line says what
the table is for (T1).

| View region | Line 1 | Line 2 |
| --- | --- | --- |
| under 1700 px (P-on, P-off, L-on) | tick · GOODS · MARGIN · BUY AT ("**7,100** (Dec 2) Example Mining Outpost") · SELL AT | HERE "you buy 7,300 (Dec 1) · you sell 6,900 (Nov 28)" (only at a place) · SYSTEMS "Buy in Stanton · sell in Pyro" |
| 1700 px and wider (L-off) | the same, then BUY HERE and SELL HERE as columns (at a place) | SYSTEMS |

It opens sorted by MARGIN, the highest first, the ticked rows first, rows with no margin last. GOODS, MARGIN, BUY AT and SELL
AT sort on a click (by the name, `margin.value`, `buy.value`, `sell.value`). **The here columns do not sort** (quiet heads):
they are worded only, and no key is asked for. A row that cannot be picked: a dashed, disabled tick and "can't be picked"
beside its name. The seventh pick is refused in place, as the ore table's. A margin below 0 in `--c-text-3`. States: loading,
"could not be built" and the older service in the built `.vfail` look; no price table: the heads and one line, "No price table
on this PC: there are no goods to pick." `left_out`: "1 picked good is not in the price table." under the bar.

"Picked" (TRACKER.md's `c-full`): the GOODS row lists the goods (`clamp2`), "Picked 4:11 PM", and its buttons "Goods table",
"Clear" and, when `can_switch`, the switch ("Show the plan" or "Show my picks"); with `left_out` a second line "1 picked good is
not in the price table".

## The order of giving way (`data-cut`, the highest first; a kind leaves every card at once)

PICKS.md's way: the fit drops units, the highest level first, later before earlier at one level, then puts back what fits.
**With a contract (H):** the controls' type steps (8, built) · a control past the sixth (7, built) · the record's orders, the
last first, counted (6.6) · the record's line (6.5) · done and failed stops, the last first, counted on "+N more" (6.4) · the manifest's
notes (6.3) · *(H6 only)* the trades' rows past the third, counted (6.0), the cards' kinds (BUY HERE and SELL HERE 5.9, the
estimate 5.7, BUY AT 5.6, SELL AT 5.5), the cards after the first (4.6, counted), the whole cards block (4.5), the trades (4.4)
· the controls (3, built) · the card's one-line brief (2.5, built) · open stops, the last first, counted (2.4) · the card's
other objectives (2, built) · the card's title (1.9, fix round 1: only H6 in L-on with the bar reaches it). **The row itself has no level** (the built Cargo's row went at 2 with the stop list in it): it holds
the current objective, which never goes. **Never:** the head, the hero (the stop under way, the grid's answer, toned or not), the card's
current objective, the stop marked "now", "Pickup: ?", a place's name while one of its stops is drawn.

*Mine, against the Architect's suggestion:* the notes (6.3) outlast done stops (6.4): a note says why a figure reads "at
least" or "?", a done stop says what is behind the user. And in H6 the trade blocks go before the controls: while a haul is
held the trade is the second thing, and the controls are the stick's reference.

**With trade (G):** the controls' steps (8) · today's "Sells best" lines under the Bought sentence (7.5, built) · a control past the sixth (7) · buy-here rows past the third, counted (6.8) · the
trades' rows past the third, counted (6.0) · the cards' kinds: BUY HERE / SELL HERE (5.9), the estimate (5.7), BUY AT (5.6),
SELL AT (5.5) · the controls (3) · the cards after the first, the last first, counted on "+N more picked" (2.9). Never: the
head, the line over the cards with the switch and `goods_from`, the first card's name and margin, the "Bought" sentence.

**Travel:** the place's "On arrival" (7.5, built) · "Prices there" (7.4) · "Your stops there" (7.3) · as built after. The
plan's list never gives way to them (its level, 2, is under both).

## How many fit, and the rest measured [seen, the mockup, Dec 9, fix round 1]

Measured by `measure.js` and T396's `paint.js` in the rendered page (headless Edge through `tools/headless.py`), each screen in
the four frames with and without the hand-pick bar, after the fit. Each cell: drawn / sent for the manifest's stops (`st`), the
goods cards (`cd`), the buy-here rows (`bh`), the trades' rows (`tr`), Travel's new lines (`th`),
Selling's rows (`sr`), the record's lines (`rec`), the manifest's notes (`nt`), and the table rows wholly in sight (`rows`).
"ok" is a screen with none of these. "OVER" would be a view that scrolls; none does, in any of the 432 frames (54 screens, the two options turned down among them: their rows are left out here), H6 in
L-on with the bar included (38 px over before fix round 1). The model sends at most 16 stops, 6
cards, 8 buy-here rows and 6 trades; what a frame cannot hold the page counts into "+N more".

**Smallest text: 18 px** outside the controls block, in every screen and frame (paint.js, every drawn text node; nothing painted
past its box and no two texts overlap, at the longest values). The controls block takes its built type steps (PG-14) where a frame
is short (to 16, 14 or 12 px), its own exception, as on Mining and Combat (counted in the first run, 65 of 360; not counted again).
**No figure, date, "at least" or "?" is cut** in any frame: T504's probe (`trunc2.js`) lists every drawn text that is cut and the
characters it hides; the only hidden digits are in H6's 300-character objective, cut after four lines by TYPE.md's rule, and in
the goods table's scroller (rows below it are scrolled, not cut). **H1 and H2 draw the objective, the stop under
way and the grid's answer in P-on and P-off, in a seat and with the bar.** The grid's line is toned in `h3-before` and
`h3-atleast` and plain in `h3-after`; H2's "?" is plain; no "?" is toned anywhere; every estimate starts "est."; no screen holds
"aboard" or "loaded" (all measured). A view 1 px over (14 frames, none more) is rounding within the fit's tolerance. The regions measured are PICKS.md's: in a seat
1006, 920, 1486, 1400 (portrait) and 838, 752 (landscape); bare 1103, 1017, 1583, 1497 and 891, 805; over Now 811 and 725 in
landscape.

| Screen | P-on | P-on bar | P-off | P-off bar | L-on | L-on bar | L-off | L-off bar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| h1 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 1/2 | st 2/2 rec 1/2 | st 2/2 rec 1/2 | st 2/2 rec 0/2 |
| h2 | st 4/8 rec 0/2 nt 0/2 | st 4/8 rec 0/2 nt 1/2 | st 8/8 rec 0/2 nt 2/2 | st 6/8 rec 0/2 nt 2/2 | st 3/8 rec 0/2 nt 2/2 | st 3/8 rec 0/2 nt 0/2 | st 3/8 rec 0/2 nt 1/2 | st 2/8 rec 0/2 nt 2/2 |
| h3-before | st 3/3 rec 1/2 nt 1/1 | st 3/3 rec 0/2 nt 1/1 | st 3/3 rec 2/2 nt 1/1 | st 3/3 rec 2/2 nt 1/1 | st 3/3 rec 0/2 nt 0/1 | st 3/3 rec 0/2 nt 0/1 | st 3/3 rec 0/2 nt 0/1 | st 3/3 rec 0/2 nt 0/1 |
| h3-after | st 3/3 rec 1/2 nt 1/1 | st 3/3 rec 0/2 nt 1/1 | st 3/3 rec 2/2 nt 1/1 | st 3/3 rec 2/2 nt 1/1 | st 2/3 rec 0/2 nt 1/1 | st 2/3 rec 0/2 nt 1/1 | st 2/3 rec 0/2 nt 1/1 | st 2/3 rec 0/2 nt 1/1 |
| h3-atleast | st 3/3 rec 0/2 nt 2/2 | st 3/3 rec 0/2 nt 1/2 | st 3/3 rec 2/2 nt 2/2 | st 3/3 rec 2/2 nt 2/2 | st 3/3 rec 0/2 nt 2/2 | st 3/3 rec 0/2 nt 0/2 | st 3/3 rec 0/2 nt 0/2 | st 3/3 rec 0/2 nt 0/2 |
| h4 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 2/2 | st 2/2 rec 0/2 |
| h5 | st 2/2 | st 2/2 | st 2/2 | st 2/2 | st 2/2 | st 2/2 | st 2/2 | st 2/2 |
| h6 | st 6/16 cd 0/3 tr 0/3 rec 0/9 nt 2/2 | st 6/16 cd 0/3 tr 0/3 rec 0/9 nt 0/2 | st 10/16 cd 0/3 tr 0/3 rec 0/9 nt 1/2 | st 9/16 cd 0/3 tr 0/3 rec 0/9 nt 0/2 | st 4/16 cd 0/3 tr 0/3 rec 0/9 nt 2/2 | st 4/16 cd 0/3 tr 0/3 rec 0/9 nt 0/2 | st 5/16 cd 0/3 tr 0/3 rec 0/9 nt 0/2 | st 4/16 cd 0/3 tr 0/3 rec 0/9 nt 0/2 |
| h6-usual | st 2/2 cd 2/3 tr 0/3 rec 0/2 | st 2/2 cd 0/3 tr 0/3 rec 2/2 | st 2/2 cd 1/3 tr 3/3 rec 0/2 | st 2/2 cd 0/3 tr 3/3 rec 2/2 | st 2/2 cd 0/3 tr 0/3 rec 1/2 | st 2/2 cd 0/3 tr 0/3 rec 1/2 | st 2/2 cd 0/3 tr 0/3 rec 1/2 | st 2/2 cd 0/3 tr 0/3 rec 0/2 |
| h7 | rec 2/2 nt 1/1 | rec 2/2 nt 1/1 | rec 2/2 nt 1/1 | rec 2/2 nt 1/1 | rec 2/2 nt 1/1 | rec 2/2 nt 1/1 | rec 2/2 nt 1/1 | rec 2/2 nt 1/1 |
| h8 | st 7/16 rec 0/2 nt 0/3 | st 6/16 rec 0/2 nt 0/3 | st 10/16 rec 0/2 nt 1/3 | st 10/16 rec 0/2 nt 0/3 | st 4/16 rec 0/2 nt 1/3 | st 4/16 rec 0/2 nt 0/3 | st 4/16 rec 0/2 nt 2/3 | st 4/16 rec 0/2 nt 0/3 |
| g1 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 |
| g2 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 |
| g3 | bh 7/8 | bh 6/8 | bh 8/8 | bh 8/8 | bh 5/8 | bh 4/8 | bh 5/8 | bh 4/8 |
| g4 | tr 6/6 | tr 4/6 | tr 6/6 | tr 6/6 | tr 3/6 | tr 4/6 | tr 6/6 | tr 5/6 |
| g1-bare | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 | cd 6/6 |
| g2-bare | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 |
| g3-bare | bh 8/8 | bh 7/8 | bh 8/8 | bh 8/8 | bh 6/8 | bh 5/8 | bh 6/8 | bh 5/8 |
| g4-bare | tr 6/6 | tr 6/6 | tr 6/6 | tr 6/6 | tr 4/6 | tr 3/6 | tr 6/6 | tr 6/6 |
| g2-noship | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 |
| g4-nosum | tr 6/6 | tr 6/6 | tr 6/6 | tr 6/6 | tr 4/6 | tr 4/6 | tr 6/6 | tr 6/6 |
| g5-plan | ok | ok | ok | ok | ok | ok | ok | ok |
| g5-picks | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 | cd 3/3 |
| g6 | ok | ok | ok | ok | ok | ok | ok | ok |
| g6-noprice | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 | cd 4/4 |
| g7 | ok | ok | ok | ok | ok | ok | ok | ok |
| v1 | th 6/6 | th 6/6 | th 6/6 | th 6/6 | th 6/6 | th 6/6 | th 6/6 | th 6/6 |
| v2 | th 2/6 | th 0/6 | th 6/6 | th 2/6 | th 0/6 | th 0/6 | th 0/6 | th 0/6 |
| v3 | sr 8/8 | sr 8/8 | sr 8/8 | sr 8/8 | sr 8/8 | sr 6/8 | sr 8/8 | sr 6/8 |
| v4 | sr 5/5 | sr 5/5 | sr 5/5 | sr 5/5 | sr 5/5 | sr 5/5 | sr 5/5 | sr 5/5 |
| t1 | rows 8 | rows 7 | rows 14 | rows 13 | rows 6 | rows 5 | rows 6 | rows 5 |
| t2 | rows 8 | rows 7 | rows 15 | rows 14 | rows 6 | rows 5 | rows 6 | rows 5 |
| t3 | rows 8 | rows 7 | rows 14 | rows 13 | rows 6 | rows 5 | rows 6 | rows 5 |
| t4 | rows 8 | rows 7 | rows 11 | rows 11 | rows 6 | rows 5 | rows 6 | rows 5 |
| t5 | rows 8 | rows 7 | rows 15 | rows 14 | rows 6 | rows 5 | rows 6 | rows 5 |
| t6-loading | ok | ok | ok | ok | ok | ok | ok | ok |
| t6-build | ok | ok | ok | ok | ok | ok | ok | ok |
| t6-missing | ok | ok | ok | ok | ok | ok | ok | ok |
| t6-noprice | ok | ok | ok | ok | ok | ok | ok | ok |
| t7 | rows 8 | rows 7 | rows 14 | rows 13 | rows 6 | rows 5 | rows 6 | rows 5 |
| t1-now | rows 8 | rows 7 | rows 14 | rows 13 | rows 5 | rows 4 | rows 5 | rows 4 |
| t3-now | rows 8 | rows 7 | rows 14 | rows 13 | rows 6 | rows 4 | rows 6 | rows 4 |
| t2-now | rows 8 | rows 7 | rows 15 | rows 14 | rows 6 | rows 5 | rows 6 | rows 5 |
| t4-now | rows 8 | rows 7 | rows 11 | rows 11 | rows 6 | rows 5 | rows 6 | rows 5 |
| t5-now | rows 8 | rows 7 | rows 15 | rows 14 | rows 6 | rows 5 | rows 6 | rows 5 |
| t6-loading-now | ok | ok | ok | ok | ok | ok | ok | ok |
| t6-build-now | ok | ok | ok | ok | ok | ok | ok | ok |
| t6-missing-now | ok | ok | ok | ok | ok | ok | ok | ok |
| t6-noprice-now | ok | ok | ok | ok | ok | ok | ok | ok |
| t7-now | rows 8 | rows 7 | rows 14 | rows 13 | rows 5 | rows 4 | rows 5 | rows 4 |
| p1 | ok | ok | ok | ok | ok | ok | ok | ok |
| p1-leftout | ok | ok | ok | ok | ok | ok | ok | ok |

Smallest text drawn: 18 px

| Screen | Frame | Toned (data-tone warn) | Grid's answer |
| --- | --- | --- | --- |
| h1 | P-on | none | room to spare |
| h2 | P-on | none | ? |
| h3-before | P-on | 8 SCU more than the grid | 8 SCU more than the grid |
| h3-after | P-on | none | room to spare |
| h3-atleast | P-on | at least 6 SCU more than the grid | at least 6 SCU more than the grid |
| h4 | P-on | none | cargo grid |
| h5 | P-on | none | room to spare |
| h6 | P-on | at least 2,056 SCU more than the grid | at least 2,056 SCU more than the grid |
| h6-usual | P-on | none | room to spare |
| h7 | P-on | none | ? |
| h8 | P-on | at least 1,376 SCU more than the grid | at least 1,376 SCU more than the grid |

Problems found by the script (none expected):


The lead cut by TYPE.md's rule (a digit in its cut tail, allowed): 6 frames, ['h6']

## "?" and absent

"?" stands only where the model sends it, in a slot of its own: the hero's Still to deliver (`left.scu` null: "?" large, "IN
ALL ?"), the grid's sub (`grid.sub` "?"), "Pickup: ?", and a place whose `place` is null (the page's "?" in the place's slot,
H8). **"?" is never toned** (measured: `qToned` 0 on every screen and frame). Absent: the Still to deliver figure with `total`
null (H4); the record with `brief` null (H5); a card's row whose source is null, the margin and the estimate where null (G2);
`goods_from` null (G6 with no price table); the sums when null (G4, cut list); the stop's words when `text` is null (H8); the
manifest's notes with none.

## Rules a build could get wrong

- **Tone by the key, never by the word.** The grid's sub is toned only by `grid.tone` "warn"; "more than the grid" with a
  null tone is plain. H3 shows the line toned before the delivery and plain after it, from the model's tone alone.
- **The large figure is `left`, not `total`.** The grid answers to what is still to deliver (U115); `total` is the line
  under it. Drawing `total` large would warn until the contract ends.
- **"at least" is drawn from `left.at_least`**, not read from the text, on the figure's own line before the number; it is
  never in the caption (the built caption clamps to one line) and never cut. The text is never split.
- **A stop's figure is its own column** (the built `.stop__scu`, from `done` and `scu`): it never shrinks; the name clamps, and
  the contract tag goes whole to a line of its own before anything is cut. With `scu` null the model's `text` stands whole.
- **The manifest replaces the card's stop list from one contract on**, and the card then draws its objectives.
- **The contract tag only from two contracts** (`contracts` above 1), on the kind line, "· CONTRACT 2".
- **The card's title gives way last (1.9)**, on Cargo only, so that no view scrolls at the fullest.
- **A place goes with its last stop**: when the fit drops every stop of a place, the place's name goes too.
- **The `no_pickup` note is not drawn while `pickup` stands and `contracts` is 1.**
- **Clamp the place, never the figure or the date**: a card's or a row's price and day stand first, "HERE" after the day, the
  place last.
- **"est." is the model's**, the first word of every `for_ship`; it is drawn in the plain look, never the warn look.
- **No screen says "aboard" or "loaded"**: the built empty block's second line says "what is aboard" today, and this design
  words it "Stops come from contracts and trades from the log; the log cannot see the cargo grid." (G6, G7).
- **Half cards from four goods**, and the name clamps to one line on a half card (PICKS.md's rule for picked ores).
- **The table's here columns are worded only**; their heads do not sort.

## New to the system, and reused

**New** (`cargo.css`, built tokens only, no new color, size, line or kind of container): "at least" on the figure's line (`.fig__al`, the unit's look in
`--c-text`, on a line that wraps: `.fig__line--al`, `.fig__nu`) and "IN ALL" (`.fig__k`, the caption's look); the toned figure sub (`.fig__sub--warn`, which is combat.css's `.cln--warn`
inside a figure); the manifest (`.cman`: place heads, the built `.stop` rows in three columns with the built `.stop__scu` figure, the kind line
`.cman__k` with the contract tag, four state looks); the card's title as a fit unit on Cargo (level 1.9); H7's
two figure captions wrapping (`.cargo__figs .fig > .cap`); the
goods card (`.gcard` on the built `.ore` and `.ofacts`, with the margin at the head's right); the buy-here row (`.bhr`, the
built `.sr` with a fourth column); the trades rows and sums (`.trow2`, `.tsum`); Travel's pair of small blocks (`.cg-there`);
Selling's row tag (`.sr__why`); the goods table's columns (`.otab--goods`, `.grow__*`). **Reused:** the built hero figures,
contract card, `.stop`, `.selltab`/`.sr`, `hBlock`, `.otab`/`.orow`/`.colh`/`.tick`/`.seg`, the picks' line over the cards
and switch, the desk panel's `ppick` rows, the controls; combat.css's `.cln`, `.cbr` (the records pane) and `.fams__top`.
**A change to the system, the user's choice (Q2 A, Dec 9):** the half card for goods (PG-17 kept half cards for picked ores
only; it now covers picked goods too).

## Model keys the design needs that the two briefs' models lack

- **`goods_line`** (Cargo): the line over the cards, "Your picks · 4:11 PM", null with no cards; as Mining's `ores_line`
  (`views._ores_line`). Without it the page would have to reword `picks.goods.text` ("Picked 4:11 PM").

Nothing else: the hero draws `left.scu`, `left.at_least`, `total.text`, `grid.*`; the tag draws `contract`; the table's here
columns sort by nothing (no `at[here]` value key is asked for).

## Found in the brief (for an Architect)

1. **G6 with no price table** says "cards without figures", but G6 is "nothing picked": cards need picks. Drawn as goods
   picked, no price table (`g6-noprice`).
2. **"aboard" on today's view.** The built empty block's line "The log cannot see what is aboard: ..." is on G6 and G7 as
   built; the done-when forbids the word. The design rewords the line (above); the wording is the user's to accept.
3. **`no_pickup` beside "Pickup: ?"** with one contract says the same thing twice (H1, H7): the design leaves the note out
   there.
4. **`orders_line`** says what the order lines say; the design draws the order lines only (each gives way on its own).
5. The goods `buy.here` mark: nothing in the brief says how a card says its cheapest buy is here; drawn as "HERE" after the day.



6. **H6 in L-on with the bar ran 38 px over** in the first draft (the built card at its fullest is taller than the 752 px
   region). Fixed in round 1 by a level for the card's title on Cargo (1.9, D8): a change to how the built card gives way on
   this view, the user's to accept. **In H6 the goods cards and the trades never stand** (a haul this full takes every frame),
   so `h6-usual` (one haul in the Liberator with the same three cards and trades) shows them standing under the haul (D4).
7. **H6's "1,440 SCU" cannot stand beside H6's own longest row.** "Recycled Material Composite 1,024 of 2,816 SCU" is one stop
   of 2,816 SCU, so no total that includes it can be 1,440 (the review's finding 7). Round 1 keeps the row in H6 (the stop
   under way, "Contract 12 of 30") and gives H6 the totals its stops add up to (at least 3,488 in all, at least 2,456 still to
   deliver, at least 2,056 more than the 400 SCU grid); the 1,440 values ("at least 1,440 SCU", "... still to deliver", "at
   least 1,376 SCU more than the grid") stand in H8, whose sixteen stops add up to them.
8. **"est. +1,234,500 for 1,440 SCU"** needs a ship with a 1,440 SCU grid, which no fleet ship has (the Liberator's is 400).
   Not drawn as such: H6's cards carry the Liberator's estimates ("est. +1,440,000 for 400 SCU", as wide).

## Turned down

- **Q1 B**, the same stops by contract, the place on each row (`h2-q1b` in the mockup): the place in the small type on
  every row, clamped first, and the stops at the place the user is at split between contracts. It drew more rows in the
  tight frames (H2: 8 of 8 against A's 6 of 8 in P-off with the bar).
- **Q2 B**, the six goods as rows of a small table (`g1-q2b`): shorter, the margins lined up, but a new kind of block on
  Cargo, and it clamps the places harder.

## This folder

- `CARGO.md`, this file.
- `cargo.css`: what is new to the stylesheet, against the built tokens (the chosen design only: the turned-down options'
  rules are cut out).
- `build.py`: the mockup's screen builder, with the invented data every screen draws in the models' shapes (the sums in
  its comments), cut to the chosen design. It runs only in the git-ignored mockup folder: it imports the picks mockup's
  page shells, and the screens link the mockup's copies of the built CSS and scripts. There it writes the same 52 screens
  as the mockup's own `build.py` (checked byte for byte, Dec 9: only `h2`'s title words differ, which are not drawn).
- The scripts the screens run are Combat's, filed beside `COMBAT.md`: `fit.js` unchanged, and `type.js` with `capBelow()`
  off on Cargo (one `return;`: Cargo's hero figure, This stop, is the built lead).
- `captures/`, from the mockup, the same pixels (re-saved losslessly), in a seat with the terminal band on (`P-on`) unless
  named; `_bar` adds the hand-pick bar, the tightest region. The two choices in the four frames: `h2` (Q1 A: three
  contracts, the stops by place) and `g1` (Q2 A: six goods as half cards), each `P-on`, `P-off`, `L-on`, `L-off`. With a
  contract: `h1` (one haul, usual lengths), `h3-before` (more than the grid: the toned grid line), `h4` (a courier: no
  SCU), `h6_L-on_bar` (the fullest, in the tightest landscape: the card's title given way last, D8), `h6-usual_P-off` (a
  haul in the Liberator with the goods cards and the trades standing under it: one card of three, the three trade rows), `h8` (the odd rows). With trade: `g2` (the cards' edges), `g3` (at a
  terminal, nothing picked: buy here), `g4` (after a buy: the trade run), `g6` (nothing to show). Travel and Selling: `v1`,
  `v3`. The goods table: `t2`. The desk panel's Picked: `p1`. Every other screen and frame, and the side-by-side captures
  the user chose from, are in the git-ignored mockup ("Captures" lists them all).

## Not proven

- Drawn, not built, not seen on the real panel. No pointer has touched the goods table or the switch.
- How a real haul prints its stops (every drop at the accept, or one at a time) is not known [verify, RULINGS "Not checked"]:
  the manifest is drawn from invented stops in the model's shape.
- The goods table's 124 rows are generated (names from a list, figures from a formula): a good's figures in the table are not
  the same as on the cards of the G screens. Only the layout is meant.
- The fit is the mockup's stand-in (`fit.js`, CB-D's copy of app.js `fit()`), and the type rule `type.js` (CB-D's, with its
  Combat-only `capBelow()` off: Cargo's hero figure is the built lead).
- The controls block's type steps (PG-14, built) draw it at 16, 14 or 12 px where a frame is short: the smallest text below
  counts every other text, and says where the steps were taken.
- The portrait frames' terminal band is padded as CB-D's capture did (52 px) only where the shell's band is one row; this
  shell's ship band is two rows in portrait, so no padding: the regions match PICKS.md's (1006, 920, 1486, 1400). The bare
  shell gets the view's 52 px margin alone (fix round 1: the first run padded the band too, and measured 1051 for 1103): the
  bare regions match PICKS.md's (1103, 1017, 1583, 1497), measured.

## Decisions

| # | Question | Recommendation (mine first) | What each costs | Answer |
| --- | --- | --- | --- | --- |
| Q1 | With several contracts, the manifest by place or the same stops by contract? | **A, by place** (`h2`): a flight goes place to place, and at a place every drop of every haul is done at once; the contract tag on each row keeps the haul. Both options draw the same facts on every row: what, the figure, the kind, the state, and the contract (A) or the place (B, in the accent where the user is). | **A costs** a head line per place, so in the tight frames it draws fewer rows than B (H2: 6 of 8 against 8 of 8 in P-off with the bar, see the fit table), and the haul a row belongs to is a small tag. **B costs** the place on every row, in the small type, and clamped first ("Example Deep S..."); the stops at the place the user is at are split between contracts, so "what do I unload here" is read from several groups. B reads which haul is done, which the card's count already says. | **A** (the user, Dec 9, about 7:53 AM) |
| Q2 | The six goods on Cargo: half cards, or rows of a small table? | **A, half cards** (`g1`): the picks' one look (Mining's half cards, PG-10), the margin large at each card's head, and every line drawn in every frame. | A widens PG-17 (half cards for picked ores only) to goods. B (`g1-q2b`) is shorter and lines the margins up, but it is a new kind of block on Cargo and clamps the places harder. | **A** (the user, Dec 9, about 7:53 AM) |
| D1 | The manifest replaces the card's stop list from one contract or from two? | from one (*mine*) | from two would move the stops when a second haul is accepted | - |
| D2 | Where the manifest stands | beside the card, the side column (*mine*), where Combat's records pane stands | full width under the hero would push the card (the objective) down | - |
| D3 | The notes before or after the done stops | notes outlast done stops (*mine*) | the Architect's order kept done stops longer | - |
| D4 | H6: trade blocks while a haul is held | after the contract row, giving way before the controls (*mine*) | they could outlast the controls; the haul is the view's subject | - |
| D5 | A null place, a stop with no words | "?" in the place's slot; the stop's kind alone (*mine*) | - | - |
| D6 | The `no_pickup` note with one contract and "Pickup: ?" | left out (*mine*) | drawn, it says the same twice | - |
| D7 | The built empty line's "aboard" | reworded: "Stops come from contracts and trades from the log; the log cannot see the cargo grid." (*mine*; the user's choice, Dec 9, about 8:05 AM) | kept, the screen breaks the brief's rule | - |
| D8 | What gives way when nothing else is left (H6, L-on with the bar) | the card's title, level 1.9, on Cargo (*mine*, fix round 1) | the count line would take the estimate's source with it; the contract line holds the number the manifest's tags refer to; a scroll was the first draft | told to the user with Q1 and Q2 (Dec 9): no objection |
| D9 | The contract tag where the row is narrow | whole on a line of its own under the kind (*mine*) | clamped, it read "CONTRAC..." with no number | - |

## Fix round 1 (T504, Dec 9): review T500's findings, each with its before and after

"Before" is the design as T500 reviewed it (a frozen copy in the scratchpad's `T500/frozen/`); "after" is the mockup, every
screen captured and measured again (the fit table above). Measured by `cap.py` with T504's probe `trunc2.js`, which lists each
drawn text that is cut and which of its characters are hidden.

| # | Finding | Before | After (capture; measurement) |
| --- | --- | --- | --- |
| 1 | Manifest rows cut the stop's figure | one line: mark, a 92 px kind column, the text with its figure at the end (`clamp1`), the contract tag; "Titanium 0 of 12...", "Hydrogen 0 of 1..." in every portrait frame, "Recycled Material..." with no figure in `h6_L-on_bar` | three columns: the mark, the words (`what`, and under it the kind and "· CONTRACT 2"), the figure (the built `.stop__scu`, "0/12 SCU"), which never shrinks; the tag goes whole under the kind where it does not fit (`h2_P-off_bar.png`, `h6_P-on_bar.png`, `h6_L-on_bar.png`: "1,024/2,816 SCU" whole); the probe finds no stop figure cut in any frame of any screen |
| 2 | "at least" cut in the caption | "STILL TO DELIVER · AT LEA..." in h2, h3-atleast, h8, all four portrait frames | "at least" on the figure's own line before the number ("at least 46 SCU", `h2_P-on_bar.png`); it wraps whole above the number where both do not fit ("at least" over "2,456 SCU", `h6_L-on_bar.png`; H8's "1,440"); the probe finds "at least" cut nowhere |
| 3 | H6 in L-on with the bar scrolled 38 px; the trade blocks stood in no H6 frame | `h6_L-on_bar`: view 38 px over, the card cut at the feed | the card's title gives way last on Cargo (level 1.9, D8): `h6_L-on_bar.png`, over 0, the objective, the stop under way and the toned grid line in sight; `h6-usual` (one haul in the Liberator, three cards and the trades) shows the trade blocks standing under the haul (`h6-usual_P-off.png`: one card of three and the three trade rows; `h6-usual_P-on.png`: two cards) |
| 4 | Q1 not drawn fairly | option A cut every figure in portrait; A's cost unsaid | every row draws what, the figure, the kind, the state and its contract (`h2_P-on.png`); each option's cost set out for the user, who chose A (Decisions) |
| 5 | P-off overflows | g4: "8 as logged" 10 px and "12:41 PM" 8 px past their columns; v1: "Sells Recycled Material Composite at 123,456 (Nov 26)" cut at the figure | the trades' columns in `em` of the row's size (`g4_P-off.png`, nothing past its box); "What terminals there buy and sell" lines wrap to two (`v1_P-off.png`: the line whole) |
| 6 | Bare portrait frames measured 52 px short | 1051, 965, 1531, 1445 | 1103, 1017, 1583, 1497, measured in `g1-bare` to `g4-bare`, `v3`, `v4` (cap.py pads nothing in the bare shell now); the counts did not change, since portrait already drew every row there |
| 7 | Invented data the models cannot send | H6: This stop 1,792 above Still to deliver 1,440; H8: `pickup` null, 30 contracts and no `no_stops` or `no_pickup` note; G3 not in margin order; G2's Titanium without `for_ship` | H6: "Contract 12 of 30", its stop under way the 2,816 row, at least 3,488 in all, at least 2,456 still to deliver, at least 2,056 more than the grid, notes "17 contracts have no stop in the log yet" and "27 contracts have no pickup in the log"; H8: 14 contracts, 16 stops over 8 places adding up to 1,440, "Pickup: ?", the `no_pickup` note; G3 by margin, the best first; G2's Titanium "est. +147,200 for 64 SCU"; H6's cards carry the Liberator's 400 SCU estimates. Each checked against CG1a's and CG1b's model shapes (the sums are in `build.py`'s comments) |
| 8 | Only T1 and T3 measured over Now | 2 screens | every T screen over Now (`t2-now` to `t7-now`, 10 screens), measured: 811 and 725 px high in landscape, 1006, 920, 1486 and 1400 in portrait; nothing over, the smallest text 18 px |
| 9 | Suggestions | H7: "STILL TO DELIV...", "DRAKE GOLE..."; Travel's "Prices there" | H7's two captions wrap whole (`h7_P-on_bar.png`); the caption reads "What terminals there buy and sell" |

**Truncation probe, every screen and frame (432).** No figure, date, "at least" or "?" is hidden anywhere. The hidden digits it finds are H6's 300-character objective (cut after four lines, TYPE.md's rule, 6 frames) and the goods table's scroller (rows past it are scrolled, 90 frames). Places and names clamp, as designed. `paint.js`: nothing painted past its box, no two texts overlap, the smallest text 18 px outside the controls block.


## Captures

52 screens, each in the four frames with and without the hand-pick bar: 416 files, all in the git-ignored mockup's
`captures/` (`<screen>_<frame>[_bar].png`), with the two options turned down and the side-by-side captures the user chose
from. Those filed here are named in the last column, 22 files. A seat screen is captured in the seat shell, a bare one
(`-bare`, `v3`, `v4`) in the bare shell. The `-now` screens, `p1` and `p1-leftout` are over Now (its landscape regions
27 px lower).

| Screen | What it shows | Filed here (`captures/`) |
| --- | --- | --- |
| `h1` | H1 one haul, usual lengths | `h1_P-on.png` |
| `h2` | H2 three contracts, the fullest usual (the stops by place) | `h2_P-on.png`, `h2_P-off.png`, `h2_L-on.png`, `h2_L-off.png` |
| `h3-before` | H3 more than the grid, before a delivery (toned) | `h3-before_P-on.png` |
| `h3-after` | H3 after the first haul's 24 SCU are delivered (plain) | - |
| `h3-atleast` | H3 at least 6 SCU more than the grid (toned) | - |
| `h4` | H4 a courier: both ends logged, no SCU | `h4_P-on.png` |
| `h5` | H5 a contract the tables do not know (brief null) | - |
| `h6` | H6 the fullest: the Liberator, a haul and three goods cards and trades at once | `h6_L-on_bar.png` |
| `h6-usual` | H6 at usual lengths: one haul in the Liberator, three goods cards and the trades standing under it | `h6-usual_P-off.png` |
| `h7` | H7 no stop logged at all | - |
| `h8` | H8 the odd rows: short, unsized, a place not named, a pickup with no item | `h8_P-on.png` |
| `g1` | G1 six goods picked, usual | `g1_P-on.png`, `g1_P-off.png`, `g1_L-on.png`, `g1_L-off.png` |
| `g2` | G2 the cards' edges | `g2_P-on.png` |
| `g3` | G3 at a terminal, nothing picked | `g3_P-on.png` |
| `g4` | G4 after a buy: the trade run | `g4_P-on.png` |
| `g1-bare` | G1 six goods picked, usual (bare) | - |
| `g2-bare` | G2 the cards' edges (bare) | - |
| `g3-bare` | G3 at a terminal, nothing picked (bare) | - |
| `g4-bare` | G4 after a buy: the trade run (bare) | - |
| `g2-noship` | G2 no ship known: no estimate on any card | - |
| `g4-nosum` | G4 the session's list was cut: rows, no sum | - |
| `g5-plan` | G5 the plan speaks: its trade line, and Show my picks | - |
| `g5-picks` | G5 after the switch: the cards, and Show the plan | - |
| `g6` | G6 nothing to show: today's view and the quiet way to the goods table | `g6_P-on.png` |
| `g6-noprice` | G6 no price table on the PC: cards without figures, no buy-here | - |
| `g7` | G7 the last session's open buy | - |
| `v1` | V1 Travel, no plan: the place's lines, your stops there, prices there | `v1_P-on.png` |
| `v2` | V2 Travel with a plan's arrival list and the two new groups | - |
| `v3` | V3 Selling at a terminal: your goods above what this terminal pays most for | `v3_P-on.png` |
| `v4` | V4 Selling with no place price, beside a plan's own sell list | - |
| `t1` | T1 the goods table as it opens | - |
| `t2` | T2 at a terminal, three ticked: the here columns | `t2_P-on.png` |
| `t3` | T3 six ticked and a seventh refused (scrolled to the refused row) | - |
| `t4` | T4 filters: Pyro, Sold here; a ticked row stays | - |
| `t5` | T5 rows' edges | - |
| `t6-loading` | T6 loading | - |
| `t6-build` | T6 the catalog could not be built | - |
| `t6-missing` | T6 an older service: no goods table | - |
| `t6-noprice` | T6 no price table: no rows, the line that says so | - |
| `t7` | T7 a pick the table no longer has | - |
| `t1-now` | T1 over Now | - |
| `t3-now` | T3 over Now | - |
| `t2-now` | T2 over Now | - |
| `t4-now` | T4 over Now | - |
| `t5-now` | T5 over Now | - |
| `t6-loading-now` | T6 LOADING over Now | - |
| `t6-build-now` | T6 BUILD over Now | - |
| `t6-missing-now` | T6 MISSING over Now | - |
| `t6-noprice-now` | T6 NOPRICE over Now | - |
| `t7-now` | T7 over Now | - |
| `p1` | P1 Picked with the GOODS group, the switch | `p1_P-on.png` |
| `p1-leftout` | P1 Picked: one picked good is not in the price table | - |
