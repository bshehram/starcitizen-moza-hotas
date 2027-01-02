# The trade desk

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 7410-7663. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- The dashboard's process connects nowhere; one function builds every argument list; the budget stays on this PC
- The run is on a thread of its own; the trim; the pin's steps; the board's signature; the fence
- "Sell what you carry" (plan T964)
- "The best margins", the service's half (plan T998)
- The page (stage TD4)
- The hold, "To sell" (plan T964 stage SW5)
- The view Trade (plan T998 stage MG4)

## The trade desk (plan T943)

Stage TD2, the service's half (the plan is `.claude/scbot/notes/T943/PLAN.md`, git-ignored; shapes and answers:
`STATE.md`, "The trade desk"). Module: `scdash/tradedesk.py`; wiring in `service.py` (`_setup_trade`, `_td_*`,
`_api_trade_ask`, `_api_trade_pin`, `_api_trade_gone`). It follows "Force feedback"'s pattern: the other tool runs as a child and
its rules stay in it.

- **The dashboard's process connects nowhere.** `tradedesk.py` imports no network module and nothing of
  `tools/sctrade/`; the reader, a child (`sys.executable -B <repo>/tools/trade.py ...`, no shell, stdin closed,
  no window, below normal priority), goes online under its own allowlist and cache rules. Only on a press:
  nothing runs at the start, on a schedule or when a view comes up (the plan's D2).
- **One function builds every argument list**, `tradedesk.commands`; a test holds it so. Nothing a request carries
  is on it: an ask's body is exactly `{}`, a pin's key is only compared with the keys the service made. The ship
  and the place come from the log's state and pass only by `safe_name` (1 to 60 printable characters, no
  leading `-` or space, no quote or backslash). `Service._td_ship` gives the ship a press sends and where it came
  from (four steps since T964, below); `hints["trade"]` carries both (`ship`,
  `ship_how`), so the model's `for.ship` and `can_ask` match a press (review T951 F-e). The budget is the newest balance a fresh reading of the game's
  stream gave this run (`_td_balance`, set in `_td_turn`), a whole number above 0 or nothing: the user's answer
  to the plan's Q3 (Dec 17) made the balance the route budget. **It stays on this PC** (plan T1000 stage T1,
  `.claude/scbot/notes/T1000/PLAN.md` section 6 change 1; the user's yes of Dec 18 to its Q4; CIG's Star Citizen
  Developer Terms and Licence, section 5: "Keep telemetry on the player's device and connected local peripherals
  unless the documentation expressly permits a specific transfer and the player enables it"): `tradedesk.commands`
  passes it to the reader as `routes --local-budget N`, never `--budget`, and the reader asks SC CargoDeck's route
  finder with no cap (`cargodeck.NO_BUDGET`, the body the same as with no balance) and cuts CargoDeck's rows to the
  balance itself (`cargodeck.apply_budget`: `floor(balance / buy price)` SCU, a row it cannot buy one SCU of left out
  and counted, a cut row's net and aUEC/h worked out again from CargoDeck's figures, the rows ranked again; the
  reader's own loads are capped as before). The figure is in no request body and no cache file; it is in
  `desk.json`'s `for.budget` (the budget the run used, with `for.budget_read`) and nowhere else (`service.trade`
  and `status.trade` never carry it; the trimmed answer keeps `cargodeck.local_budget`'s two counts only). So
  CargoDeck's order is its order for any budget, and the desk shows the reader's: a cut row carries `cd_rank`
  (CargoDeck's place) and `capped` (CargoDeck's own figures), its `net_how` reads "worked out here for what the
  balance buys" (`views.DESK_CD_NET_HERE`, also on a pinned run copied from such a row: the pin's `here`), and the
  source line reads "CargoDeck's routes, checked, ranked here for the balance" when a row was cut, with "N not
  affordable with the balance" on its sub-line when rows were left out. Log-derived facts (ship, place, the hold)
  may still go (the user's answer to plan T998 Q3); only stream-derived data stays here. Tests:
  `test_tradedesk.BalanceHereT1000` and `Commands.test_t1000_*`, `test_views_desk.BalanceHereTest`,
  `test_tradedesk_service.test_t1000_*`, and in `tools/test_trade_cd.py` `ApplyBudget` and `LocalBudget`.
- **The run is on a thread of its own** (`Desk._run`), never under the main loop's lock; the handler answers at
  once and the thread wakes the loop at its end. One at a time (409), none within 30 s of the last one's end
  (`"started": false`), each child ended at its limit (180 s routes, 60 s sell, 30 s market). The service ends no other
  process. A run under way at a restart finishes by itself (it only writes the reader's own cache).
- **The trim keeps keys by name** (`tradedesk`'s specs, the reader's own names); a key it does not know is
  dropped, a string scrubbed and cut to 60, a non-finite number or a bool where a number goes is null. A failed
  run never replaces a good `desk.json`; it shows as `failed`; an exit 2's reason is the reader's own first line
  (`reader_reason`, cut to 120), `UNKNOWN_SHIP` only when it printed none. The reader prints its one-leg rows before its
  circuits, so the trim keeps the 10 own rows of both kinds with the highest `profit_per_hour` (ruling G9: a
  stable sort, a row with no finite figure after every row with one); CargoDeck's and the market's rows keep
  their source's order.
- **The pin's steps come from the log** (`tradedesk.mark_done`, pure, run in `_td_turn` and saved when it
  moved): a counted `commodity_buy` of the leg's commodity after the pin's time, then a counted
  `commodity_sell` after that buy; names compared without case, spaces or punctuation. A trade row whose
  resource id the reference table does not name (`commodity` null) marks nothing.
- **The board's signature** carries `_td_version` (moved when `hints["trade"]` changes), not the hint's JSON:
  the answer is about 10 KB and the signature is taken every turn.
- **The fence.** Under `SCDASH_TEST_NO_GAME` a live instance has no desk unless `SCDASH_TEST_TRADE` names a
  stand-in script (`service.log` says so); tests give `Service(trade=(script, folder))`. A replay has none, and `POST /api/settings`
  answers 409 for `trade.enabled` there.
  `tests/tradedesk_standin.py` does what a control file (`SCDASH_TRADE_STANDIN`) says: print a fixture of
  `tests/tradedesk_fixture/` (invented figures), junk or N bytes, sleep, exit with a code, count request lines, or write one stderr line (`err`).
- **"Sell what you carry"** (plan T964 stage SW3, `.claude/scbot/notes/T964/PLAN.md` 5.5 and 5.6, git-ignored):
  - **The hold** each turn (`_td_hold_turn`, inside `_td_turn`, under a guard of its own: a fault makes
    `hints["trade"]["hold"]` null for the turn and nothing else): `hold.build` over the state's trade rows,
    kiosk lists, lost ships and vehicles, the ledger hint's carried `lots` and the user block's `trade_gone`.
  - **The ship a press sends** (H-V9, `_td_ship`, the first that gives a name): aboard; the ship selected on a
    commodity kiosk within 15 minutes ("on the kiosk": at a terminal, the ship the cargo goes into); this
    session's last ship ("last aboard"); the closing state's ("last flown"). Mid-session `_last_after_build`
    clears `board_hints["last"]` for the page once a build draws a live balance, until the game is gone; the
    desk keeps the glance it cleared (`Service._td_last`, T997: until Dec 18 a press on foot before boarding
    found no ship and Ask was disabled), so step 4 still answers then. With the recorder's switch off there is
    no closing state and no step 4.
  - **The third child** (H-V2, H-V3): `hold_groups` groups the open lots with a named commodity by resource, the
    largest paid first; `commands(..., holds)` asks about the first 3 by `asked_holds` (a name by `safe_name`
    and no "=", an amount only as `scu_arg`'s text) and builds `sell` for each start `routes` may end up with,
    so the sell sends the same `--ship` and start (after a `routes` that ended on exit 2, the ship-less sell
    instead: plan T998 M-V9, below). It runs after `routes` and before `market`, 60 s limit a try, and
    never fails the run (`Desk._sell_end`: the answer, or `sell` with a reason). With no ship and a group the
    run is `sell` (no `--ship`; `--from` the log's place, else `--no-start`; since M-V9 the one, then the other
    on exit 2) and `market`; that run fails when
    `sell` gives nothing, since it has nothing else to show (a choice: it keeps a good `desk.json`). No ship
    and no group: 409, until plan T998 stage MG2 (below), which removed it.
  - **`desk.json` schema 2** (`for.holds`, `for.ship_how`, `sell`; `routes` null with no ship), a schema 1
    file still read (`clean_answer`); `trim_sell` keeps the sell answer by name (H-V4; `stock` by `stock`,
    null from a reader older than stage SW1b; the best confirmed and best single rows kept past 6).
  - **The log line and `service.trade`'s `last`** (H-V7) add how the ship was known, the groups asked, the
    children that ran and the sell exit; never a commodity's name, an amount or a price.
- **"The best margins", the service's half** (plan T998 stage MG2, Dec 18; `.claude/scbot/notes/T998/PLAN.md`,
  git-ignored; M-V1 to M-V8, M-N1, M-N2). Nothing new is drawn by it (MG3 is the model, MG4 the page).
  - **A run needs no ship** (M-V2). Its children by what the press knows: a ship: `routes`, `sell` with a hold
    group, `margins`, `market`; no ship and a group: `sell`, `margins`, `market`; neither: `margins`,
    `market`. The 409 "no ship known yet" is gone (`tradedesk.NO_SHIP_ERROR` with it); an ask is refused only
    with the switch off or no desk (503), while a run is under way (409) and in the 30 s burst (200,
    `started` false). `tradedesk.commands` never returns None now.
  - **The margins child** (M-V1, M-V3): `trade.py margins [--system <S>] --sort scu --auto-load
    --stations-only --top 3 [--no-cd] --json`, built by `commands` alone from `MARGIN_SORT` ("scu"),
    `MARGIN_TOP` (3) and `MARGIN_CD` (True), the user's answers of Dec 18; 90 s limit. `<S>` is
    `Service._td_system()`: the system the location table gives `State.location["code"]`, the place left or
    not, only through `safe_name`, else none (the reader's anywhere mode); the service keeps no list of
    systems. On the reader's exit 2 the child runs once more without `--system`. `hints["trade"]["system"]`
    is what a press now would send. Never the balance (CIG's licence section 5, plan T1000).
  - **When a run fails (M-V4).** Each of `routes`, `sell` and `margins` ends as an answer (exit 0 or 4 with an
    object its trim reads) or as `{"exit", "reason"}` (`sell` keeps its `{"exit", "obj": null, "reason"}`).
    The run fails, and leaves the answer in hand and `desk.json` alone, only when none of the three answered;
    its reason is the first failed child's, in that order; `market` runs only in a run that is kept. Until MG2 a
    failed `routes` failed the run. The table, with `test_tradedesk.MarginRun.test_p9_the_mv4_table` over
    every row:

    | routes | sell | margins | the run | desk.json after |
    | --- | --- | --- | --- | --- |
    | answered | any | any | kept | the new answer, a failed child with its reason |
    | failed | answered | any | kept | new; `routes` `{"exit", "reason"}` |
    | failed | failed or not run | answered | kept | new; `routes` `{"exit", "reason"}` |
    | failed | failed or not run | failed | failed, `routes`' reason | unchanged |
    | not run (no ship) | answered | any | kept | new; `routes` null |
    | not run | not run (no group) | answered | kept | new; `routes` and `sell` null |
    | not run | failed | answered | kept | new |
    | not run | failed | failed | failed, `sell`'s reason | unchanged |
    | not run | not run | failed | failed, `margins`' reason | unchanged |
    | failed by exit 2, the ship refused (M-V9) | the ship-less `sell` answered | any | kept | new; `routes` `{"exit": 2, "reason"}`, `for.ship` the ship |
    | failed by exit 2, the ship refused (M-V9) | the ship-less `sell` failed | failed | failed, `routes`' reason | unchanged |
    | a fault in the run | | | failed ("exit ?") | unchanged |

  - **The `sell` child never fails for the ship or the start alone** (M-V9, ruling 5 of plan T998, Dec 18).
    `commands` also returns `sell_no_ship`: `[(start_how, argv), ...]` in the order tried, `"log"` (`--from`
    the log's place, when it passes `safe_name`) then `None` (`--no-start`), `[]` with no group, never
    `--ship`, a budget or `--system`; `sell` keeps its shape (with no ship its one list is
    `sell_no_ship[0][1]`). `Desk._run` sends `sell_no_ship` with no ship, and after a `routes` whose last try
    (`--no-start`, where only the ship can fail) ended on exit 2; in every other case with a ship (`routes`
    answered, timed out, did not start, exit 3 or another code, an unreadable answer) the one `sell` with
    `--ship` and the start `routes` ended on, as before. The walk moves to the next start only after an exit 2
    with no timeout and no start error (60 s a try); each try's exit is in the log line's `exits` and its
    request lines counted, `sell` is named once in `children`, and `_sell_end` words the last try.
    `for.ship` and `for.ship_how` stay what the desk knew at the press; `for.start_how` and `for.place` (and the
    log line's `start`) are the last sell try's start. That the reader answers `sell --from <a place it does
    not know>` with exit 2 was read in `tools/trade.py` (`ds.resolve_place` raises `names.Unresolved`, which
    `main` turns into 2) and seen on Dec 18 with `--offline` on the reader's fixture ('no place matches ...');
    an unknown ship given to `sell` exits 2 the same way ('no ship matches ...'). Tests:
    `test_tradedesk.SellCommands.test_mv9_the_ship_less_sell_lists`, the class `SellWalkMV9`, two rows of
    `MarginRun.test_p9_the_mv4_table`, and `test_views_hold.RefusedShipMV9Test` (the model draws "To sell"
    from such an answer, the desk's note `routes`' reason, tone "warn"). The stand-in answers a `sell` with
    `--from` from `sell:log` and one with `--no-start` from `sell:none`, each falling back to `sell`.

  - **`desk.json` schema 3** (M-V6): `for.system` (the `--system` of the margins child that ran last, null
    after the retry or with none) and `margins`; `routes` may be a failed child's `{"exit", "reason"}`;
    `clean_answer` reads schema 1, 2 and 3 (`margins` and `for.system` null in 1 and 2; schema 1 and 2 keep
    their own rules for what makes an answer). `trim_margins` keeps the reader's answer by name (M-V5:
    exactly two divisions, `within` then `out`, else "unreadable"; 3 rows a division, 4 asks, 3 `above` with
    `above_more` counting the cut; `STATE.md`, "The trade desk", has every key).
  - **A margin row's key and pin** (M-N1, M-N2): `margin_key` (kind "margin", the commodity, the two ends'
    `terminal`, which in the reader's `margins --json` is the terminal's name, not a key, with its system: Pyro
    and Nyx each have a Stanton Gateway); `pin_record` falls to `margin_pin` for one: `source` "margins", one leg with `load` null,
    `net`, `minutes`, `per_hour`, `cost` null, `per_scu` the margin; `clean_pin` takes `source` "margins" and
    `per_scu`; `mark_done` unchanged.
  - **The log line and `last`** (M-V7) add ", margins exit <code>, system <S>" (a retry "2>0", "Pyro>-") and
    `last.margins_exit`, `last.system`; never a commodity, an amount or a price.
  - **The tests' fence** (M-V8): the stand-in answers `margins` from `tests/tradedesk_fixture/margins.json`, a copy
    of MG1's `tools/trade_fixture/expected/margins.json` (since T1019; `FenceMV8` checks the copy, line endings aside),
    by the keys `margins:system`, `margins:any`, else `margins`; the tests take their expected figures from the file.
    Tests: `test_tradedesk.py` (`FenceMV8`, `MarginCommands`, `MarginTrim`, `MarginPin`, `MarginRun`) and
    `test_tradedesk_service.py` (`MarginsService`, and `Ask.test_mv2_no_ship_and_no_hold_starts_margins_and_market`).
  - **`POST /api/trade/gone`** (H-V6, `CHANGE`, exactly `{"lot", "gone"}`): "Not carrying" on one lot takes
    off the whole group of its resource (ids into `trade_gone`, at most 30), and `false` puts it back; 409 for
    an id not on the desk, 409 in a replay, 503 off. Kept across a restart in `state.json`.
  - **A sell row's pin** (H-N1, H-N2): `sell_key` (kind "sell", commodity, terminal); `pin_record(...,
    groups)` falls to `sell_pin` for such a key: source "sell", `done.buy` already set to the group's newest
    lot's buy time, so `mark_done` (unchanged) marks the sell step at the next counted sale. Every "paid" and
    net is the log's price, before the kiosk's loading fees.
- Tests: `python -m unittest test_tradedesk test_tradedesk_service` from `dashboard/tests` (79 tests, about
  21 s); none starts the real reader (the stand-in answers `sell` from `tradedesk_fixture/sell.json`).

**The page (stage TD4, design A "stacked" by T948, the plan's section 5).** `app.js`'s block "the trade desk and
the pinned run" (`tdBlocks` and its `td*` helpers, before `vCargo`) draws Cargo's `run` (block key "run", `.td-run`)
and `desk` (key "desk", `.td`), in that order: with no haul after the head, the lead or hero and the keys line,
before the goods cards, buy-here, the trade pane, the trades and the controls; under a haul (`contract` or
`manifest`, as `vCargo` has it: ruling G8) after the contract row (`main`), before the trade blocks. Cargo's empty
block is left out while either is drawn (G5). The desk: the head (coin, "Trade desk", `asked` with "old answer"
exactly when `asked.stale`, or `busy.text` "since" `busy.when`; the button, `data-td="ask"`, `ask_word` or
"Asking", disabled exactly when `can_ask` is false or `busy` is set), the `for` line (`for.budget` and
`for.budget_read` in brackets: G1), the source line, `mismatch` and the note (amber with the warning icon exactly
when `note_tone` is "warn", the find icon for `note_kind` "never", else the dot: G2; no sentence is read), then
"Best route" (or "Best by the reader" with `source.kind` "own"; `best_note` a warning line; the net the largest
figure, "Pin this run"), "More routes" with the rank (CargoDeck's order), "Market" (null: "?"; no row:
`market.empty`) and the reader's own (null: nothing; no row: `own.empty`). With `state` other than "ok" only the
head is drawn (R-G6). A row is in the warning look exactly when `check.tone` is "warn"; "here" and "over balance"
exactly where `here` and `over_balance` are true; a circuit draws each leg with its two ends; a route's ends stand
one per line in a list under 1,300 px wide (`@container tdl`, G6; `test_page_static` knows the name). The run: its
head ("Pinned run", `pinned` · `source`, "Finished" exactly when `finished`, Unpin `data-td="unpin"`), the title,
`changed` (a warning line), the steps by their `state` word ("now" the largest), the sum line. Every text is a
key's value set as a text node of its own (`tdQ`: "?" for an unknown); a null end draws "?" for its place, price, age and source, the captions of R-G4 aside. Presses go
through `change()` once each: the button `POST /api/trade/ask` with `{}` (an answer with `started` false toasts
`TD_STARTED`), a pin (`data-td="pin"`) `POST /api/trade/pin` with `{"key": <the row's key>}`, a pinned row's pin
and Unpin `{"key": null}`. What gives way is `TD_LV` (R-G7: no haul / under a haul: own rows past the 2nd 7.9, the
own section 7.8, market rows past the 4th 7.6, more-route rows past the 3rd 7.4, market rows 3 and 4 5.3 / 4.85,
more-route rows 2 and 3 5.25 / 4.75, the market 5.2 / 4.8, the best never or 3.4 with a pin / 4.3, the whole desk
never / 4.25, the run's done steps 3.9 / 4.2, its title never / 2.6, its sum 2.2 / 2.55, its open steps 1.8 / 2.45;
the source's sub-line 2.8, the best's `net_how` 2.75, the `for` line 2.7 in both); since T958's drop order (the user's, Dec 17): with no haul the first more-route row 2.5 (`rows1`) and the "More routes" list whole 2.45 (`more`); under a haul the run's when · source with its Unpin 2.42 (`runWhen`) and its head line 2.41 (`runHead`); and in `cgTrades`, with no haul and the desk or a run drawn, the trades' rows 1 to 3 and the open-buys line 2.6, the block 2.4 (otherwise unchanged), each dropped row counted on its
list's "+N more" with the model's `more`; never the desk's head with no haul, the best while nothing is pinned, the
run's now step or `changed`. Travel draws `run_there.text` last in "Your stops there", the pin icon before it. The
settings pop-up's "Trade desk" part (`set-td-h`, radios `tradedesk`, `trade.enabled`), after "System stats", is
drawn only while the message carries `service.trade` and disabled in a replay; its help is `SET_TD_HELP`, the
sentence the user kept with the commodities' names added (plan T964 H-G7, DECISIONS ST-20). The rules are `style.css`'s block "the trade desk", the mockup's `desk.css` without
arrangement B, built tokens only. Tests: `test_page_desk.py` (stage TD4's part B).

**The hold, "To sell" (plan T964 stage SW5, the design T969 the user chose "as drawn" on Dec 17; DECISIONS VW-59,
VW-60).** With `desk.hold` (H-M1; null or absent: the desk exactly as before, H-M6), `tdBlocks` draws `tdHold` inside
the desk after `tdHead` and before "Best route" (H-G3): the caption "To sell" (box icon) with "by the log" and
`hold.sub` (an ellipsis, whole in its title); `gone.text` with "Undo" (`data-td="undo"`); the groups (`.thl`, one a
commodity group, H-M2): the lot line (`commodity`, `amount`, `of`, the boxed caption "earlier session" exactly when
`earlier`, "Not carrying" `data-td="gone"`, disabled exactly when `can_dismiss` is not true), the bought line
(`bought`, `sold`, "paid before fees" `paid`, `per_scu` "a SCU", the ship), `ship_note` (always the warning look),
`check` (the check icon; the warning look exactly with `tone` "warn"), `note` (the find icon with `state` "ask", else
the dot; warning exactly with `note_tone` "warn"), and with `state` "ok" the sell part (`.thsell`): its caption line
"Sell at", `source.text` (never shrinks), `source.sub` (gives way first, an ellipsis), then one unit `.thsell__end`
holding "old answer" (exactly when `asked.stale`) and the best's check tag ("no check" with no `check`), which wraps
whole to a second line where the three do not fit on one; the best sell row (`.thb`, H-M3: the place the largest
text, two lines at most, "#" `rank`, `system`, "here" exactly when `here`, the trip and "jump", the check's notes;
`price` "a SCU" with `age` (amber exactly with `age_tone` "warn") and `src`; at the right "about" and `fetch`, the
block's largest figure (H-G9), `takes`, `gain` with "over what you paid", or the warning icon and "under what you
paid" exactly with `gain_tone` "warn", and "Pin this sale"; `best_note` a warning line, `yours` with the coin); the
other rows (`.ths`, in the source's order with their ranks, the check tag and a small "Pin", a meta line) and "+N
more"; then the hold's `notes` (warning exactly with `tone` "warn") and the groups' "+N more". A sell row has the
amber bar and boxed tag exactly when `check.tone` is "warn" (H-G4: looks by key only; a one-source row's tag reads
"OK UEX alone" from `check.detail`). Presses through `change()` once each (H-G2): "Not carrying" `POST
/api/trade/gone` `{"lot": <group id>, "gone": true}`, Undo the same with `false` and `gone.id`, a pin
`POST /api/trade/pin` `{"key": <row key>}` (a pinned row's `{"key": null}`; no key: disabled). While `hold.lots` has
an entry the best route's caption line carries "for an empty hold" (`tdBest`'s `held`) and the best route with
"More routes" is one unit (`.tdroute`). What gives way is `TD_HOLD_LV` (H-G8, VW-60; no haul / under a haul): the
4th to 6th loads' lines 7.3 / 7.3, the first more-route row 5.18 / 4.345, "More routes" 5.15 / 4.34, the route unit
5.1 / 4.335, the 2nd and 3rd loads' other rows 5.0 / 4.33, the 1st load's rows past its first 4.95 / 4.325 and that
first 4.9 / 4.32, the 2nd and 3rd loads' bought line and check 4.8 / 4.31 and their sell part 2.95 / 4.315, the sell
caption's `source.sub` 2.8 / 4.3, `hold.sub` 2.78 / 4.3, the 1st load's bought line 2.65 / 4.29 and plain check
2.62 / 4.29, "Not carrying" 2.35 / 4.27, the plain notes 2.33 / 4.28, `yours` 2.32 / 4.28, "Pin this sale" 2.3 /
4.27; with a pinned run the hold whole 3.35 / 4.26, never its caption alone. Never: the 1st load's lot line and best
row, `best_note`, `ship_note`, a warning check or note, `gone` with Undo. While a group stands, nothing is pinned
and there is no haul the desk is not cut whole; under a haul with nothing pinned the contract wins and the desk
leaves whole at 4.25 (R-G7). The rules are `style.css`'s block "the hold" (built tokens only; the classes
`.thold`, `.thl`, `.thsell`, `.thb`, `.ths`, `.th__*`, `.tdroute`, `.tdb__empty`). Tests: `test_page_hold.py`.

**The view Trade (plan T998 stage MG4 part P; placement A of the design T1001, the user's pick of Dec 18; DECISIONS
VW-61 to VW-64).** `app.js`'s block before `tdBlocks`: `vTrade` (the view's head, then one desk frame `.td.mgv`:
`mgHead`, tdHead's first line and the one Ask without the `for` line; `desk.fail` as one warning line, M-G10; then
`mgBlock`), `mgDiv`, `mgRow`, `mgEnd` and `mgCheck` (the model's `word` and `detail` as given, amber with the warning
icon exactly when `tone` is "warn"). The model is `views.trade_view`'s (part R; the contract is the MG4 brief's):
`desk` (six keys: `_desk`'s `state`, `can_ask`, `ask_word`, `asked`, `busy`, and `fail`), `margins` (`margins_block`'s
own return) and `off` (a string: the view's empty block "No trade desk" with it, alone; `off` and `desk` null: the same
block with "?"; `margins` null: the head alone). `VIEW_LIST` lists Trade after Crafting with the coin; `SHORT_FEED` and
`HANDS_FOOT_VIEWS` hold it, so the on-foot hands block goes before anything of the view's (KY-V20). What gives way is
`MG_LV`, one flat table (M-G6, M-G7): 3.9 / 3.85 the third rows (out, within), 3.7 the sub-lines of rows 2 and 3, 3.5 /
3.45 the second rows, 3.35 a note with no tone (state "ok"), 3.3 `left`, 3.2 `above`, 3.1 the fee line, 2.9 `age_note`,
2.8 row 1's sub-lines, 2.6 the source line's sub, 2.4 the source line, 2.2 the caption line (state "ok"); a sub-line with
a "warn" stock never. The rules are `style.css`'s block "the view Trade" (`.mg*`, tokens only; the two divisions side by
side at `@container view (width >= 1500px)`). The rule `kiosk` (part R, `rules.py`) brings the view up by itself on foot
within 15 minutes of a commodity kiosk's line. Tests: `test_page_trade.py` (with `TRADE_CAPTURES` the frames' captures,
with `TRADE_MEASURED` one JSON line a frame in the design's probe's shape).
