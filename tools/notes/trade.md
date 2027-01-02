# `trade.py` and `sctrade/`: the trade reader

Commands, sources, the cache, the politeness rules `fetch.py` enforces, what is never called and why, exit codes, the time model and the tests.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

Sections:
- The reader: commands, sources, the cache, politeness, what is never called
- Exit codes, the time model, the tests

## The reader: commands, sources, the cache, politeness, what is never called

- **`trade.py` and `sctrade/`: trade prices and routes from open community data** (plan T931,
  `.claude/scbot/notes/T931/PLAN.md`, the user's ask of 2026-12-16; built as T932 stage A, T933 stage
  B, T934 stage C; SC CargoDeck's route finder, checked row by row, and the leading scan: plan T938,
  `.claude/scbot/notes/T938/PLAN.md`, built as T939, T940 and T941 on 2026-12-17). For a session asked "prices at a place", "who buys or sells a commodity best",
  "a good route for this ship". Standard library only; the package's docstrings are the reference.
  - **Nine commands:** `prices <place> [--commodity C] [--all]`; `find <commodity> (--buy | --sell)
    [--system S] [--near PLACE] [--top N] [--unconfirmed]`; `routes --ship SHIP [--from PLACE | --no-start] [--scu N]
    [--max-box N] [--qt-speed MM_S] [--budget AUEC | --local-budget AUEC] [--systems a,b|all] [--legs 1|2|both]
    [--sort hour|profit] [--top N] [--illegal] [--any-stock] [--unconfirmed] [--auto-load]
    [--stations-only] [--no-cd | --cd-file FILE]` (`--ship`, since T950, in this order: a class key of
    `dashboard/reference/ships.json` (`DRAK_Golem_OX`, letter case aside), its maker and model as that table writes
    them (`Drake Golem OX`, what SC Dashboard's trade desk sends), R-N5 over sc-trade.tools' ships and the store's
    as before (`ox`, `golem ox`), then a model name of that table (`Avenger Titan`); the first, second and fourth only
    whole, never a prefix or a part, and two ships (two makers' `Blade`) exit 2 with both names; `Dataset.ship`'s
    docstring has the rule, `test_trade_core.ShipWholeNames` the tests; SC CargoDeck's ranking first, checked row by row, below; then the
    reader's own one-leg routes and two-leg circuits, by profit an hour; `--auto-load` keeps only terminals UEX
    marks auto-loading, at both ends, and `--stations-only` leaves outposts out, plan T938 R-A; the
    ship's cargo from the game's `dashboard/reference/ships.json`, its drive's speed from the store's
    fitted drive and `guide/data/game/live/ship_components.json`, its start from the store, each
    unknown shown as `?` and never a default; `--no-start`, plan T943 R-T4, ranks with no known start: exit 2 with
    `--from`, the store's place not read, `start` null, no row counting a trip to its first terminal, `+start`
    and `to start` printed `?`, `From: ? (--no-start)`, and `--systems` all systems unless given);
    `market [--systems a,b|all] [--auto-load] [--stations-only] [--illegal] [--unconfirmed] [--min-change PCT]
    [--top N]` (below); `sell --hold NAME=SCU [--hold ...] [--ship SHIP] [--from PLACE | --no-start] [--systems a,b|all]
    [--auto-load] [--stations-only] [--illegal] [--unconfirmed] [--top N] [--no-cd | --cd-file FILE ...]` (below);
    `margins [--system S] [--sort scu|pct] [--top N] [--auto-load] [--stations-only] [--illegal] [--unconfirmed]
    [--any-stock] [--no-cd | --cd-file FILE ...]` (below); `list (places | commodities | ships)`; `status` (each
    cache file's age, each source's counts and left-out reasons, the names one source gives alone, the
    time model); `refresh [--full]`. Every command takes `--json` (one object, R-O4), `--offline` (no
    socket), `--refresh` (the three price files treated as expired), `--max-age-days N` (30),
    `--show-left-out`, `--cache DIR`, `--now ISO`, `--game-dir DIR`, `--store FILE`.
  - **Three sources**, each figure labeled with its source and age: `SCTT`, sc-trade.tools' open
    crowd-sourced listings (raw player reports, all pages) and its open lists of places, shops,
    commodities and ships (the largest box); `UEX`, UEX's open API (its price table, the commodities
    with the legality and volatility flags, the terminals with auto-load and the largest box); `CD`,
    SC CargoDeck's open `/api/reports` (fresh player reports; its players' names, `id`, `by`, `user`,
    are dropped as the answer is parsed and never cached or printed). A report that names a place and no
    shop (SCTT's, CD's) is filed at the place's shop UEX has that commodity and side at (the nearest UEX
    price when several do), and a one-segment SCTT place takes its system from the site's own place list.
    **The misread filter** (review T935's amendments): a price outside 0.5 to 1.5 x UEX's average for the
    commodity and side is left out (`band`), unless another report at the same terminal, from another
    source or from the same one 24 hours or more apart, agrees within 10 % (then it is kept, flagged
    `off average`); a price that is another report's price at the terminal with a digit read in front
    (45,600 beside 5,600), or above the band with the rest inside it, is left out first (`digit`); and as
    before a commodity UEX marks not traded (`not_traded`) and a whole box's price (`box_price`). **The
    figure** is the newest passing report that another source backs (UEX's own, or one of another source
    within 10 %; one source's reports never back each other; a CargoDeck scan at most 72 hours old, newer than
    every other source's report there and within 25 % of the newest of them, leads unbacked, flagged `one scan`:
    plan T938 R-X, the user's answer of 2026-12-17, and `status` counts them); when none is backed, the newest, flagged
    `unconfirmed`, and a newer report passed over shows in "other sources" as `SCTT 9,400? 5h`. **By the
    user's choice of Dec 16**, `routes` and `find` leave `unconfirmed` figures out by default and count
    them under the table ("N on unconfirmed prices (--unconfirmed)", "N unconfirmed prices left out
    (--unconfirmed)"); `--unconfirmed` lists them, flagged; `prices` always lists them with
    `[unconfirmed]`. Age never hides a figure (`stale` is a flag). A UEX sell row's demand of 0 is
    unknown (`room ?`). Times are local in the tables, UTC in `--json` and the cache.
  - **The cache** is `guide/data/ref/trade/` (git-ignored), nine files `{"_meta", "data"}` written
    through a temporary file and a rename: the listings expire after 60 minutes, UEX's prices after 15 and
    CargoDeck's reports after 5 (plan T938 R-H1, since 2026-12-17; until then 60 and 15; kept 30 days, merged), the
    six lists after 7 days. A tenth file, `cd_routes.json`, holds CargoDeck's route-finder answers (and an eleventh, `cd_prices.json`,
    `sell`'s `get_commodity_prices` answers, kept the same way and read back through `cargodeck.parse_saved_prices`): parsed rows
    only, newest first, at most 20 entries, none older than a day, each read back through the same check and
    cleaning as a fresh answer (`cargodeck.parse_saved`, review T942 F5): an entry that fails it is no saved
    answer, the result's `note` says so, and the next write leaves it out. A command first
    fetches what has expired (`sctrade/fetch.py`, the only module that imports a network module), unless
    `--offline`. The listings sync: a full fetch (every page, de-duplicated) with no cache, with
    `refresh --full`, every 7 days, when the server's total fell or ran ahead of the cache; else a short
    one (page 0, then every page since the last fetch's start minus 24 hours). About 77 requests and 90
    seconds for a full refresh, about 4 to 6 for a short one.
  - **Politeness, enforced in `fetch.py`:** only the ten URLs of its allowlist, each with its one method (host and
    exact path; query keys `page` and `submitedAtOrAfter` on the listings only; the tenth,
    `https://sccargodeck.com/mcp`, POST only, no query), refused before any socket; on the nine GETs exactly two headers, `User-Agent: Mozilla/5.0 (compatible; sc-trade-reader/1.0)` and `Accept:
    application/json`; no redirect followed, no cookie kept; one request at a time, 1.1 s at least
    between starts, 60 s timeout; 429, 5xx and network errors retried twice (15 s, 30 s, or a numeric
    `Retry-After` up to 120 s); never the same file again within 10 minutes of its last fetch (5 for `cd_reports.json`, R-H1), even with
    `--refresh` or `--full`; a `fetch.lock` younger than 5 minutes means another run is fetching, and
    this one answers from the cache. Each request is logged on stderr (local time, method, URL, status, bytes).
    **The one POST** (plan T938 R-K): `cargodeck.request_body` is its only builder, a JSON-RPC `tools/call` of
    `find_trade_routes` with eight checked arguments (`ship` or `scu`, `budget`, `system`, `auto_load_only`,
    `stations_only`, `include_illegal`, `sort_by`, `limit` 20); `margins` asks the same tool through a second
    builder, `cargodeck.margin_body` over `check_margin_args` (plan T998 M-T4): exactly `scu` 100 and `budget`
    `NO_BUDGET` (two constants), `system` or `from_system` and `to_system`, the three booleans, `sort_by`
    `margin_per_scu` or `roi`, `limit` 20, chosen by `cargodeck.body_for` by its sort (`check_args` is not
    widened); no `initialize`, no session, nothing of the user but a `--budget` they typed themselves. **The live balance never goes** (plan T1000 stage T1, the user's yes of Dec 18; CIG's licence section 5 keeps telemetry on the player's PC): SC Dashboard's trade desk passes the balance it read from the game's stream as `routes --local-budget N`, which caps the reader's own loads as `--budget` does, sends CargoDeck `NO_BUDGET` (the same body as with no budget), and cuts CargoDeck's rows to N on this PC (`cargodeck.apply_budget`, below). `--budget` and `--local-budget` are one or the other (exit 2 for both), and `--local-budget` below 1 exits 2;
    three headers (`User-Agent`, `Accept: application/json, text/event-stream`, `Content-Type:
    application/json`); 20 s timeout; at most two POSTs a command in all (`fetch.CD_MAX_POSTS`, review T942 F4,
    the lead's ruling): the ask and one retry, either 5 s after a network error or a 5xx (none on a 429) or by
    cargo size when CargoDeck does not know the ship, whichever comes first (a ship not known after the retry was
    spent fails with a note saying so); the same arguments never asked again within 5 minutes, whatever
    `--refresh` says; the answer checked before use (`cargodeck.parse_answer`: 1 MB at most, each string cleaned
    and cut to 60 characters, 20 rows, unknown keys and every `url` dropped, each number an int within
    `NUMBER_MAX` or a finite float and inside its field's `cargodeck.RANGES` (review T942 F2, F3: an int of 310
    digits once raised out of `routes`); a changed shape is `shape changed: <key>` and is not cached). The POST is
    stamped on the command's one clock (`fetch._ANCHOR`, review T942 F1): its log line, `asked_utc` and the
    5-minute window use the time the request started, not the command's start.
  - **Never, and why:** sc-trade.tools' route finder, best-buyer tool, itinerary, circuits, transaction
    lists and reports (`/api/tools/*`, the `transactions` and `reports` endpoints) need a token the site
    licenses; its free pages make one in the browser from a key in their script. The tool never calls
    them, never sends, makes or stores a token of any kind, never calls the site's server-time endpoint
    and never drives a browser at its pages (no headless Edge: that would be reading the licensed part
    by machine), and nothing of CargoDeck's but `/api/reports` and the `tools/call` of its two tools to `/mcp`. An open endpoint that answers
    400, 401 or 403 stops its source with `closed (R-P4)`: do not change the tool to get past it. The
    site's terms forbid republishing or reproducing its material, so no real copy of any source's data
    goes in a tracked file: `trade_fixture/`, the tests and every example in the docs use invented
    figures (real names of places, commodities and ships are facts of the game); real copies live only
    in the git-ignored cache.

## Exit codes, the time model, the tests

  - **Exit codes:** 0 answered from data within its expiry; 2 bad arguments, or a name that did not
    resolve (the candidates listed, never a pick), or `routes` without a known cargo size (`--scu`) or
    start (`--from`); 3 no usable data (a needed source has no cache and could not be fetched: the line
    names it, the URL and the reason, `network`, `HTTP <n>`, `closed (R-P4)`, `shape changed: <key>` or
    `another run is fetching`); 4 answered with a source that failed: an expired cache because a refresh
    failed (or `--offline`), or (`routes`) CargoDeck's route finder not answering; the first line `WARNING: <source> could not be refreshed (<reason>); its data is <age>
    old`. A failed answer never replaces a cache file (R-F7), and one source failing never stops the
    others.
  - **The time model is assumed:** a route's minutes are straight lines between the game's positions
    (`dashboard/reference/locations.json`), quantum at the drive's top speed, and fixed minutes per stop,
    jump and load (`TIME_MODEL`, printed by `status` and in `--json`, marked `[assumed]`), never timed in
    flight. Prices are players' reports, as old as the report: the kiosk has the last word on stock.
  - **Tests:** `python -B -m unittest discover -s tools -p "test_trade*.py"` (under 30 s): `test_trade_core.py`
    (stage A, on the invented `trade_fixture/`, whose `expected/` files are the commands' output byte for
    byte), `test_trade_routes.py` (stage B), `test_trade_fetch.py` (stage C: a fake opener records every
    request and answers from an invented server, with a fake sleep and clock; `socket.socket` and the real
    opener fail the test if reached), `test_trade_cd.py` (plan T938: the POST, its fence and answer check, the
    checked table, the wiring, the `status` line and R-H1's times, on the fixture and the invented answers in
    `trade_fixture/cd_mcp/`; review T942's fix round in `FixRoundT942` and `WiringT942`, each test failing on
    `facf269`; `test_trade_routes.py` runs `routes` with `--no-cd`, the reader's own tables). Plan T943's
    `market` is `test_trade_core.Market` (its `expected/market.json` and `market.txt` byte for byte) and
    `--no-start` `test_trade_routes.NoStart`; plan T964's `sell` is `test_trade_sell.py` (15 of 15 hand mutations caught,
    `.claude/scbot/notes/T966/mutate.py`); plan T998's `margins` is `test_trade_margins.py` (38 tests; 39 of 40 hand
    mutations caught, the one left equivalent: `.claude/scbot/notes/T1013/mutate.py`, and review T1016's five survivors, M2,
    M10, M12, M14 and M22, caught by `FixRoundT1016`, T1019); 19 of 19 hand mutations of their rules caught
    (`.claude/scbot/notes/T945/mutate.py`). No test opens a socket, reads `guide/data/` or depends on the PC's
    clock or zone. Run the whole set and a live `refresh --full` only while `Get-Process StarCitizen`
    finds nothing; single test classes at any time.
