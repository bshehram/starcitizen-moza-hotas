"""SC CargoDeck's route finder over its MCP endpoint (plan T938 section 4.6): the one request body the
reader may send (R-K2), the arguments it is made from (R-K3), the check of the answer (R-K6), the
cache entries (R-K7) and a saved answer read back (R-K8's `load_file`). Since plan T964 (H-T2) a second
tool, `PRICES_TOOL` (`get_commodity_prices`), for `trade.py sell`: its own arguments
(`check_price_args`: exactly `commodity`, `auto_load_only`, `limit`), its own answer check
(`parse_prices_answer`, `parse_saved_prices`, `load_prices_file`). `TOOLS` holds the two names, and no
other is ever built into a body.

This module builds and parses only. It imports no network module and sends nothing: the one POST
goes through `fetch.ask_cargodeck`, behind `fetch.py`'s allowlist (R-K1) and politeness (R-K4).

- `request_body(args) -> bytes` is the only builder of a route finder's body (`TOOL`), with
  exactly eight arguments (`ship` or `scu`, `budget`, `system`, `auto_load_only`, `stations_only`,
  `include_illegal`, `sort_by`, `limit`), each type-checked (`check_args`); anything else is a
  `ValueError`. `prices_body(args)` is the only builder of `PRICES_TOOL`'s, with exactly three (`check_price_args`): the commodity's name as the reader
  writes it, `auto_load_only` and `limit` 20; nothing of the user (no amount, price, ship, place or
  budget). `body_for(args, tool)` picks the builder; any other tool name is a `ValueError`. No `initialize`, no session id, no client name:
  nothing of the user, the PC or the repo.
- `margin_body(args)` (plan T998 M-T4, for `trade.py margins`) is the second builder of a route finder's
  body, for a ship-less margin ranking: exactly `scu` 100 and `budget` `NO_BUDGET` (two constants), then
  `system` or `from_system` and `to_system` (two different names of `SYSTEMS[1:]`), the three booleans,
  `sort_by` `margin_per_scu` or `roi` (`MARGIN_SORTS`), `limit` 20 (`check_margin_args`). `body_for` hands a
  `TOOL` ask to it when its `sort_by` is one of `MARGIN_SORTS`' (the only sorts `check_args` refuses), else
  to `request_body` as before; `check_args` itself is not widened. A saved entry's `args` are read back
  through the same two (`check_saved_args`).
- `args_for(ship, options)` makes the arguments from what `routes` knows: `ship` is
  `Dataset.ship(...)`'s dict, `options` the routes options (`budget`, `systems`, `sort`, `illegal`,
  and the flags `auto_load` and `stations_only`).
- `parse_answer(body, content_type)` checks an answer and keeps only the fields of R-K6, renamed as
  R-K7 writes them; it raises `Shape(key)` or `ToolError(text)`. Every string is cleaned (control
  characters and line breaks removed, cut to 60 characters), rows past the twentieth are dropped,
  and every other key (the answer's `url` fields among them) is left behind. Every number is an int
  within `NUMBER_MAX` or a finite float, and within its field's `RANGES` (review T942 F2, F3); one
  outside is `Shape` like a wrong type, never an exception of another kind. Nothing from an answer
  is used as a path, a URL or a command.
- `parse_saved(entry)` reads an entry of `fetch.CD_ROUTES` back through the same check (review T942 F5).
- `apply_budget(answer, budget, sort)` (plan T1000 T1) caps a parsed answer's rows to a budget kept on
  this PC (`trade.py routes --local-budget`, which SC Dashboard's trade desk passes the live balance as):
  the request then carries `NO_BUDGET`, and the budget is applied here, never sent.
"""
import json
import math
import re
import unicodedata
from pathlib import Path

