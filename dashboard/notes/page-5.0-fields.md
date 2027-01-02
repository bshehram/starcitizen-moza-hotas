# 5.0's fields on the page

Moved word for word from this folder's old long notes file: lines 3080 to 3224, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: 5.0's fields on the page (plan T1009, stages B3 to B7, 2026-12-18) · 5.0's fields in the band · The band's DOORS and IFCS rows · Shops and services on the page · A planet's ground on the page · The names the star map shows (T1081) · The place chooser's second level (T1081) · Where a contract is taken · The status pages · The free space of the live views · Now's place and law (stage B7).

### 5.0's fields on the page (plan T1009, stages B3 to B7, 2026-12-18)

Drawn while the model has the keys (stage BM: `STATE.md`); with no stream, a stream that says none of them, and in a replay every
part below is the page of before, held by an `OwnIsTodays` class in each stage's tests (named for the reader of ours that gave none).
The views' side has run over the real capture of Dec 19 (T1044, T1048); nothing here has been seen on the side monitor **[verify]**.
The server numbers of the stats panel are in "The stats panel".

- **Travel's quantum part** (plan T1009 stage B3, 2026-12-18; DECISIONS VW-65): with the model's `qt` (STATE.md, "`travel`")
  the "Heading to" frame gains the drive's line (`qtLine`: `QT` and the state's word, in the accent while `busy`)
  and, in the clock's place, the drive's figures (`qtColumn`): two segmented meters whenever the model gives `spool` and `calibration`, the time left
  and the distance while traveling. The drive spools and calibrates in the game's IDLE and COOLDOWN, in NAV; its ALIGNING is the 0 to 1.6 s between the key and
  the jump with both at 100 % [seen, the capture of Dec 19, T1044], so `views._qt` gives the two by their ratios, and the jump starting keeps the clock (T1048, DECISIONS VW-68). The stream's name for the target leads the log's; with no target in the log it stands alone. Stale: the frame's parts at .45 and "No new
  readings" at its foot (`qtStaleKey`, `.dest > .stale-key`). With no `qt`, or null, the frame is as before (`test_page_qt.OwnIsTodays`, its markup's
  hashes pinned from the page before the stage). Built and tested on invented models; the model's side run over the real 5.0 capture of Dec 19 (T1048); not yet seen on the side monitor.
- `tests/test_page_qt.py` (23 tests, one service, one browser, about 60 s): `B3_CAPTURES` names a folder for its captures, `B3_MEASURED` a file for the figures.

