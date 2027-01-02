# `trade.py`: `routes` with SC CargoDeck's finder, `sell`, `margins`, `market`

The four commands with rules of their own. The reader's basics are in `trade.md`.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

Sections:
- `routes`: SC CargoDeck's route finder leads
- `sell`
- `margins`
- `market`

## `routes`: SC CargoDeck's route finder leads

  - **SC CargoDeck's route finder leads `routes`** (plan T938; the user's word of 2026-12-17: CargoDeck's MCP
    server is their primary trade source, with the reader's own figures the check and the fallback). `routes`
    asks `find_trade_routes` once (`fetch.ask_cargodeck`) and prints its rows first, in CargoDeck's order
    (`sctrade/render_cd.py`), each checked against the reader's own data (`sctrade/cdcheck.py`, R-V1 to R-V4):
    each end matched by its normalized name inside its system and the alias table (never a prefix or the
    nearest name: no match is `not in our data`; a city's shop by R-N1a); an age per end from the newest
    passing report within 2 % of CargoDeck's price (its stated source first, `?` when none); a verdict, the
    first of `unknown`, `differs` (with ours), `unconfirmed`, `no stock`, `ok`; then the notes `one scan`,
    `stale`, `sources differ`, `auto-load ? (UEX: no)`, `legality ?`, `load > demand`, in that order.
    `Best confirmed: #N (buy 5d, sell 16h)` is the first `ok` row, with its two ages in the words of its `age b/s`
    cell (`--json`: `best_confirmed_age_h`). No row is hidden or moved for its verdict; a row outside
    `--systems` is counted, not shown. CargoDeck's `net`, `min` and `aUEC/h` are printed as given, `[ref CD]`,
    never recomputed, but with `--local-budget N` (plan T1000 T1): each row's load is cut to `floor(N / buy price)` SCU
    (`routes.py`'s rule), a row N cannot buy one SCU of is left out and counted, a cut row's net is CargoDeck's less
    the margin of the SCU not bought plus their share of its fees (taken to go with the load, plan T938 G2
    [inferred]; the fuel stays whole) and its aUEC/h that net over CargoDeck's minutes (kept, for its own load
    [verify]), and when a row was cut the rows are ranked again by `--sort`, ties in CargoDeck's order; `--json`
    rows gain `cd_rank` and `capped` (CargoDeck's own figures, or null), the object `local_budget` ({"budget",
    "capped", "left_out"}); the text gains a `CD#` column, `*` on the figures worked out here, a line saying what N
    did and a footer for `*`. Tests: `test_trade_cd.ApplyBudget`, `LocalBudget`. `+start` is the reader's own estimate [assumed]. The reader's own tables follow, byte for
    byte what `--no-cd` prints. When the route finder does not answer, the first line is `WARNING:
    CargoDeck's route finder did not answer (<reason>); the ranking below is the reader's own` and the exit
    code is 4; with `--offline` and nothing cached the line is `CargoDeck's ranking: not asked (--offline,
    nothing cached for these options)` and the exit code is unchanged. `--offline` uses a cached answer of
    any age (the bracket gives its age), `--no-cd` leaves CargoDeck out, `--cd-file FILE` reads a saved
    answer: none of the three sends a POST. `--json` gains the key `cargodeck`; `status` prints `CargoDeck's
    route finder: last asked <time>, fresh` (under 5 minutes: used without asking) or `expired`, the patch and
    the answers cached, or `never asked`, and its `--json` has `cd_route_finder` and `figures_one_scan`.
    Claude's sessions also call `sc-cargodeck` directly (`prompts/AGENTS.md` says how it is registered), for
    what the command does not cover. Before the leading scan (R-X) the reader kept UEX's older figure beside a
    fresh CargoDeck scan that no other source backed within 10 % (the one-source rule, R-M5), and so once
    priced a Pyro run lower than CargoDeck did [seen, 2026-12-17, 7:16 AM; plan T938 found it].