TOOL = 'find_trade_routes'      # R-K2: the route finder
PRICES_TOOL = 'get_commodity_prices'   # plan T964 H-T2: a commodity's sell terminals, for `sell`
TOOLS = (TOOL, PRICES_TOOL)     # the only two tool names ever sent
PRICE_ORDER = ('commodity', 'auto_load_only', 'limit')   # H-T2: exactly these, in this order
LIMIT = 20                      # R-K2: always 20 rows asked
SYSTEMS = ('All', 'Stanton', 'Pyro', 'Nyx')
SORTS = {'hour': 'profit_per_hour', 'profit': 'profit_per_trip'}   # R-K3: --sort -> sort_by
# R-K3, no --budget given: find_trade_routes' own schema maximum for `budget` (500,000,000; its
# minimum is 1,000), read in its tools/list answer (plan T938, probe/02_tools_list.json). The plan's
# 1,000,000,000 is above it, so the server's schema would refuse it: the lead's call, 7:20 AM Dec 17.
# Still "no cap": above the cost of any load of 64 to 5,000 SCU. (CargoDeck's default is 1,000,000.)
NO_BUDGET = 500_000_000
BOOLS = ('auto_load_only', 'stations_only', 'include_illegal')
ORDER = ('ship', 'scu', 'budget', 'system') + BOOLS + ('sort_by', 'limit')   # the body's key order
MARGIN_SORTS = {'scu': 'margin_per_scu', 'pct': 'roi'}   # plan T998 M-T4: margins' --sort -> sort_by
MARGIN_SCU = 100                # M-T4: the load asked for, a constant (no ship)
MARGIN_ORDER = ('scu', 'budget', 'system', 'from_system', 'to_system') + BOOLS + ('sort_by', 'limit')
MARGIN_PAIR = ('from_system', 'to_system')
SHIP = re.compile(r'[\x20-\x7e]{1,60}\Z')   # R-K2: 1 to 60 printable ASCII characters
MAX_BODY = 1_000_000            # R-K6: an answer of at most 1 MB
MAX_ROWS = 20                   # R-K6: rows past the twentieth are dropped
TEXT_MAX = 60                   # R-K6: a string is cut to this
ERROR_MAX = 120                 # R-K6: a tool error's text is kept to this
KEEP_S = 24 * 3600              # R-K7: entries older than a day are dropped at each write
KEEP_ENTRIES = 20               # R-K7: at most this many entries
DROP_CATEGORIES = ('Cc', 'Cf', 'Cs', 'Zl', 'Zp')   # control, format, surrogate, line and paragraph separators
NUMBER_MAX = 10 ** 15           # review T942 F2: no int beyond this either way is a number here
# Review T942 F3: the bounds of each number of an answer's row (R-K6's key; the saved row's key is
# `SAVED_KEY`'s), both ends included. A figure outside its bounds is `shape changed: <key>`, as a wrong
# type is. Chosen wide: a price of 1,000,000 aUEC an SCU is far above any commodity's, 1,000,000 SCU far
# above any hull, a box of 1,000 SCU far above the largest (32), and a profit of 10,000,000,000 aUEC
# above what 1,000,000 SCU at 10,000 aUEC of margin could make; the bounds only keep nonsense such as
# 1e308 (a 600-character table line, review T942) out of the tables. A price and the load must also be
# above zero (R-K6).
RANGES = {'buyPriceAuec': (0, 1_000_000), 'sellPriceAuec': (0, 1_000_000), 'scu': (0, 1_000_000),
          'stockScu': (0, 10_000_000), 'demandScu': (0, 10_000_000), 'maxBoxScu': (0, 1_000),
          'distanceGm': (0, 1_000_000), 'estMinutes': (0, 100_000), 'feesAuec': (0, 10_000_000_000),
          'fuelAuec': (0, 10_000_000_000), 'netProfitAuec': (-10_000_000_000, 10_000_000_000),
          'profitPerHourAuec': (-100_000_000_000, 100_000_000_000)}
# H-T2: the bounds of `get_commodity_prices`' own numbers, chosen as `RANGES`' (its other numbers,
# `demandScu` and `maxBoxScu`, take `RANGES`' bounds).
PRICE_RANGES = {'priceAuec': (0, 1_000_000), 'avg30dAuec': (0, 1_000_000), 'totalSellTerminals': (0, 100_000)}
# R-K7: an answer's key -> the key a saved row has in `fetch.CD_ROUTES` (the keys not named are the same).
SAVED_KEY = {'buyPriceAuec': 'price', 'sellPriceAuec': 'price', 'stockScu': 'stock', 'demandScu': 'demand',
             'autoLoad': 'auto_load', 'maxBoxScu': 'max_box', 'jumpGateRequired': 'jump',
             'distanceGm': 'distance_gm', 'estMinutes': 'minutes', 'feesAuec': 'fees', 'fuelAuec': 'fuel',
             'netProfitAuec': 'net_profit', 'profitPerHourAuec': 'profit_per_hour'}
# H-T2: a `get_commodity_prices` row's keys -> the keys a saved row has in `fetch.CD_PRICES` (with `SAVED_KEY`'s).
PRICE_SAVED_KEY = {'priceAuec': 'price', 'avg30dAuec': 'avg_30d', 'updatedUtc': 'updated_utc'}


class Shape(ValueError):
    """The answer is not of the shape R-K6 expects; `key` names the first place that is not."""

    def __init__(self, key):
        super().__init__(key)
        self.key = key


class ToolError(ValueError):
    """The server answered with an error (`result.isError`, or a JSON-RPC `error`); `text` is cleaned."""

    def __init__(self, text):
        super().__init__(text)
        self.text = text


def clean(s, limit=TEXT_MAX):
    """A string with control characters and line breaks removed, trimmed, cut to `limit`."""
    s = ''.join(ch for ch in str(s) if unicodedata.category(ch) not in DROP_CATEGORIES)
    return s.strip()[:limit].strip()


