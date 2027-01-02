# The page: Contracts, Combat, Cargo, the idle view's "Last known", the strip's aUEC cell

Moved word for word from this folder's old long notes file: lines 2346 to 2412, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: The Contracts view, the contract tracker · Combat's records (stage CB2 part A, Dec 8 and 9; DECISIONS VW-36 and VW-40, rulings U85... · Cargo with contracts (stage CG2 part A1, Dec 9; DECISIONS VW-41, PG-19, rulings U98 to... · Cargo with trade (stage CG2 part A2, Dec 9; DECISIONS VW-41, PG-17 as widened, rulings... · The idle view's "Last known" block · The strip's aUEC cell while the game starts.

Part of "The page (stage 3, 2026-11-28)", which starts in `page-drawing.md`.

**The Contracts view, the contract tracker** (stage TR2; DECISIONS VW-19, VW-20; the model is STATE.md,
"`contracts`"). The section "the contract tracker (stage TR2)" of `app.js` draws the model and words
nothing but the fixed captions. The leading contract (`held[0]`) is one full card, whose objective is the
view's main words (PG-15: it steps down the type scale, then takes a line, then is cut); every other held
contract is a row of one pane with its number, title and objective line, drawn whole or not at all. The
title is never a lead (clamped to two lines on the card, one on a row). Strong words come from keys,
never from words: `brief.law` while `brief.unlawful` is true, `brief.group` whenever set, an ended row's
end word colored by its `tone`. What gives way, highest first: the history 9; ended rows 8.5, then the
ended group 8; carried rows 7.6, then the carried group 7.5 (never while one of its rows is pinned); the
rows' short brief 7 and meta line 6 (each one kind of line); the card's payout parts 5, site 4.8, brief
4.6, place 4.4; last of all the held rows after the first at 1, the last first. A carried, `last` or
ended group is drawn with its first row or not at all (U79). The head's count is the held rows drawn plus
the "+N more held" figure (the model's `more_held` and the rows the fit put away), so it always adds up.
Its classes are prefixed (`.trk__*`, `.trk-trow`, `.trk-crow`, `.trk-erow`): `.trow` is Idle's timers.
"WAITING" stands only on a carried row, from `picks.pin.waiting`. The Pin and Dismiss buttons take a
click through `notTaken()` (review T453, finding 4). Its region figures are held by
`test_page_browser.py` (`TRK_DESIGN_HELD`: held rows drawn of eight at the longest and usual values,
P-off 8 and 8, L-off 8 and 8, P-on 7 and 8, L-on 5 and 6, in a seat).

**Combat's records (stage CB2 part A, Dec 8 and 9; DECISIONS VW-36 and VW-40, rulings U85 to U90):** the section "Combat's records" of `app.js` draws CB1's keys and words nothing: a line is toned exactly when its `tone` key is "warn" (or "bad"), never by its words. Toned lines stand in the caution band (`ul.cwarn`) under the contract card and never give way; the same lines untoned stand in the records pane (`section.ref.cbr`, "From the game's records"), beside the contract in a ship and first in the reference row on foot, which gives way at 2.7, unless it holds an untoned site line: then it is held and its other lines go one by one, the last first, counted on its "+N more" with `expect_more` as the base. Past the third `expect` line a line goes at 6.5, the partial-pay line at 6.6; FIT 6.4, RECENT rows 6.3 (the oldest first), `law.crime` in the law pane, which a crime alone draws too (`lawShown()`: a jurisdiction, a mark or a crime; the lead's ruling on review T489, fix round T499). On foot with the cards drawn, the block beside them is drawn only when it holds something (`ship_left`, `health` or a law pane); without the cards a `law` object keeps main's "No contract" block. The cards (`.fams`, with no contract) take a kind of fact off every card at once (OFFERED 6.9 to PAY 6.0), then the untoned card lines (5.5 to 5.3), then the cards after the first (2.9, counted); the estimates' source (`after_est_from`) is in sight only while a drawn card's PAY estimate is drawn (`style.css`, `.fams:not(:has(.fam:not(.is-cut) [data-est]:not(.is-cut)))`); a card with its eight fact keys null carries the held line "?: solo, risk, rep, pay, marked". PG-15's cap is built in `fit()` (`uncap()` first, `capBelow()` after `fitText()` and again after `growLeads()`, Combat only): a tally figure, the ship's name, the contract title or Health's and Your ship's big line as large as the current objective drops to the largest type token below it, never under 18 px, and carries `data-capped`. Combat's contract card's counted objective lines ("2 more above", "+ 1 more") give way at 1.9, one level after the rows they count (`cbCounted()`, the lead's ruling of Dec 8: "Objective N of M" already says where the player stands); every other view's card keeps them. While they stood, an on-foot contract in L-on with the hand-pick bar overflowed by 5 to 51 px; with them gone the spare is 12 px (f2, f3), 28 px (f3-open) and 16 px (f5) [seen, Dec 8]. With a contract at 1920 x 1080, the terminal and the readings band on, the tally (4) gives way and the records pane (2.7) stays, the design's order (`test_page_browser.ReadoutsOnCombat`; DECISIONS VW-40). A model without CB1's keys draws Combat as before (`OldAndNewMeetInTheBrowser`).

Combat's caution band (`ul.cwarn`) holding four lines or more stands two to a row from a view region of
1,000 px, and from 1,050 px (every landscape frame) flows instead: each line as wide as its words, short
lines sharing a row, 4 px apart (`style.css`, the two `@container view` rules; one to a row lost a line in
L-on with the bar, and two to a row ran over there). With no contract, the picked families' cards stand
above the tally, as a contract does (the tally first is kept only with nothing picked), and two to a row
where the view region is 1,500 px or wider (`.fams__cards`, a container query, never the window).

**Cargo with contracts (stage CG2 part A1, Dec 9; DECISIONS VW-41, PG-19, rulings U98 to U104, U115):** the section "Cargo's manifest and record" of `app.js` draws CG1a's keys and words nothing but its captions. With `manifest` set (from one contract on) the hero's middle figure is Still to deliver (`cgLeftFig`: `left.scu` and "SCU", "at least" before it on the figure's own line exactly when `left.at_least` is true, `left.text` alone where `left.scu` is null, "In all" and `total.text` under it; absent with `left` null) and its third the manifest's own grid (`cgGridFig`; the top-level `grid` and `contract_total` are not drawn), whose answer is the records' toned line (`.fig__sub--warn.cln--warn`) exactly when `grid.tone` is "warn". With no stop under way the two stand in the built lead's `.cargo__figs`. The row (`.act__main.cg-main`, no level: it holds the current objective) holds the contract card, drawn without its stop list (its objectives as for a contract with no stops; its title a fit unit at 1.9, on Cargo only, PG-19), and the side pane `.act__ref.cg-side`: the manifest (`cgManifest`, `.cman`: "Pickup: ?", the places in the model's order with "?" for a null place and "you are here", each stop by `cgStop` in the built `.stop` row's three columns, its look by its `state` word alone, the contract tag only from two contracts; "+N more" with `manifest.more` as the base; the notes but the `no_pickup` line while `pickup` stands and one contract is held) and the record under it (`cgRecord`, `.cbr.cg-rec`: the line, then one line per order; `lines` and `orders_line` not drawn). The built trade pane's lines (`trade`, `earned`), when the model sends them with a manifest, stand in the side pane after the record as one unit at 4 (a state the design did not draw). What gives way: the record's orders 6.6, counted on its "+N more" with `orders_more`; its line 6.5; done and failed stops 6.4, counted; the notes 6.3; open stops 2.4, counted; the card's title 1.9. The hero, the stop marked "now", "Pickup: ?" and a place's name while one of its stops is drawn never go (the stylesheet hides a place whose stops all went). Travel draws `stops_there` as the small block "Your stops there" (the destination's name as its asof, the box icon, one line each) in `.cg-there`, after the plan's list and before the place's own "On arrival", at 7.3. A model without these keys draws Cargo and Travel as main did (`test_page_cargo.OldAndNewMeetInTheBrowser`).

**Cargo with trade (stage CG2 part A2, Dec 9; DECISIONS VW-41, PG-17 as widened, rulings U106 to U109):** the section "Cargo with trade" of `app.js` draws CG1b's keys and words nothing but its captions. `cgTradeBlocks` makes, in this order, the goods cards (`.act__hero.gcards`: the line `goods_line` with `goods_from` once at its right and the switch while `picks.goods.can_switch`; one to three full cards, half cards (`.gcards--half`, `.ore--half`) exactly from four; a card by `cgCard`: the name, `margin.text` at the head's right, muted (`.gc__m--neg`) exactly when `margin.value` is below 0, `for_ship` whole and unclamped, then BUY AT, SELL AT, BUY HERE, SELL HERE from `buy`, `sell`, `at_here.buy`, `at_here.sell`, each through `cgPrice` (datedLine: the figure, its day and the accent "here" when `here` is true never shrink, the place and system after them do), a row absent where its source is null), or with no card the switch alone (`.cg-sw`); then `buy_here` (`cgBuyHere`, `.selltab.cg-bh` with `.bhr` rows: "Sold here, pays more elsewhere", `from` once, WHAT with `for_ship` under it, BUY HERE, SELL AT, MARGIN as the model's text; "+N more" with `more`). With no haul (no `contract` and no `manifest`) they stand before the built trade pane; under a haul after the contract row. Then the trades (`cgTrades`, `.cg-trades`: "Trades this session" and "as logged", a `.trow2` row per `rows` entry with the quantity `scu` "SCU", else `logged`, else nothing; "+N more" with `more`; Spent, Earned and Net each only when sent, no `.tsum` line when all three are null; `open` as "what: text" and `last_session`'s text alone, as `.cln` lines). The switch (`cgSwitch`) reads "Show my picks" while `picks.goods.showing` is "plan" and "Show the plan" while it is "picks", and sends one `POST /api/picks/group/show` with `{"group": "goods", "show": ...}` through `change()`: the page changes on the next message. The empty block's second line is the user's ("Stops come from contracts and trades from the log; the log cannot see the cargo grid.") and stands with the trades but not with a card, buy-here or the switch. What gives way, with no haul: buy-here rows past the third 6.8 and the trades' rows past the third 6.0, counted; on every card at once (`data-group` `cg-here`, `cg-est`, `cg-buy`, `cg-sell`) BUY HERE and SELL HERE 5.9, the estimate 5.7 (a buy-here row's too), BUY AT 5.6, SELL AT 5.5; the cards after the first 2.9, the last first, counted on "+N more picked". Under a haul (D4): the same rows and kinds, the cards after the first 4.6, the cards block (or buy-here, or the switch alone) 4.5, the trades 4.4, all before the controls (3). Travel draws `goods_there` beside "Your stops there" in `.cg-there` as the small block "What terminals there buy and sell" (asof "each dated", the sell icon, two lines each), at 7.4. Selling draws `goods` as "Your goods" (`.selltab.cg-goods`) right after the head, each row the built picks row (`sellPickRow`, which the place's table also uses now) with "Bought" or "Picked" (`.sr__why`) under the name by `why`; while it stands, the rows of both tables past the second give way at 4, counted (`sellCut`), and the plan's figure (`.sellhero`) at 4.5. A model without these keys draws the three views as main did (`test_page_cargo_trade.OldAndNewMeetInTheBrowser`). One count of the design is not met: g4-nosum in P-on with the bar draws 5 trade rows where the mockup measured 6.

**The idle view's "Last known" block** (plan T539 stage K2, the design's variant 2,
the user's choice of Dec 9). With no game running, `vIdle` draws one block after the facts and before
the bottom row (which keeps `margin-top: auto`, so the block takes room from the empty band, never from
the bottom row), from the idle model's `last_known` (the payload's `last` object; the model's `last`
stays the hello's since line). Its head is always "Last known"; its right side reads "Cut short
<when_text>" with the warn icon only when `cut_short` is true. Then the balance at the facts' figure
size (`--t-2xl`, `--t-3xl` in the tall shape) with "aUEC" and "As of <as_of>", and the ship's name
with its time, then an H2 row and a QT row, each only when sent, as the band words them (key,
segmented meter through `meter()`, value, its own time; the band's warn and bad tones). A balance over
`LK_LONG` (11) characters puts the block in one column (`lastk--long`), the ship under it; under 900
px of region the same by a container query. The page takes a value as `renderReadouts` does: a figure
of `RO_FIGURE`'s form, a percent of `RO_PERCENT`'s, a time of 1 to `RO_WORD_MAX` characters, a ship's
name of 1 to `LK_NAME_MAX` (64), a fill a number from 0 to 1, a tone "warn" or "bad" or none; a part
with anything else (a value with no time of its own included) is not drawn, and with neither a
balance nor a ship there is no block at all, the view's nodes exactly as with no key. The block has
no `data-cut`: the fit drops the bottom row's lists before it. Its rules are the design's,
moved into `style.css` after `.idle__last` as they are. Measured by
`tests/test_page_last.py` (headless, 2026-12-09): 145 px high in P-on, L-on and L-off and 175 px in
P-off with the design's Fresh values; 284 px (339 px in P-off) at the longest values; no text under
18 px (20 px in the tall shape); nothing wider than its box; at the longest values in landscape with
the terminal on, the bottom row reaches 1.33 px into the view's bottom padding (scrollHeight 892
against 891), which `overflows()` counts as fitting.

**The strip's aUEC cell while the game starts** (plan T539 §5.8 part 5, the user's yes of Dec 9).
`renderReadouts` draws the last known balance from the payload's top-level `last` in the aUEC cell
(`#b-bal`) exactly when the game runs (`view.rule` is not "no_game"), no live balance is drawn (the
readouts block is null under its rules, "menu" included, or its `balance` is null) and
`last.balance.text` is a figure with a time (`roHandOver`). The cell then has the class `si--last`
(the figure in `--c-text-2`, one step down from live text) and its key reads "aUEC · <as_of>", or
"aUEC · CUT SHORT <as_of>" with the two words in `.si__cut` (amber) when `cut_short` is true; the key's
title says "aUEC, last known ...". The CUT SHORT span is made once (`roUi.balCut`). When the live
balance comes, the cell is the live one in place: the key back to "aUEC", the class off, never two
figures. With no game there is no cell: the idle block has the figure. The compared JSON is now
`[block, hand]`, so a change of `last` alone redraws the cell, and nothing else does.
