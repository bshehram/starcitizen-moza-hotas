"""SC CargoDeck's route finder over its MCP endpoint (plan T938 section 4.6): the one request body the
reader may send (R-K2), the arguments it is made from (R-K3), the check of the answer (R-K6), the
cache entries (R-K7) and a saved answer read back (R-K8's `load_file`).

This module builds and parses only. It imports no network module and sends nothing: the one POST
goes through `fetch.ask_cargodeck`, behind `fetch.py`'s allowlist (R-K1) and politeness (R-K4).

- `request_body(args) -> bytes` is the only builder of a body. It calls one tool, `TOOL`, with
  exactly eight arguments (`ship` or `scu`, `budget`, `system`, `auto_load_only`, `stations_only`,
  `include_illegal`, `sort_by`, `limit`), each type-checked (`check_args`); anything else is a
  `ValueError`. No `initialize`, no session id, no client name: nothing of the user, the PC or the repo.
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
"""
import json
import math
import re
import unicodedata
from pathlib import Path

TOOL = 'find_trade_routes'      # R-K2: the one tool ever called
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
# R-K7: an answer's key -> the key a saved row has in `fetch.CD_ROUTES` (the keys not named are the same).
SAVED_KEY = {'buyPriceAuec': 'price', 'sellPriceAuec': 'price', 'stockScu': 'stock', 'demandScu': 'demand',
             'autoLoad': 'auto_load', 'maxBoxScu': 'max_box', 'jumpGateRequired': 'jump',
             'distanceGm': 'distance_gm', 'estMinutes': 'minutes', 'feesAuec': 'fees', 'fuelAuec': 'fuel',
             'netProfitAuec': 'net_profit', 'profitPerHourAuec': 'profit_per_hour'}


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
    lo, hi = RANGES[key]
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


def request_body(args):
    """R-K2: the one body the package can send, as bytes (compact ASCII JSON)."""
    body = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': TOOL, 'arguments': check_args(args)}}
    return json.dumps(body, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def is_request_body(body):
    """True only when `body` is byte for byte what `request_body` builds from its own arguments: the
    real opener's last check before a POST leaves (R-K2)."""
    try:
        return request_body(json.loads(bytes(body).decode('ascii'))['params']['arguments']) == bytes(body)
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
    return SAVED_KEY.get(key, key) if saved else key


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
    with `args` (and `asked_as`, when there) passed through `check_args`, `patch` and `updated_utc`
    cleaned, and each row through `_row` with R-K7's keys; else `Shape` naming the first fault, its key
    as the entry spells it. `asked_utc` is left to the caller, which reads times."""
    if type(entry) is not dict:
        raise Shape('[entry]')
    out = {}
    for k in ('args', 'asked_as'):
        if k == 'asked_as' and k not in entry:
            continue
        try:
            out[k] = check_args(entry.get(k))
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