def _number(v):
    """A JSON number this module can use: an int no larger than `NUMBER_MAX` either way, or a finite
    float. Never raises: an int of 310 digits or more made `math.isfinite` raise `OverflowError`
    (review T942 F2)."""
    if type(v) is int:
        return -NUMBER_MAX <= v <= NUMBER_MAX
    return type(v) is float and math.isfinite(v)


def _in_range(v, key):
    """`RANGES[key]`'s bounds hold for the number `v` (review T942 F3)."""
    lo, hi = RANGES[key] if key in RANGES else PRICE_RANGES[key]
    return lo <= v <= hi


def _positive(v):
    return _number(v) and v > 0


# --- the request (R-K2, R-K3) ----------------------------------------------------------------------

def check_args(args):
    """R-K2: the arguments as a new dict in the body's key order, or `ValueError` naming the fault."""
    if type(args) is not dict:
        raise ValueError(f'CargoDeck arguments must be a dict, not {type(args).__name__}')
    keys = set(args)
    if ('ship' in keys) == ('scu' in keys):
        raise ValueError('CargoDeck arguments need exactly one of "ship" and "scu"')
    want = {'ship' if 'ship' in keys else 'scu', 'budget', 'system', 'sort_by', 'limit', *BOOLS}
    if keys != want:
        raise ValueError(f'CargoDeck arguments must be exactly {sorted(want)}: '
                         f'not allowed {sorted(map(str, keys - want))}, missing {sorted(want - keys)}')
    if 'ship' in args and not (type(args['ship']) is str and SHIP.match(args['ship'])):
        raise ValueError('"ship" must be 1 to 60 printable ASCII characters')
    for k in ('scu', 'budget'):
        if k in args and not _positive(args[k]):
            raise ValueError(f'"{k}" must be a positive number')
    if type(args['system']) is not str or args['system'] not in SYSTEMS:
        raise ValueError(f'"system" must be one of {", ".join(SYSTEMS)}')
    for k in BOOLS:
        if type(args[k]) is not bool:
            raise ValueError(f'"{k}" must be true or false')
    if type(args['sort_by']) is not str or args['sort_by'] not in SORTS.values():
        raise ValueError(f'"sort_by" must be one of {", ".join(SORTS.values())}')
    if type(args['limit']) is not int or args['limit'] != LIMIT:
        raise ValueError(f'"limit" must be {LIMIT}')
    return {k: args[k] for k in ORDER if k in args}


def check_price_args(args):
    """H-T2: `get_commodity_prices`' arguments as a new dict in `PRICE_ORDER`, or `ValueError`: exactly
    `commodity` (1 to 60 printable ASCII characters), `auto_load_only` (true or false) and `limit` (20)."""
    if type(args) is not dict:
        raise ValueError(f'CargoDeck arguments must be a dict, not {type(args).__name__}')
    if set(args) != set(PRICE_ORDER):
        raise ValueError(f'CargoDeck price arguments must be exactly {sorted(PRICE_ORDER)}: '
                         f'not allowed {sorted(map(str, set(args) - set(PRICE_ORDER)))}, '
                         f'missing {sorted(set(PRICE_ORDER) - set(args))}')
    if not (type(args['commodity']) is str and SHIP.match(args['commodity'])):
        raise ValueError('"commodity" must be 1 to 60 printable ASCII characters')
    if type(args['auto_load_only']) is not bool:
        raise ValueError('"auto_load_only" must be true or false')
    if type(args['limit']) is not int or args['limit'] != LIMIT:
        raise ValueError(f'"limit" must be {LIMIT}')
    return {k: args[k] for k in PRICE_ORDER}


def price_args(name, auto_load):
    """H-T2: the arguments for the commodity `name` (the reader's own name of it), checked."""
    return check_price_args({'commodity': str(name), 'auto_load_only': bool(auto_load), 'limit': LIMIT})


