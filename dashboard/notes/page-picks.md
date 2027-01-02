# The page: the dashboard without a game plan, the switcher and the desk panel

Moved word for word from this folder's old long notes file: lines 2413 to 2615, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: The dashboard without a game plan on the page · The switcher and the desk panel · Choices kept as constants at the top of `app.js`.

Part of "The page (stage 3, 2026-11-28)", which starts in `page-drawing.md`.

**The dashboard without a game plan on the page** (plan T277 stages P4a, P4b and P5, 2026-12-06 to
12-07; the service's side is "The dashboard without a game plan" above). Built from
the chosen design and nothing beside it: its classes and markup, its
`picks.css` taken into `style.css`, no new color, type size or line width. The mockup's `fit.js` is not
the page's code: the page's `fit()` keeps its own second pass. A message with no `picks` block (an
older service) draws every view as before ("No plan loaded" on Now).

- **The picked-ore cards on Mining** (stage P4a; DECISIONS PG-10, PG-12 to PG-14,
  PG-16, PG-17; `oreCard(o, half)`, `oreFacts`). One to three picks are full cards; four to six are
  half cards, and only picks are ever half cards. A full card's new lines are kinds: SELL and FOUND in
  its first column, CRAFTS, QUALITY and MOST in its second; a half card carries SELL, FOUND and CRAFTS
  in one column. A line whose key is null is not drawn. Full cards stand two to a row where the view
  region is 1,500 px wide or more (`.ores--grid`, a container query, never the window's width); in
  portrait always one to a row. The line over the cards holds the switch (the plan's targets or my
  picks, `POST /api/picks/show`) when a plan run gives targets, and its short form when not; the head's
  "Ores" button opens the ore table. With no place known the readings list and the line over the cards
  say so (`noPlaceBlock`), with a "Pick a place" button.
- **The fit's rule for a kind of line** (stage P4a; PG-16). Each kind is a unit (`data-group`) that
  `fit()` drops from every card at once and puts back on every card at once, at its level
  (`FACT_CUT`: MOST 2.9, QUALITY 2.8, FOUND 2.7, CRAFTS 2.6, SELL 2.5), and the kinds are one run, so
  whatever stays is a leading part of SELL, CRAFTS, FOUND, QUALITY, MOST (NP-R46). Mining's controls
  block outlasts the kinds and gives way at 2.15 (PG-13); before it gives way it takes its type steps
  (PG-14: `data-shrink`, `CTL_STEPS` "18 16 14 12", each a unit at `CTL_SHRINK` (8), above every
  `data-cut`; taken largest first, given back last in the second pass, smallest first, the stylesheet
  re-scoping the block's type tokens by `data-step`).
- **The ore table** (stage P4b; PG-11). One component, the `otab*` functions, fed by a
  column list (`ORE_TABLE`, `ORE_COLUMNS`): its builders name no column, and each column carries its
  head, its sort, the region width from which it stands on the first line and its cell (the comment
  `<otab>` in `app.js` has the whole spec). Two homes: in Mining's place while Mining has nothing to draw
  cards from (`picks.showing` null), and a layer over the view region (`#layer`) opened from Mining's "Ores" or the desk
  panel's Picked part, with Back; one table on screen at a time. A click on a column head sorts by it
  (rows with no value after the rest, ties by name); the filters are "here" and the mode. The **draft**
  (`pk`: ticks and lowest qualities) is page state: it survives messages, a view changing under the
  layer and the table being left and opened again; a draft the user has not touched follows the
  message's picks; one request sends it; Back drops it, keeping the filters and the sort. A seventh tick
  is refused in place, the draft keeping its six: the count reads "6 of 6 picked" in its full color and
  the row says "Six at most: untick one to pick <ore>."; a ticked row is never hidden by a filter. The catalog is
  fetched the first time a home is on screen, with a loading state and, after a failure, "Try again"
  (NP-R48), and again once per revision a message names (`catEnsure`, `pk.asked`; T533). A send refused
  or unanswered sets the send button's words back ("Show N ores"; T533, as the contract table's). Only the rows scroll.
- **Mining's picked cards, the rules the code holds** (stages P4a to P5; PG-10, PG-12 to PG-14, PG-16).
  Mining's whole order of giving way, the highest first (`vMining`, `FACT_CUT`, `controlsBlock(m.controls,
  2.15, 2.45)`): Nyx I's ground strip (`spare()`, `SPARE_AT` 20: it comes back last, in the room the rest leaves, and only
  the controls' type steps make more), the controls' type steps (8), the head's chip (6), the readings list's foot (5), the
  refine pane (4), the card kinds MOST 2.9, QUALITY 2.8, MODULES 2.75, the spot list or FOUND 2.7, CRAFTS
  2.6, SELL 2.5, a control past the sixth (2.45), the compact contract (2.4), the goal pane (2.3), the row
  that holds them (2.2), the controls block (2.15), the readings list (2), the cards after the first, the
  last first, named on "Also:" (1). Never dropped: the head with "Ores" and the switch, the line over the
  cards, and the first card's name, tier line, Take / Skip and readings. Half cards (four to six picks)
  stand two to a row, and three to a row where the view region is 1,500 px or wider (`.ores--half` in
  `@container view (min-width: 1500px)`; the Designer's choice, open to change). The cards of one row line
  up: full cards two to a row and half cards each span three rows of the cards' grid as a `subgrid`, so
  heads, readings and lines start at one height across a row. A card's label column is
  `minmax(calc(4.5 * var(--t-cap)), max-content)` (`.ofact`): a floor of four and a half label sizes that
  grows with a longer label, so no label paints past its box. Every crowd figure (a price, a refinery
  bonus, a "here" figure) keeps its date beside it (`.fdate`, `nowrap`), and the place after it is what a
  clamp cuts, with the whole value in `title`. The ore table opens (`oreOpen`) with a place's ores first
  (its ship ores, then its ROC and hand ores, each by share, the largest first), then every other ore, the
  rarest tier first, an ore with no tier after those with one, the rows that cannot be picked last, ties
  by name; without a place the same without the first run. With no place the "Here" filter is drawn and
  cannot be chosen, and the Here column's head cannot be chosen either (`can: (ctx) => !!ctx.spot`).
- **Each ore's best spots** (T536, the page's part of T525; design option B;
  DECISIONS PG-21; the shapes in STATE.md, "Best spots"). One element, the spot list `.bsl` (`spotList`): a
  head (BEST SPOTS, the model's `count`, GRADE with its range, and a spot's own range beside it where a
  location changes it), "Not in <system>: the best spots elsewhere" when `in_system` is false, then one row
  per spot on seven subgrid columns: the spot and its body (two lines at most, never cut by width, whole in
  its title), the system, the share, the floor and the odds, the nearest refinery (the one cell that
  truncates, whole in its title), its distance, its bonus with its date (`.pos` / `.neg` by `bonus_value`).
  A null refinery is "?" (its title says why) with the distance and the bonus empty, a null bonus "no
  report", a null odds an empty cell, fewer spots fewer rows: never another figure in their place. The page
  ranks and words nothing but its labels. The list is a `div` holding a `dt` and a `dd`, so it stands in a
  card's `dl`. On Mining's full cards it takes FOUND's place under the two columns, a kind
  (`data-group="spots"`) at FOUND's level, 2.7 (`FACT_CUT`); a half card has the design's compact BEST line
  there instead (`bestLine`, kind `best`, 2.7, two lines, whole in its title). `bsOf` judges the block: a
  null, a missing key or no spot leaves the card as it was (FOUND), so a payload from before T534 draws as
  before. In the ore table a chevron (`.ochev`) after an ore's name marks a row with a list; a click on the
  name (`oreToggle`) opens it under the row's second line and above LOWEST (the component's `under` hook),
  one row at a time (`pk.open`, page state like the draft), and a second click closes it; the open row is
  `.orow--open`. The list a row opens is a stored pick's own (`picks.ores[i].best_spots`, at its lowest
  quality), else the row's `best_spots` for the place's system, else its `""` entry (`oreSpots`); a new place
  with a list open draws the rows afresh. Tests: `tests/test_page_bestspots.py` (skips without Edge): the
  lists against their models on one and three cards, each unknown, a null list and an older payload, the
  half cards' BEST line, the order of giving way in the four frames with one to four picks (no text under 18
  px, nothing cut or scrolling), and the table's one open row; `T536_CAPTURES=<folder>` saves the frames.
- **Each ore's mining modules, the MODULES line** (T552, Dec 9; design option B "ladder" since T559, the user's
  choice of Dec 9 over A "across"; DECISIONS PG-22; the block in STATE.md, "Mining
  modules"). The model's `modules` carries no words: the page writes them (`modWords`, `modRungTitle`, `modPair`,
  `modValue`, before `oreFacts`). The value (`.omod__v`) has three forms (`modValue(w, form)`, the class
  `omod__v--<form>`), each first with the set (`setup`, the two names joined by " + ", never cut; "to 8,800 mass"
  after it, quiet, when `reach` is a number). Each rung of `harder` (two at most) is a box of its own
  (`.omod__rung`): the pair, every name a box of its own, with a FIRED tag (`.omod__fire`) after each fired name
  (one after a twin pair both fired; an always-on module carries none), and the ratio rounded to one decimal as
  "×1.4". **The ladder** (`ladder`, a full card): the set on its line, then each rung on a line of its own, "if
  impossible" before the first and "then" before the second; a rung too long for the column wraps between words,
  never inside a name, a tag or a figure, and every line stays in sight. **The line** (`line`, the ore table's
  open row): one line high (`overflow: hidden`), "if impossible:" inside the first rung and "·" before the
  second; a rung the width cannot hold wraps out of sight, the last first. **The set** (`set`, a half card): the
  set alone, the rungs in the title. The title holds the whole line in words, the rungs as "breaks a rock 1.3
  times as heavy, against Rieger-C3" (a default of two of one name reads "against two Rieger-C3"), and the gadget (the Sabir) only there: "Last resort: a Sabir on the rock, with Surge + Surge fired, breaks a rock 2.9 times as heavy." from the block's `with` (DECISIONS PG-28), "A Sabir on the rock: N times." for an older block with none. A hand ore draws "None mined by
  hand" (title "Mined by hand (the Multi-Tool with the OreBit), or with the ATLS GEO at reduced power: no module
  applies", the second half only when the block has a `tool`), a vehicle ore "None mined with the ATLS GEO" (the
  block's `tool`, never a name in the page; an older block with no `tool` keeps "None mined with a ROC"; T657 plan
  5.5, stage W, T668), and a null block or one of another shape "?" with the reason in
  the title, never the default pair in its place. On every card the line is an `.ofact` (kind
  `data-group="modules"`, 2.75 in `FACT_CUT`: after QUALITY, before the spot list) and the first column's last
  line: after SELL (and FOUND, on a card with no spots) on a full card, after BEST (or FOUND) on a half card. With
  no SELL the first column holds MODULES alone; given way, such a card keeps the one-column grid it has without
  the key (a rule in `style.css`). In the ore table the open row draws the line under its spot list and above
  LOWEST (`oreMods`, `oreUnder` through the component's `under` hook): the label in the list head's type
  (`.cap`), the line with its rungs, a picked ore's own block (`picks.ores[i].modules`, `orePickedMods`) else
  the row's. A model without the key (from before T544) draws no line anywhere, the card and the row as before.
  Measured in the four frames (`tests/test_page_modules.py`, Dec 9, run_a at ARC-L4, the model's own blocks and
  the design's two-rung ones): with one pick and with two, the controls' type and every other card line are what
  they are without the key (test_11); the ladder shows with one pick in portrait with the terminal on, both rungs,
  and the set on half cards with four picks in portrait with the terminal off; in the other one- and two-pick
  frames it gives way, with two picks in portrait with the terminal off while the spot list stays. Option A, as
  T552 built it, cost the controls' type in the two frames with the terminal on (18 to 12 px in portrait, 16 to
  12 in landscape).
- **The contract table** (stage CB2 part B1; U93, U95). The ore
  table's component over a second spec (`CONTRACT_TABLE`, `CONTRACT_COLUMNS`), with the contract catalog's own state
  `ct` beside the ores' `pk`: the catalog held, its fetch, the draft, the sort, the filters and the send are per catalog,
  and the ores behave as before. Both catalogs are fetched through `catFetch` and show their loading and failed states
  through `otabState`. The catalog comes from `GET /api/catalog/contracts` when `picks.catalog_revs.contracts` is new
  (fetched only while the table is open), once per revision the message names (`ctEnsure`, `ct.asked`; T533). A layer only (`#layer`, kind "contracts"), with Back, opened by one function,
  `ctOpenTable(view)` (`window.scdash.openContracts` for the tests): from the desk panel's "Contract table" it starts on
  all views, as from the empty tracker's "What I'm after" (`a1-empty`), and from Combat's quiet "Contract table" in the head (stage CB2 part B2, `s4`; drawn with no contract and no card, only while `picks.catalog_revs.contracts` is not null: `s6`, the brief table missing, draws none) on "combat". Filters: the catalog's `filters` (view, setting, law,
  system) and "Solo", on when the table opens, which hides a row whose `group` is "all"; a ticked row is never hidden.
  A cell places the row's worded value and words nothing; the one tone is the group mark's, by the row's `group_tone`
  alone. A row's own lines under its first line (the site lines) come from the spec's `lines(row)`, and the tier choice
  ("Any" first, then the row's `tiers` with their counts) from `spec.choice`. A column with `head: null` has no head or
  cell on the first line, and `line2.field: false` gives it a head on line 2 only (Site). The draft is
  `[{id, q}]`; the send is one `POST /api/picks/group` with exactly `{"group": "contracts", "items": [...]}`, an item
  `{"key": k}` or `{"key": k, "up_to": tier}` (the tier's key). A tick past `picks.contracts.max` is refused in place,
  as the ore table refuses a seventh. Against a payload with no `contracts` group (an older service) the table is not
  drawn and no way in is (not the desk panel's, the tracker's or Combat's: `ctWay`, `ctCatalogNamed`). Picks the table no longer has are said under the bar by the fixed caption "Not in this build's table" with `left_out` as its figure, only above 0 (`ctLeftOut`, `.otab__left`; the brief's ruling over the mockup's sentence). Since stage AC3 part V a
  Crafting card's FROM row is a fourth door: `ctOpenTable(view, family)` with a family key sets `ct.lead`, which clears
  the sort, puts that family's row first (before the ticked rows) and keeps "Solo" from hiding it; Back clears it, so
  the other doors open the table in its own order. Since stage AC3 part T a spec may carry `most`, the refused row's
  word (the blueprint table's "Four"; a spec without it reads "Six"), and a cell whose class holds `clamp2` has its
  whole text in its title (only the blueprint table's Needs cell uses it).
- **The place chooser** (stage P4b; PG-18; `placesDraw`): a second layer, the places of a
  system grouped by planet with its moons, then belts and bases; a system with one group (Nyx) flows its places into the columns (T670); a click sends `POST /api/picks/place`,
  "Clear" sends null. While no place is known it offers the suggestion, "Last seen: <place>, <date>,
  <time>", with Use (`pkSuggest`).
- **The desk panel's "Picked"** (stage P4b; `renderPicked`): the picks as a list of groups
  (the ores with their lowest quality, the place with where it comes from: `PICK_SOURCE`, "picked by
  hand", "from the log", "nearby, from the log", "from the plan"), each with its way to the table and a
  "Clear", drawn to grow with stage FW1's pick groups. Since stage CB2 part B1 a CONTRACTS group stands after the place,
  before the pin, while the payload has a `picks.contracts` group (`contractsGroup`; stage CB2 part B2): one line per picked family, its `giver`, `shape` and `up_to_word` joined by " · " (a null part left out), the group's `text` and the left-out line in the muted `.ppick__when`, then "Contract table" and "Clear" (one `POST /api/picks/group` with `items: []`); empty, "Nothing picked" and "Contract table" alone, with Clear while `left_out` counts stored picks the table lacks.
- **The other views' new blocks** (stage P5; `fresh(node, n)`). Now: with a `picks` block
  and no place, "Place not known" and "Pick a place"; a place picked by hand and none from the log under
  "Place", its name, and "<system> · picked by hand"; Here (`here`, at most four lines, a line of
  `.pieces` when it holds several figures) and Picked side by side in `.now__duo`, stacked below 1,100
  px. Travel: "On arrival" (`arrive_from` "place", up to five lines). Refinery: `.prow` rows in place
  of "Refine here" (`refPickRow(x, place)`), "better:" or "best:" only on picked ores, never on the
  place's eight best bonuses; the first three rows always stand and every row after them is a counted
  row at level 6, the last first, under a "+N more" line, and a row goes whole. Selling: the What /
  Here / Best elsewhere table (`.sr__grid`, each row on its columns by `subgrid`) and `prices_note`; with
  a `picks` block, no plan loaded and nothing to list, "No sell list here" with only the price note
  under it (the user's words, 2026-12-07). Salvage: the sell lines block (`.hblk`). Cargo: up to three
  `trade.best` lines under the Bought line, taking no room when every line is cut. Idle: the Picked
  line, on two lines. Levels: Now's Here 6.5 and Picked 6; Travel's, Salvage's and Cargo's blocks 7.5;
  Idle's 5; all under `CTL_SHRINK` and above each view's highest older level. A block the tables gave a
  view is marked `fresh` (`data-fresh`): it goes first, and in the fit's second pass it is not put
  back once anything else stays dropped (found by P5's order test: Salvage's block came back while the
  controls stayed dropped).
- **Tests**: `test_page_browser.py`'s `PicksOnMiningInTheBrowser` (P4a), `PickerInTheBrowser` (P4b),
  `SmallBlocksInTheBrowser` and `SmallBlocksModelKeys` (P5; its captures only with `SCDASH_P5_SHOTS`
  set), each in the governing and the tightest region of the four frames ("The regions" under *Measured (the
  dashboard without a game plan on the page, ...)*); `test_page_static.py`'s checks of the table component and the controls' steps.

**The switcher and the desk panel.** "Live" (pressed while the rules choose), a menu button, "Rig
reference". The menu opens the desk panel: the twelve views to pick by hand (Contracts since
stage TR2; the one shown pressed, the rules' choice tagged "auto"), "Back to Live" when a view is
picked, the quick timers with a remove button each (the list scrolls past 280 px, so the add
buttons stay in sight), a name box and the 5 min to 2 h buttons. A view picked by hand puts a
quiet bar above the alerts with the way back. Every change goes through `change()` and
`request()` (the token header, `{status, answer}`), one at a time:

- The clicked button is marked busy, and nothing changes on the page until a message carries the
  change. A change that was taken keeps the controls busy until a message has been drawn, plus
  `MOVED_MS` (450 ms), `CHANGE_HOLD_MS` (2.5 s) at most, so a second click lands on what the user
  then sees.
- The second click of a double click is ignored, and `notTaken()` drops a pointer click at the
  place of the one before it within `MOVED_MS` of the list under it being redrawn (the timer
  list; the rig reference's rows, numbers and Actions list; the picks' ore table, its ticks and
  its sorting, and the place chooser; the tracker's Pin and Dismiss buttons). A click from the
  keyboard is always taken.
- A refusal (503: the service is reading the log; 403: the page is out of date; 400: the
  service's reason) or no answer within `REQUEST_SECONDS` (8 s) is said in a toast at the bottom
  right for `TOAST_SECONDS` (7 s), and the controls are free again.

`window.scdash.post()` is kept for later stages ([`STATE.md`](../STATE.md), "From the page");
`window.scdash.views` lists the renderers and `window.scdash.rig()` returns a copy of the rig
section's counts and state, both for the tests and changing nothing.

**Choices kept as constants at the top of `app.js`:** `FULL_ALERTS`, `ALERTS_SHOWN`,
`TOAST_SECONDS`, `QUICK_MINUTES`, `QUICK_LABEL`, `MAX_OTHER_TIMERS`, `MAX_ORES`, `CTL_KEEP` (6),
`HIDE_ALERT_THE_VIEW_SHOWS`, `REQUEST_SECONDS`, `CHANGE_HOLD_MS`, `MOVED_MS`, `SHORT_FEED`,
`QUIET_INTERVALS` (2) and `QUIET_EXTRA_MS` (3000: the stream counts as gone after two keepalive
intervals and this, 33 s at the default; the interval is read from each keepalive's data), and
`FAR_TIMER_HOURS` (3).