## `sell`

  - **`sell`** (plan T964 H-T1 to H-T9, `.claude/scbot/notes/T964/PLAN.md` sections 4 and 13, built as T966 on
    2026-12-17, H-T9 as T973 the same evening; `sctrade/sell.py`, whose docstring has the rule, and `render_sell.py`): where a load already aboard
    sells. **A second CargoDeck tool, and why:** the route finder plans a new purchase from a buy terminal's stock
    and cannot carry a load that is aboard (plan F10, D5), so `sell` asks `get_commodity_prices` (`cargodeck.PRICES_TOOL`;
    `cargodeck.TOOLS` holds the only two names ever sent), once a commodity, through the same allowed POST
    (`fetch.ask_prices`, `cargodeck.prices_body`). **What the request carries:** exactly `commodity` (the reader's own
    name of it), `auto_load_only` and `limit` 20; never the amount, the price paid, the ship, the place or a budget
    (the user's yes of Dec 17 to sending the name, plan Q3). The same arguments not asked again within 5 minutes,
    none with `--offline` (a saved answer of any age, else `not asked`), at most two POSTs a commodity (the ask and
    one retry), so six for three holds. CargoDeck's rows keep its order; a row is left out only by the filters, each
    counted in `cargodeck.left_out` (`outside_systems`, `unknown_place`: a station the reader cannot match, plan D6;
    `illegal`, `unknown_legality`, `manual_load`, `not_station`); each kept row has `cdcheck`'s sell-end verdict,
    its `origins` (`UEX`, `SCTT`, `scan`: CargoDeck's player scans; a CargoDeck row whose source is "UEX" is origin
    `UEX` and adds nothing beside UEX's own report, P15), the note `one source` with one origin, `age_h` the newest
    among them; `best_confirmed` the first `ok` row with two origins, `best_single` the first `ok` row (H-T8).
    **`stock`** (H-T9, on every row, after `origins`): the stock level the terminal had when the price was read, from
    the newest report that states one among the reports `origins` counted for the row (smallest `age_h`, on a tie
    `UEX`, `SCTT`, `scan`), `{"level": 1 to 7, "name": sources.LEVEL_NAMES[level], "src": that report's origin,
    "age_h": its age}`; a newer counted report with no level does not hide an older one with a level; only a whole
    number 1 to 7 is a level (UEX's `status_sell`, sc-trade.tools' saturation, a CargoDeck scan's `status`); null
    when no counted report states one, never a default and never a level from a report at another price or
    terminal; CargoDeck's own `get_commodity_prices` row states none. It is handed on only (plan D18: an old price
    read at an empty terminal is that terminal's top price, which the dashboard words): no rank, verdict, note,
    `origins`, `age_h` or `best_*` reads it. The text prints it in CargoDeck's check column after the age ("ok,
    UEX + scan, 11h, empty 12h"), nothing when null; the reader's own table does not print it. The
    reader's own sell figures follow (its `rows`, the same filters plus `--unconfirmed`, counted in the hold's
    `left_out`). `demand` null for 0; `takes` the smaller of the SCU and a known demand; `fetch` = `takes` x price,
    before the kiosk's loading and unloading fees (charged on the buy and the sale, [told] Dec 17; the game's files state it (GlobalShopCommodityParams [game]), and `sctrade/fees.py` (T1079, Dec 19) makes the
    estimate: the fewest boxes the commodity, the ship and both terminals take, the base once an end, nothing for an
    end loaded by hand; that the figures add up is inferred, and the one trade of Dec 17 took more at the buy and none seen at the sale (`fees.py`'s docstring). `routes` shows it beside the profit, never inside it;
    `sell` and `fetch` still count none); `minutes` the reader's estimate to the terminal plus its unloading (`routes.handle_min`),
    null with `--no-start` or no `--ship`; `jumps` null with no start. Exit 2 for a bad `--hold` (NAME=SCU, SCU above
    0, at most 100,000, two decimals), a fourth one, a commodity given twice or not known, `--no-start` with `--from`,
    `--top` below 1, no start known; 4 when CargoDeck did not answer for a hold (the first line `WARNING: CargoDeck did
    not answer for <commodity> (<reason>)`, the reader's rows still printed). The fixture's answer is the invented
    `trade_fixture/cd_mcp/prices_laranite.json`; `expected/sell.json` and `sell.txt` are the output byte for byte
    (`python tools/test_trade_sell.py --write` writes them again after a deliberate change). H-T9's tests are
    `test_trade_sell.Stock` (10, on the fixture's reports with levels patched or added in memory: the fixture
    files are unchanged, so every row of the pinned output has a level); 23 of 23 hand mutations of its rule
    caught (`.claude/scbot/notes/T973/mutate.py`).

## `margins`

  - **`margins`** (plan T998 M-T1 to M-T10, `.claude/scbot/notes/T998/PLAN.md` sections 3 and 4, built as T1013
    on 2026-12-18; `sctrade/margins.py`, whose docstring has the rule, and `render_margins.py`): with no ship, start,
    budget or hold, the best margins (sell less buy a SCU, before fees; `margin_pct` over the buy price) inside
    `--system` (`within`) and from it to the reader's other systems (`out`), or, without `--system`, inside one
    system and between systems (anywhere mode, `system` null); one row a trade (commodity, buy terminal), its best
    buyer the row and `more_buyers` the others; by `margin` (`--sort scu`, the default, the user's answer of Dec 18)
    or `margin_pct` (`pct`), ties by the sell terminal's name for a trade's best leg and by commodity, then buy
    terminal name for the order; `--top` (3) cuts, `totals` count before it. **The reader ranks; CargoDeck
    cross-checks** (the user's answer of Dec 18, for this list only): the legs pass `routes`' own functions in
    M-T2's order, each left-out leg counted once (`illegal`, `unknown_legality`, `unconfirmed`, `no_stock`,
    `manual_load`, `not_station`). CargoDeck's route finder is asked for its margin order (`fetch.ask_margins`,
    the same path, cache and 5-minute rule as `routes`' ask, at most two POSTs an ask): with `--system S` one ask
    `system: S` and one `from_system: S, to_system: X` for each other system of `cargodeck.SYSTEMS`, in anywhere
    mode one `system: "All"`; a system CargoDeck does not know is `not asked`. **What a press sends:** the name of
    a star system and nothing else of the user's (the user's yes of Dec 18; never the balance, plan T1000 T1).
    Each answered ask is labeled by `cdcheck.check` unchanged; a shown row's `cd` is CargoDeck's row for the same
    leg (`rank`, `agrees`, `fee_per_scu`), and `above` names every CargoDeck row (one a leg) that out-ranks the last
    shown row and is not shown, with its `why` (`unknown`, `differs`, `unconfirmed`, `no stock`, `not station`,
    `manual load`, `illegal`, `legality ?`, `no margin`, else `not ranked` with `detail` "ours #N" when the reader
    ranks the trade lower: a CargoDeck row within 2 % at each end can out-rank by margin a leg the reader ranks
    below the cut), at most 5, `above_more` the rest. `via` the gateways by the fewest jumps (`routes.system_path`),
    `[]` inside one system, null with no path. `--json`: M-T8's object (`command`, `generated_utc`, `system`,
    `options`, `divisions` with `key`, `from`, `to`, `rows`, `totals`, `left_out`, `cargodeck`; `sources`,
    `warnings`); an end has a `find --json` row's keys plus `body`, `origins` and `stock` (`sell.origins`,
    `sell.stock`, either side). The footer: "A margin is sell less buy a SCU, before kiosk fees [CargoDeck's
    estimate: about N a SCU for both ends, ref CD]. ..." (N the mean of the shown rows' `fee_per_scu`). Exit 2 for
    an unknown `--system` ("unknown system S"), `--top` below 1, more `--cd-file` than asks (`--cd-file` once an
    ask, in the asks' order); 4 when an ask that was due got no answer (first line `WARNING: CargoDeck did not
    answer for <In S | S to X | every system> (<reason>); that list is not cross-checked`). The fixture's answers
    are the invented `trade_fixture/cd_mcp/margins_within.json`, `margins_out_pyro.json`, `margins_out_nyx.json`
    (written by `.claude/scbot/notes/T1013/make_cd.py`); `expected/margins.json` and `margins.txt` the output byte
    for byte (`python tools/test_trade_margins.py --write`). SC Dashboard's trade desk runs it (plan T998 MG2).

## `market`

  - **`market`** (plan T943 R-T1 to R-T3, `.claude/scbot/notes/T943/PLAN.md` 4.2, built as T945 on 2026-12-17;
    `sctrade/market.py`, whose docstring has the rule): per commodity, among its sell figures (what a terminal
    pays) in `--systems` (default all) that pass the filters, through the very functions `routes` uses
    (`routes.legality`, `confirmed_ok`, `auto_load_end`, `station_end`: one rule, not a copy), the terminal with
    the highest figure; its average is `price_sell_avg` of UEX's newest sell row for that terminal and commodity
    (kept on every UEX report by `sources.uex_reports`, R-T3; nothing new is fetched); `change_pct` = (price -
    average) / average x 100 to one decimal. No average at the best terminal (absent, not a number, 0): the
    commodity is left out and counted (`no_average`), never another terminal's average; a rounded change smaller
    than `--min-change` (default 2; 2.0 is kept) is left out as `flat`. Order: the size of the change, then the
    name; `--top` (10) cuts, `totals.listed` counts before the cut. `--json`: `command`, `generated_utc`,
    `options`, `rows` (the place keys of a `find --json` row, `terminal` its name, plus `average`, `average_src`,
    `change_pct`, `auto_load`), `totals`, `left_out` (`flat`, `no_average`, and per figure `unconfirmed`,
    `manual_load`, `not_station`, per commodity `illegal`, `unknown_legality`), `sources`, `warnings`; no `args`.
    The text's footer: "The average is UEX's own for that terminal [ref UEX]; its window is not stated." The
    fixture's UEX rows carry invented averages (`.claude/scbot/notes/T945/add_avg.py`). Exit codes as `find`'s;
    `--min-change` below 0 or not finite and `--top` below 1 exit 2. SC Dashboard's trade desk runs it (plan T943).