def _body(tool, checked):
    body = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': tool, 'arguments': checked}}
    return json.dumps(body, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def request_body(args):
    """R-K2: the route finder's body (`TOOL`), as bytes (compact ASCII JSON)."""
    return _body(TOOL, check_args(args))


def prices_body(args):
    """H-T2: `PRICES_TOOL`'s body, as bytes (compact ASCII JSON): exactly `check_price_args`' three."""
    return _body(PRICES_TOOL, check_price_args(args))


BUILDERS = {TOOL: request_body, PRICES_TOOL: prices_body}   # the two tools and their one builder each


def check_margin_args(args):
    """Plan T998 M-T4: `margins`' arguments for `TOOL` as a new dict in `MARGIN_ORDER`, or `ValueError`:
    exactly `scu` (the int `MARGIN_SCU`), `budget` (the int `NO_BUDGET`), then either `system` (one of
    `SYSTEMS`) or `from_system` and `to_system` (two different names of `SYSTEMS[1:]`), the three
    booleans of `BOOLS`, `sort_by` (one of `MARGIN_SORTS`' values) and `limit` (the int 20). Nothing of the
    user can be in it: no ship, place, budget or commodity."""
    if type(args) is not dict:
        raise ValueError(f'CargoDeck arguments must be a dict, not {type(args).__name__}')
    keys = set(args)
    base = {'scu', 'budget', 'sort_by', 'limit', *BOOLS}
    if keys not in (base | {'system'}, base | set(MARGIN_PAIR)):
        raise ValueError(f'CargoDeck margin arguments must be exactly {sorted(base)} and either "system" or '
                         f'"from_system" and "to_system": got {sorted(map(str, keys))}')
    if type(args['scu']) is not int or args['scu'] != MARGIN_SCU:
        raise ValueError(f'"scu" must be {MARGIN_SCU}')
    if type(args['budget']) is not int or args['budget'] != NO_BUDGET:
        raise ValueError(f'"budget" must be {NO_BUDGET}')
    if 'system' in keys:
        if type(args['system']) is not str or args['system'] not in SYSTEMS:
            raise ValueError(f'"system" must be one of {", ".join(SYSTEMS)}')
    else:
        for k in MARGIN_PAIR:
            if type(args[k]) is not str or args[k] not in SYSTEMS[1:]:
                raise ValueError(f'"{k}" must be one of {", ".join(SYSTEMS[1:])}')
        if args['from_system'] == args['to_system']:
            raise ValueError('"from_system" and "to_system" must be two different systems')
    for k in BOOLS:
        if type(args[k]) is not bool:
            raise ValueError(f'"{k}" must be true or false')
    if type(args['sort_by']) is not str or args['sort_by'] not in MARGIN_SORTS.values():
        raise ValueError(f'"sort_by" must be one of {", ".join(MARGIN_SORTS.values())}')
    if type(args['limit']) is not int or args['limit'] != LIMIT:
        raise ValueError(f'"limit" must be {LIMIT}')
    return {k: args[k] for k in MARGIN_ORDER if k in args}


def margin_args(sort, auto_load, stations_only, illegal, system=None, pair=None):
    """M-T4: the checked arguments of one margins ask: `system` (one of `SYSTEMS`) or `pair` (from, to)."""
    where = {'system': system} if pair is None else dict(zip(MARGIN_PAIR, pair))
    return check_margin_args({'scu': MARGIN_SCU, 'budget': NO_BUDGET, **where, 'auto_load_only': bool(auto_load),
                              'stations_only': bool(stations_only), 'include_illegal': bool(illegal),
                              'sort_by': MARGIN_SORTS.get(sort), 'limit': LIMIT})


def margin_body(args):
    """M-T4: a margins ask's body (`TOOL`), as bytes (compact ASCII JSON): exactly `check_margin_args`'."""
    return _body(TOOL, check_margin_args(args))


def is_margin_args(args):
    """True when `args` ask for a margin sort (the only sorts `check_args` refuses): `margin_body`'s."""
    return type(args) is dict and type(args.get('sort_by')) is str and args['sort_by'] in MARGIN_SORTS.values()


def check_saved_args(args):
    """A saved route-finder entry's `args`: `check_margin_args` for a margin sort, else `check_args`."""
    return check_margin_args(args) if is_margin_args(args) else check_args(args)


def body_for(args, tool=TOOL):
    """The body for `tool`, by its builder; `ValueError` for a tool not in `TOOLS`. A `TOOL` ask with a
    margin sort goes to `margin_body` (plan T998 M-T4), any other to `request_body`."""
    if tool not in BUILDERS:
        raise ValueError(f'not a CargoDeck tool this reader calls: {tool!r}')
    if tool == TOOL and is_margin_args(args):
        return margin_body(args)
    return BUILDERS[tool](args)


def is_request_body(body):
    """True only when `body` is byte for byte what `request_body` builds from its own tool name and
    arguments: the real opener's last check before a POST leaves (R-K2, H-T2)."""
    try:
        params = json.loads(bytes(body).decode('ascii'))['params']
        return body_for(params['arguments'], params['name']) == bytes(body)
    except (TypeError, ValueError, KeyError, AttributeError, UnicodeDecodeError, RecursionError):
        return False


def ship_name(name):
    """R-K3: the ship's name without its maker's first word ("Drake Golem OX" -> "Golem OX"); a
    one-word name is kept."""
    words = str(name or '').split()
    return ' '.join(words[1:] if len(words) > 1 else words)


def args_for(ship, options):
    """R-K3: the arguments for `ship` (`Dataset.ship(...)`'s dict) and the routes `options`; checked
    (`check_args`). `scu` replaces `ship` when the cargo size came from `--scu`; `system` is the one
    chosen system, else `All`; `--from` is not sent (CargoDeck's `from_station` is the buy terminal)."""
    options = options or {}
    systems = [str(s) for s in (options.get('systems') or [])]
    if len(systems) == 1:
        by_lower = {s.lower(): s for s in SYSTEMS if s != 'All'}
        if systems[0].lower() not in by_lower:
            raise ValueError(f'CargoDeck knows no system {systems[0]!r} (it knows {", ".join(SYSTEMS[1:])})')
        system = by_lower[systems[0].lower()]
    else:
        system = 'All'
    first = ({'scu': ship.get('cargo_scu')} if ship.get('cargo_how') == '--scu'
             else {'ship': ship_name(ship.get('name'))})
    budget = options.get('budget')
    return check_args({**first, 'budget': NO_BUDGET if budget is None else budget, 'system': system,
                       'auto_load_only': bool(options.get('auto_load')),
                       'stations_only': bool(options.get('stations_only')),
                       'include_illegal': bool(options.get('illegal')),
                       'sort_by': SORTS.get(options.get('sort') or 'hour', 'profit_per_hour'), 'limit': LIMIT})


def by_cargo(args, scu):
    """R-K3's retry: the same arguments with `scu` in place of `ship`."""
    out = {k: v for k, v in args.items() if k != 'ship'}
    out['scu'] = scu
    return check_args(out)


# --- a budget applied on this PC (plan T1000 stage T1) ---------------------------------------------

def apply_budget(answer, budget, sort='hour'):
    """Plan T1000 T1 (the user's yes to its Q4, Dec 18; CIG's licence section 5: telemetry stays on the
    player's PC): R-K8's `answer` with `budget` applied here. The budget never went out: CargoDeck was asked
    with no cap (`NO_BUDGET`), so its rows are its best for any budget, and this caps them.

    - Each row's load is cut to what the budget buys at the row's buy price, `floor(budget / price)` SCU,
      the rule `routes.py` uses for the reader's own legs; a row the budget cannot buy one SCU of is left
      out and counted (`left_out`).
    - A row the cut changed gets its net profit and profit an hour worked out again from CargoDeck's own
      figures: each SCU not bought takes its margin (sell price less buy price) out of CargoDeck's net and
      gives back its share of the fees, which are taken to go with the load (plan T938 G2: they fit 60 aUEC
      an SCU plus 100 a box of 16 [inferred]); the fuel, a trip's cost, stays whole. Profit an hour is that
      net over CargoDeck's minutes (G2's formula); the minutes are CargoDeck's, for its own load [verify:
      whether a smaller load moves them]. Such a row keeps CargoDeck's own figures under `capped`
      ({"scu", "fees", "net_profit", "profit_per_hour"}); a row the budget covers is as given, `capped`
      None. Every row gets `cd_rank`, its place in CargoDeck's answer (1 for the first).
    - When a row was cut, the rows are ranked again by `sort` ("hour": profit an hour, a row with none
      last; "profit": net profit), ties in CargoDeck's order; else CargoDeck's order stands.
    - The answer gets `local_budget`: {"budget", "capped", "left_out"} (the counts are of every row of the
      answer, before `cdcheck` leaves out the rows outside the chosen systems).

    An answer with no `routes` list (not answered) gets `local_budget` with both counts 0. `budget` None
    gives the answer back unchanged. Pure: the answer given is not changed, and nothing here is sent or
    cached (`fetch.ask_cargodeck` cached the answer as CargoDeck gave it)."""
    if budget is None:
        return answer
    out = dict(answer)
    rows = answer.get('routes') if isinstance(answer.get('routes'), list) else None
    kept, capped, left = [], 0, 0
    for i, r in enumerate(rows or []):
        price, scu = r['from']['price'], r['scu']
        load = min(scu, math.floor(budget / price))
        if load < 1:
            left += 1
            continue
        row = dict(r, cd_rank=i + 1, capped=None)
        if load < scu:
            capped += 1
            gone = scu - load
            net = r['net_profit'] - gone * (r['to']['price'] - price)
            if r['fees'] is not None:
                net += r['fees'] * gone / scu
            minutes = r['minutes']
            row.update(scu=load, net_profit=round(net),
                       fees=None if r['fees'] is None else round(r['fees'] * load / scu),
                       profit_per_hour=round(net * 60 / minutes) if minutes else None,
                       capped={k: r[k] for k in ('scu', 'fees', 'net_profit', 'profit_per_hour')})
        kept.append(row)
    if capped:
        if sort == 'profit':
            kept.sort(key=lambda x: -x['net_profit'])
        else:
            kept.sort(key=lambda x: (1, 0) if x['profit_per_hour'] is None else (0, -x['profit_per_hour']))
    if rows is not None:
        out['routes'] = kept
    out['local_budget'] = {'budget': budget, 'capped': capped, 'left_out': left}
    return out


def args_key(args):
    """R-K7: an entry is found by its `args`, compared as JSON with sorted keys."""
    return json.dumps(args, sort_keys=True, separators=(',', ':'))


# --- the answer (R-K6) -----------------------------------------------------------------------------

def _no_constant(name):
    raise ValueError(f'not JSON: {name}')


def _json(text):
    return json.loads(text, parse_constant=_no_constant)


def _event_stream(text):
    """R-K6: the JSON-RPC message of the first `data:` event whose `id` is 1."""
    for block in re.split(r'\r\n\r\n|\n\n|\r\r', text):
        data = [line[5:].removeprefix(' ') for line in re.split(r'\r\n|\n|\r', block) if line.startswith('data:')]
        if not data:
            continue
        try:
            msg = _json('\n'.join(data))
        except (ValueError, RecursionError):
            continue
        if type(msg) is dict and type(msg.get('id')) is int and msg['id'] == 1:
            return msg
    raise Shape('[event-stream]')


def envelope_of(body, content_type):
    """The JSON-RPC envelope from an answer's bytes: at most 1 MB, JSON or an event stream."""
    if not isinstance(body, (bytes, bytearray)) or len(body) > MAX_BODY:
        raise Shape('[size]')
    try:
        text = bytes(body).decode('utf-8')
    except UnicodeDecodeError:
        raise Shape('[utf-8]')
    if str(content_type or '').split(';')[0].strip().lower() == 'text/event-stream':
        return _event_stream(text)
    try:
        return _json(text)
    except (ValueError, RecursionError):
        raise Shape('[json]')


def _tool_text(text):
    try:
        obj = _json(text)
    except (ValueError, RecursionError):
        obj = None
    if type(obj) is dict and type(obj.get('error')) is str:
        text = obj['error']
    return clean(text, ERROR_MAX)


def inner_of(envelope):
    """The tool's own object from a JSON-RPC envelope; `ToolError` for an error answer."""
    if type(envelope) is not dict:
        raise Shape('[json]')
    if 'error' in envelope and 'result' not in envelope:   # a JSON-RPC error (an unknown tool, bad params)
        err = envelope['error']
        msg = err.get('message') if type(err) is dict else err
        code = err.get('code') if type(err) is dict else None
        raise ToolError(clean(f'{code} {msg}' if _number(code) else str(msg), ERROR_MAX))
    result = envelope.get('result')
    if type(result) is not dict:
        raise Shape('result')
    content = result.get('content')
    if type(content) is not list or not content or type(content[0]) is not dict:
        raise Shape('result.content')
    if content[0].get('type') != 'text':
        raise Shape('result.content[0].type')
    text = content[0].get('text')
    if type(text) is not str:
        raise Shape('result.content[0].text')
    if result.get('isError') is True:
        raise ToolError(_tool_text(text))
    try:
        return _json(text)
    except (ValueError, RecursionError):
        raise Shape('result.content[0].text')


def _req_text(obj, key, where):
    v = obj.get(key)
    if type(v) is not str or not clean(v):
        raise Shape(f'{where}.{key}')
    return clean(v)


def _name(key, saved):
    """The key of a field in an answer's row (R-K6), or in a saved row (R-K7) when `saved`."""
    return SAVED_KEY.get(key) or PRICE_SAVED_KEY.get(key, key) if saved else key


def _opt(obj, key, where, kind, saved=False):
    """An optional field: None when absent or null (never a default); a wrong type, or a number outside
    `RANGES`, is a shape fault."""
    name = _name(key, saved)
    v = obj.get(name)
    if v is None:
        return None
    if not {'bool': type(v) is bool, 'num': _number(v), 'text': type(v) is str}[kind] or (
            kind == 'num' and not _in_range(v, key)):
        raise Shape(f'{where}.{name}')
    return (clean(v) or None) if kind == 'text' else v


def _req_num(obj, key, where, saved, positive):
    """A field that must be a number inside `RANGES` (and above zero when `positive`)."""
    name = _name(key, saved)
    v = obj.get(name)
    if not (_positive(v) if positive else _number(v)) or not _in_range(v, key):
        raise Shape(f'{where}.{name}')
    return v


def _row(r, i, saved=False):
    """One row of an answer (R-K6's keys), or of a saved entry (R-K7's keys, `saved`), checked and cleaned
    the same way; R-K7's row, or `Shape` naming the first field that does not hold."""
    at = f'routes[{i}]'
    if type(r) is not dict:
        raise Shape(at)
    ends = {}
    for side, price, room in (('from', 'buyPriceAuec', 'stockScu'), ('to', 'sellPriceAuec', 'demandScu')):
        e, w = r.get(side), f'{at}.{side}'
        if type(e) is not dict:
            raise Shape(w)
        out = {'station': _req_text(e, 'station', w), 'system': _req_text(e, 'system', w)}
        out['price'] = _req_num(e, price, w, saved, positive=True)
        out['stock' if side == 'from' else 'demand'] = _opt(e, room, w, 'num', saved)
        out['auto_load'] = _opt(e, 'autoLoad', w, 'bool', saved)
        out['source'] = _opt(e, 'source', w, 'text', saved)
        ends[side] = out
    commodity = _req_text(r, 'commodity', at)
    scu = _req_num(r, 'scu', at, saved, positive=True)
    net = _req_num(r, 'netProfitAuec', at, saved, positive=False)
    return {'commodity': commodity, 'illegal': _opt(r, 'illegal', at, 'bool', saved),
            'from': ends['from'], 'to': ends['to'], 'scu': scu,
            'max_box': _opt(r, 'maxBoxScu', at, 'num', saved), 'jump': _opt(r, 'jumpGateRequired', at, 'bool', saved),
            'distance_gm': _opt(r, 'distanceGm', at, 'num', saved), 'minutes': _opt(r, 'estMinutes', at, 'num', saved),
            'fees': _opt(r, 'feesAuec', at, 'num', saved), 'fuel': _opt(r, 'fuelAuec', at, 'num', saved),
            'net_profit': net, 'profit_per_hour': _opt(r, 'profitPerHourAuec', at, 'num', saved)}


def parse_inner(inner):
    """R-K6 on the tool's own object: {"patch", "updated_utc", "routes"} with the rows of R-K7."""
    if type(inner) is not dict:
        raise Shape('[inner]')
    if type(inner.get('routes')) is not list:
        raise Shape('routes')
    for k in ('patch', 'updatedUtc'):
        if type(inner.get(k)) is not str:
            raise Shape(k)
    rows = [_row(r, i) for i, r in enumerate(inner['routes'][:MAX_ROWS])]
    return {'patch': clean(inner['patch']), 'updated_utc': clean(inner['updatedUtc']), 'routes': rows}


def parse_answer(body, content_type):
    """R-K6: an answer's bytes and content type -> {"patch", "updated_utc", "routes"}; raises `Shape`
    or `ToolError`."""
    return parse_inner(inner_of(envelope_of(body, content_type)))


def parse_saved(entry):
    """R-K7's entry as read back from `fetch.CD_ROUTES`, through the same check and cleaning as a fresh
    answer (review T942 F5: the file can be edited by hand, or written by another version): a new entry
    with `args` (and `asked_as`, when there) passed through `check_args` (a margins entry's `args` through
    `check_margin_args`: `check_saved_args`, plan T998 M-T4), `patch` and `updated_utc`
    cleaned, and each row through `_row` with R-K7's keys; else `Shape` naming the first fault, its key
    as the entry spells it. `asked_utc` is left to the caller, which reads times."""
    if type(entry) is not dict:
        raise Shape('[entry]')
    out = {}
    for k in ('args', 'asked_as'):
        if k == 'asked_as' and k not in entry:
            continue
        try:
            out[k] = check_saved_args(entry.get(k)) if k == 'args' else check_args(entry.get(k))
        except ValueError:
            raise Shape(k)
    for k in ('patch', 'updated_utc'):
        if type(entry.get(k)) is not str:
            raise Shape(k)
        out[k] = clean(entry[k])
    if type(entry.get('routes')) is not list:
        raise Shape('routes')
    out['routes'] = [_row(r, i, saved=True) for i, r in enumerate(entry['routes'][:MAX_ROWS])]
    out['asked_utc'] = entry.get('asked_utc')
    return out


def result(state, reason=None, *, asked_utc=None, age_min=None, args=None, parsed=None, note=None):
    """R-K8's dict: state, reason, asked_utc, age_min, patch, updated_utc, args, routes, note."""
    parsed = parsed or {}
    return {'state': state, 'reason': reason, 'asked_utc': asked_utc, 'age_min': age_min,
            'patch': parsed.get('patch'), 'updated_utc': parsed.get('updated_utc'), 'args': args,
            'routes': list(parsed.get('routes') or []), 'note': note}


def load_file(path):
    """R-K8: a saved answer (the JSON-RPC envelope, or the tool's inner object) as R-K8's dict with
    `state` `file`, or `failed` with the reason. Reads one file; sends nothing."""
    try:
        body = Path(path).read_bytes()
    except OSError as e:
        return result('failed', f'file: {type(e).__name__}')
    try:
        obj = envelope_of(body, 'application/json')
        inner = obj if type(obj) is dict and 'routes' in obj and 'result' not in obj else inner_of(obj)
        parsed = parse_inner(inner)
    except ToolError as e:
        return result('failed', f'tool error: {e.text}')
    except Shape as e:
        return result('failed', f'shape changed: {e.key}')
    return result('file', parsed=parsed, note=f'from the file {clean(Path(path).name)}')


# --- get_commodity_prices (plan T964 H-T2, H-T3) ---------------------------------------------------

def _price_row(r, i, saved=False):
    """One row of `highestSellTerminals` (the answer's keys), or of a saved entry (the saved keys,
    `saved`), checked and cleaned as `_row` does: {"station", "system", "price", "avg_30d", "demand",
    "max_box", "auto_load", "source", "updated_utc"}; `Shape` naming the first field that does not hold.
    `location` and `stationUrl` are left behind; nothing in a row names a player."""
    at = f'highestSellTerminals[{i}]'
    if type(r) is not dict:
        raise Shape(at)
    return {'station': _req_text(r, 'station', at), 'system': _req_text(r, 'system', at),
            'price': _req_num(r, 'priceAuec', at, saved, positive=True),
            'avg_30d': _opt(r, 'avg30dAuec', at, 'num', saved), 'demand': _opt(r, 'demandScu', at, 'num', saved),
            'max_box': _opt(r, 'maxBoxScu', at, 'num', saved), 'auto_load': _opt(r, 'autoLoad', at, 'bool', saved),
            'source': _opt(r, 'source', at, 'text', saved), 'updated_utc': _opt(r, 'updatedUtc', at, 'text', saved)}


def parse_prices_inner(inner):
    """H-T2 on the tool's own object: {"commodity", "patch", "total", "rows"} (rows in CargoDeck's order,
    at most `MAX_ROWS`); `Shape` for anything else. `patch` and `total` may be None."""
    if type(inner) is not dict:
        raise Shape('[inner]')
    if type(inner.get('highestSellTerminals')) is not list:
        raise Shape('highestSellTerminals')
    if type(inner.get('commodity')) is not str or not clean(inner['commodity']):
        raise Shape('commodity')
    patch = inner.get('patch')
    if patch is not None and type(patch) is not str:
        raise Shape('patch')
    total = inner.get('totalSellTerminals')
    if total is not None and not (type(total) is int and _number(total) and _in_range(total, 'totalSellTerminals')):
        raise Shape('totalSellTerminals')
    rows = [_price_row(r, i) for i, r in enumerate(inner['highestSellTerminals'][:MAX_ROWS])]
    return {'commodity': clean(inner['commodity']), 'patch': clean(patch) if patch else None, 'total': total,
            'rows': rows}


def parse_prices_answer(body, content_type):
    """H-T2: an answer's bytes -> `parse_prices_inner`'s dict; raises `Shape` or `ToolError`."""
    return parse_prices_inner(inner_of(envelope_of(body, content_type)))


def parse_saved_prices(entry):
    """An entry of `fetch.CD_PRICES` read back through the same check and cleaning as a fresh answer:
    `args` through `check_price_args`, `commodity` and `patch` cleaned, `total` checked, each row through
    `_price_row` with the saved keys; `asked_utc` left to the caller; else `Shape`."""
    if type(entry) is not dict:
        raise Shape('[entry]')
    try:
        args = check_price_args(entry.get('args'))
    except ValueError:
        raise Shape('args')
    if type(entry.get('rows')) is not list:
        raise Shape('rows')
    inner = {'commodity': entry.get('commodity'), 'patch': entry.get('patch'),
             'totalSellTerminals': entry.get('total'), 'highestSellTerminals': []}
    out = parse_prices_inner(inner)
    out['rows'] = [_price_row(r, i, saved=True) for i, r in enumerate(entry['rows'][:MAX_ROWS])]
    out['args'], out['asked_utc'] = args, entry.get('asked_utc')
    return out


def prices_result(state, reason=None, *, asked_utc=None, age_min=None, args=None, parsed=None, note=None):
    """The answer for one commodity, as `result` is for routes: state (`ok`, `cached`, `file`, `failed`,
    `skipped`, `off`), reason, asked_utc, age_min, commodity, patch, total, args, rows, note."""
    parsed = parsed or {}
    return {'state': state, 'reason': reason, 'asked_utc': asked_utc, 'age_min': age_min,
            'commodity': parsed.get('commodity'), 'patch': parsed.get('patch'), 'total': parsed.get('total'),
            'args': args, 'rows': list(parsed.get('rows') or []), 'note': note}


def load_prices_file(path):
    """A saved `get_commodity_prices` answer (the JSON-RPC envelope, or the tool's inner object) as
    `prices_result` with state `file`, or `failed` with the reason. Reads one file; sends nothing."""
    try:
        body = Path(path).read_bytes()
    except OSError as e:
        return prices_result('failed', f'file: {type(e).__name__}')
    try:
        obj = envelope_of(body, 'application/json')
        inner = obj if type(obj) is dict and 'highestSellTerminals' in obj and 'result' not in obj else inner_of(obj)
        parsed = parse_prices_inner(inner)
    except ToolError as e:
        return prices_result('failed', f'tool error: {e.text}')
    except Shape as e:
        return prices_result('failed', f'shape changed: {e.key}')
    return prices_result('file', parsed=parsed, note=f'from the file {clean(Path(path).name)}')