**5.0's fields in the band** (plan T1009 stage B4, Dec 18; design T1012 D2, option A; keys: `STATE.md`, "5.0's fields in the
band"). Drawn only while the block has their keys, so without them the band is today's, node for node
(`test_page_band_fields.OwnIsTodays`, pinned on 12d4c6c). `fightCell` makes, once, the cell right after MODE (SHLD over HULL:
key, 96 px meter, percent) and the cell Decoy and Noise share (`rd--cm`); `fightDraw` puts both in and takes them out again;
`facesMark` draws the faces' mark (`.qd`, four bars, two with `qd--two`) and the weakest face stands beside it as text;
`bandLaw` and `bandCs` the LAW row under Speed (the armistice lamp, the CrimeStat with the triangle or the octagon), there only
while one is lit; `bandSpool` the master part of MODE's word in amber with the triangle while `mode.spooling`, with the title
"Spooling into ...". A text not sent is a dimmed `?` (the hull then has no meter); no shields message is no SHLD row. Tones are
the payload's: the page compares no number. The shields' 0 % is red only with their power on and outside NAV (`views._fight`, T1048, DECISIONS VW-68). Lines: 2 at 1080 and 1 at 1920, but `busy` 3 / 2 and, at 1920, the two law marks
together 2 (counted without the FFB row but in `busy`; with it drawn, every count is the same but the spooling STEALTH/TURRET state at
1920, 2, and four faces with VTOL's row at 1920, 2: measured Dec 18). With a faces' mark the line is 61 px, not 48. `test_page_static` holds that no style rule but
`.rd__row`'s names that class and that `.rd--mode` has the one grid rule, so this block's selectors name neither. Tests:
`test_page_band_fields.py` (27, about 75 s; `B4_CAPTURES` naming a folder writes the captures and `measured.jsonl`).

**The band's DOORS and IFCS rows** (plan T1049 stage EP2, Dec 19; DECISIONS VW-69; keys: `STATE.md`, "5.0's fields in
the band", `doors` and `ifcs`). Two states the rig has no light for, each a second row in a cell that exists: DOORS under
Lights' word (`bandDoors`: `OPEN`, and until Dec 19 `UNLOCKED` (TM-32), amber with the triangle at `warn`, `?` dimmed with a null text, no row while
`doors` is null), IFCS under Pwr's lamps (`bandIfcs`: the list's first two entries as lamps, lit, unlit, or the label with `?`
and no square, `.lamp--q`; never a tone; no row with none). The page is built for one lamp and for two; how many come is the
service's (`views.IFCS_BAND`, G-SAFE and LIMIT since T1083). `makeBand` makes both rows once, and each goes into its cell with the first
block that has its key, null or not, then is only shown, hidden and worded again: a block without the keys leaves the band node
for node what it was (`test_page_band_fields.OwnIsTodays`). Stale, the rows' parts are dimmed by a rule of their own, since a
`rd__row` has no box. Lines, with one lamp or two: as before (2 at 1080, 1 at 1920, `law` 2 / 2, `busy` 3 / 2), but at 1920 the
row costs a second line on a four-face ship with `UNLOCKED` (plain or amber) or an amber `OPEN`, and with an amber `UNLOCKED`
beside the VTOL and FFB rows (1,880.4 px of the line's 1,880). Stale with an amber `UNLOCKED` at 1920, 9 px are left, so the key
"No new readings" has no room: the shade alone says it there. Not seen on the side monitor. Tests: `test_page_band_rows.py`
(26, about 2 min; `EP2_CAPTURES` naming a folder writes the captures and `measured.jsonl`).

- **The contract the game tracks** (plan T1009 stage B5, design T1012 D3, 2026-12-18; 5.0's path only). `tracked`
  (`STATE.md`, "`now`") is drawn by `trackedCard(x, log, live)` in `web/app.js`, above `contractCard`: on Now in the
  place of the log's compact card (the block `con`, its data `{tracked, contract}`, `data-cut` 3), on Combat (in a ship
  and on foot) and Cargo as a block of its own right after the head (`trackedBlock`, key `tracked`, `TRACKED_CUT` 1.8, under every
  other level of the two views, so the last to go), the view's own card unchanged under it. The pay (`trackedPay`, which
  `contractCard` calls too) and the `also` line are Now's alone, the pay only with `same`. The giver, title and objective
  are the game's own texts: `t()` and `lead()` only. `?` with `wait`; "No giver", "No objective shown in the game";
  "Time is up" with `out`; at .45 with "No new readings" when `stale`. "New" stands beside an objective for `CON_NEW_MS`
  (15 s, counted on the page's one-second tick) when the revision and the objective both differ from the ones drawn
  last (`trackedNew`, one memory for the page, so it outlives a change of view); `wait` and nothing tracked forget it.
  Missing or null: the three views are the page before the stage. While it is drawn, Now's "No plan loaded" block is
  not (as with a contract of the log's). Tests: `tests/test_page_tracked.py`; `B5_CAPTURES` names a folder for captures.

**Shops and services on the page** (T1079, Dec 19).
- *Now:* at any place with services or shops `site` (T1075's block) carries Services, Beds, Trade, then its shops, a row a deck (Levski) or one row "Shops" (no source gives the decks elsewhere). A bed is "your wake-up point" only where a note of `shops.json` says so [game], else "wake-up point: ?". "Loads a stored ship by itself" the same way: only the four places of Nyx with a note [ref UEX]. "Shops here" in its head opens the Shops table at that place. It is the first of the view's own to give way (`SITE_LATE`): its shop rows all at once (19.9), then the block (19.8), before the hands block, Here and Picked, so the view keeps what it had; only the free blocks (Vitals, Surroundings) go before it. On foot all of it stands in the user's frame (portrait, no terminal). A planet's town (T1075) keeps 5.9.
- *Travel:* "On arrival" ends with the destination's services on one line (`shops.arrival_line`); Nyx I keeps T1075's line.
- *The Shops table* (`app.js`, "the shops table (T1079)"; layer kind `shops`, state `sh`): opened by the desk panel's "Shops table" (after Goods) or by "Shops here". Two lists, Things and Shops, one search box, each list's count in its switch; a system and "At <place>" narrow both, and a thing's price is then the cheapest inside them. A shop opens its goods (price here, the cheapest elsewhere, how many sell it); a thing opens its sellers, the user's place first. 120 rows at most, then "+N more". It picks nothing and sends nothing. Every price has its report's day; "before 5.0" comes from `shops.PATCH`.
- **After a patch that changes shops or prices: set `PATCH` in `scdash/shops.py`** to the new version and its first day on LIVE.
- *The loading fee, est.* (`tools/sctrade/fees.py`): 150 and a figure a box [game]; that they add up is inferred, and the one trade it could be held against does not fit (Dec 17, on 4.10: 2,595 taken at the buy where it gives 1,855, and no fee seen at the sale [seen]; the module's docstring), so the page says "rough est." (T1084). Hold it against the first auto-loaded trade on 5.0. `routes` prints it as a column of its own and gives `loading_fee` per leg and row; the desk's rows and the pinned run say "loading fee, rough est. 3,020, both ends" (with "CargoDeck took off N" beside it on CargoDeck's rows); the trade view's fee line starts with `MG_FEE_OWN`. Never inside a net or a margin.
- Tests: `test_shops.py` (the models), `test_page_shops.py` (the page, an invented catalog), `tools/test_trade_fees.py`.

**A planet's ground on the page** (T1075, Dec 19). Nothing of it is sent, or drawn, away from such a planet: the keys `ground`, `site` and `go` are absent there (`views._with`), so the other models and `views_baseline.json` did not move.
- *Mining:* `groundBlock` (`.grnd`), unframed, right under the head: "Ground within 15 km of Rocky Hold", then each ground with its share and its ores, the picked ones with the readings list's diamond. A soil and the rock under it are two layers of the same land, so one town's shares may add up to 200 %. It costs no block and no line in any frame (`spare()`, T1139): fit() fits the rest first and draws the strip last, with the padding's 8 px and, where the controls are shown, their type steps (PG-14); where that is not enough it is not drawn. `test_page_surface.py` checks it with the invented price table and with none, since the cards' SELL line decides the room (until Dec 24 the test read this PC's own `prices.json`: it passed in a worktree and failed in the main tree). `ores_line` ends with "each rock stands alone, half the usual number" when every reading is of one rock at a ground spot (the rocks of Nyx I's own classes carry half the signature, within 1 % [game]). `.ore__tier` wraps to two lines inside its card: until T1075 a long one ran past the card, the view counted as too full and every block but the first card was given up.
- *Now:* `_where_on_ground`: the stream stops at "Nyx I" [seen], so there the log's town leads ("Rocky Hold", "Eastern Expanse, Nyx I"), with the stream's law; any other place the stream names stands. `siteBlock` (`.now__site`): the town's people, weapons, pads and freight elevators, and "No ship services on the surface: refuel and claim at Levski" (`GROUND_SERVICES`, hand-kept per planet [game: T1068 read every site's tiles]). The log does not say which site of a town the user is at, so the lines are the town's. "Hostile" is the records' default reaction of a group's guards, not seen in play, and the line says so. It gives way at 5.9.
- *Travel:* toward the planet, "On arrival" says which towns are good for all the picked ores (`bestspots.ground_towns`: the town whose scarcest of their grounds is largest first), then each ground's region and towns, then the services line. With no destination, in the planet's system (Levski), the same lines stand under "Where your picks stand" (`go`).
- *The place chooser* lists ore spots, not places: none of the 742 names reaches it. A group of twelve spots or more may break between columns (`.pgroup:has(> .spot:nth-of-type(12))`), else Nyx's list (1 and 12) scrolled in portrait with the terminal on.
- Tests: `test_surface.py` (the models), `test_page_surface.py` (the page). `test_page_hands.py` and `test_page_keys.py` leave the free blocks of stage EP3 out: they are `test_page_free.py`'s.

**The names the star map shows (T1081).** The star map shows the sites of Nyx I and not its towns [told, Dec 19, 2026], so whatever sends the user to a town says its main site's name first and the town after it: "Burchard's Main Site (Liar's Ford)" (`names.town_text`; a guess has a "?", a town with no named site says "no name on the map"). `LocationNames.town(code)`, `towns(body)`, `town_code(key, body)`. `bestspots.ground_text` and `ground_towns` name the towns a user can find first: a hall's site, a guess, then none; `GOOD_GROUND` (a third of the land near the town) is what makes a town worth the trip, there and in the chooser. Near a town the words have no "?" (`views._near_town`, `_ore_ground`): the site stands there whether the map shows it or not. Now: "At <site>" only where the log has the site they jumped to (`surface.at`), else "Near <the town's main site>" (`_ground_names`); the block's `town` is drawn small (`.site__town`). The cards and the lines near a town name the map's name alone ("arid ground, 87% near Baltz's Main Site"): the view's head has the town's own after it. Mining's strip reads "Ground near Baltz's Main Site" with "Rocky Hold" small (its land is that within 15 km of the town); with two picks in portrait it is not drawn: 88 px needed, 56 left with prices (their best spots go too), 16 without. Now's caption is "You are" before a name that starts with "Near" (`youAre`), else "You are at". A board's hall: "a guild hall on Nyx I (25 on the map, such as Rayari Embleton Hub)" (`taken.hall_text`).

**The place chooser's second level (T1081).** A spot of the catalog listed by its ground has `ground` {"regions": [{"name", "towns": [{"town", "name", "map", "guess", "hall", "ores"}]}], "sites": [[site, town key]]}. Its button opens that level (`groundDraw`, `pk.gspot`, `pk.greg`, `pk.gq`) instead of picking: the regions as a segment, the region's towns by map name, "All of Nyx I", and one search field over the towns (both names) and the 634 sites in them, 24 results drawn; a site picks its town. The regions wrap on a line of their own (`.seg--wrap`, `flex: 1 1 100%`: the segment's own `flex: none` ran them past the page's edge), a search's "+45 more" stands above its results, and a town's ores are four names and a count (`catalog.TOWN_ORES`), what its button holds in one line; `test_nyx_i_s_towns_stand_whole_in_every_frame` holds all eight regions to it in the four frames. Back goes up one level. The pick is the place pick with `town` (a place key): POST /api/picks/place {"spot", "town"}; it wins over the log's town while it stands and goes by the place pick's own rules.

`.bsl__grade`: a spot's own range wraps inside the card (it ran past the edge in landscape).

**Where a contract is taken** (T1076, Dec 19; DECISIONS PG-37). Table: a flag line under line 1 (text, job, where), second-line fields GUILD RANK and GUILD REP, the filter "Taken at" beside the others (reset at each opening, kept over messages, a ticked row never hidden). Combat's card: the flag line first (gives way last of the lines, 5.2), GUILD beside NEEDS, the guild's rep in REP. "Picked": `taken` under the family's name. Tracker's card: "Taken at". Now, Mission, Cargo: the site's word after the shape on the contract's brief line (for any on-foot contract with a known site, not only a board's); not on Combat, whose band says it.
No board contract has been accepted in a log we have [seen, Dec 19]; the held-contract tests use an invented log.

**The status pages** (plan T1049 stage EP1, Dec 19; DECISIONS PG-34). `vShip`, `vMe`, `vGame` in `web/app.js` ("the status
pages", prefix `sx`; CSS: the last block of `style.css`) draw `board.model.status` (`STATE.md`, "The status pages"): the head
(title, sub, "No new readings"), a note, and one block of sections. Picked by hand only: no rule chooses one.

- **Nodes once, values live:** the block's data is `sxShape` (keys, titles, tiers, the cells' `k`, kind and label), so a message
  that changes values writes texts (each through its one text node), classes and a meter's fill. No value moves a height: a
  figure's line keeps its step's height (`--sx-f`) when `sxFigures()` steps its type down, a meter with nothing to show keeps
  its place, Events keeps two lines. So the fit, which runs at every message, lands on the same step and cuts.
- **The fit:** `data-shrink` (the controls' level) with the steps `m s` under the block's own size (l); then the sections by
  tier, the last of the page first: `data-cut` is the tier plus the place in the page as its fraction (2.06 = Weapons), since in
  landscape the two columns part the page's order in the document. Settings (tier 3) is `fresh()`: it does not come back while
  a tier 2 section stays dropped. `sxFoot()` (from `writeMore()`) says "+26 more: Assists, Settings". `sxFigures()` runs at the
  **end** of `fit()`, not in its head: the step is chosen by the pass.
- Landscape with the terminal off (the view 1500 px or wider): two columns (each renderer names its right column's keys). A
  short region (three alerts in landscape): Doors and Ship share a line, and Me's four vitals stand on one.
- Tests: `tests/test_page_status.py` (21, about 2 minutes, Edge). `EP1_CAPTURES=<folder>` writes the captures and
  `measured.jsonl`, `EP1_ONLY="ship P-off"` picks some (a start or an end of the name). Built and tested in headless Edge: not
  yet seen on the side monitor, and the light look was neither designed nor captured.

**The free space of the live views** (plan T1049 stage EP3, Dec 19; DECISIONS PG-35). A view model's `free` (`views._free`; `now`,
`travel`, `combat`, `mining`, `salvage`, `cargo`, `mission`) is drawn by `freeBlocks()` in `web/app.js`: one block a section
(`free-<key>`, class `blk--free`), after everything of the view's own, by the status pages' `sxPage` at step m. The block's data is
the shape, its values are written live.

- `freeFit()` runs in `fit()` before the general pass, which never sees these blocks (no `data-cut`). It shows them one at a time in
  their order and stops at the first that does not fit whole: the last goes first. **After it, either no free block is drawn or the
  view does not overflow, and no block of the view's own has moved or changed its height.** The overflow test alone is not enough: a
  pane that grows (`.act__main`, `.travel__body`), Now's timers and the controls at the foot would give way without overflowing, so the
  step also compares every own block's top and height, and the host's height (`overflows()` lets 1 px pass).
- **One exception (the lead's ruling, Dec 19):** `.empty`, the words that say there is nothing to show, gives up the height it
  stretches to in the user's frame; its words stay whole, at their size, in the middle of the room left, and go back to the pixel
  without `free`. The user chose the picture that shows these blocks between jobs. Now's other timers and notes keep the foot: the
  free blocks stand above them (one `:has` rule in `style.css`).
- No flicker: the decision is kept while the view's name, its region's size, its own blocks' data and the free nodes are the same (a
  live text that makes the view overflow decides it again); a block not drawn at the last decision must fit with 48 px to spare
  (`.is-back`, a class there for the measure only). Another view, or seat to foot, starts from none drawn. `handsSig()` leaves the free
  blocks out, so the controls block's held height does not depend on them.
- What draws nothing in the user's frame: a view its own blocks fill (Combat with a contract, Cargo with a haul, Mining at a place).
- Tests: `tests/test_page_free.py` (18, about 100 s, Edge). `EP3_CAPTURES=<an existing folder>` writes every state in the four frames, with
  and without `free`. `AsBefore` pins the markup of seven views on a payload without `free`: a stage that changes how one of those views
  is drawn makes them again (`EP3_PINS=<file>`). Built and tested in headless Edge: not yet seen on the side monitor.

**Now's place and law (stage B7).** Since stage B7 of plan T1009 (Dec 18; design T1012 D5) Now's place cell draws the game's own place while the model has
the key `where` (the SDK path, a fresh stream that names a place): "You are at", the name (a lead of two lines, as the
log's: 48 characters step down to 72 px in portrait, 60 px elsewhere, 44 px beside a countdown, and are never cut), the
system, and the law line (`.place__law`): the key "Law" and the jurisdiction on one line (neither without a name), the
armistice lamp (the band's `.lamp`, only when lit), and the CrimeStat with its icon and tone (`placeCs`: amber and the triangle
for "warn", red and the octagon for "bad"); nothing to say is no line. The functions are `whereBlock`, `lawLine` and
`placeCs`, above `vNow`; the block's data holds `where` as `game`, so a change redraws it. Who wins: a plan's next step (no
place cell), then the place of the `picks` block while the log names none (picked by hand, or the plan's), then the
stream's, then the log's, then "Place not known" with "Pick a place" (`else if (!d.loc && d.picks && !d.game)`: with no
place from the log and none picked, the stream's place stands there; the lead's ruling of Dec 18). On foot the law line is
the only place the two marks are drawn. The three texts the game sent are text nodes (`h`, `t`, `lead`), whole in their
titles. With no `where`, or a null one (no stream, a replay, a stale stream), the cell is
the page's of before, byte for byte.

The law line makes the top row 39 px taller (43 px in portrait with the terminal off); beside a countdown it adds nothing
but in that frame, and under 5 px with the longest texts in the narrow columns.

Tests: `tests/test_page_where.py` (19 tests, about 3.5 min, Edge; `B7_CAPTURES` and `B7_MEASURED`): `OwnIsTodays`
(SHA-256 of `.now__place` and `.now__top` and the row's box, taken on the page of `12d4c6c`, never changed), `States`,
`NoPlaceFromTheLog`, `PickKeepsItsBlock`, `TextIsPlainText`, `Frames` (the four frames at the design's regions, on foot and
seated, beside a countdown, and with the fullest Now).
