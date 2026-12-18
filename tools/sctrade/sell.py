"""Where a load sells (plan T964 sections 4 and 13, H-T1 to H-T9): `trade.py sell`.

`build(ds, holds, ship, start, options, answers) -> dict` is the seam with `trade.py`. `holds` is a list
of (commodity key, SCU); `ship` is `Dataset.ship(...)`'s dict or None (`--ship` is optional, plan 13.4);
`start` is {"place", "name", "how"} or None; `options` is {"systems" (system names), "auto_load",
"stations_only", "illegal", "unconfirmed", "top"}; `answers` maps a commodity key to the answer for it
(`cargodeck.prices_result`'s dict: `fetch.ask_prices`, `cargodeck.load_prices_file`, or one with state
`off` for `--no-cd`). The result is the `--json` object of H-T5 without `generated_utc`, `sources`,
`warnings` and `time_model`, which `trade.py` sets.

Per hold (H-T3 to H-T5, H-T8):
- **CargoDeck's rows** (`cargodeck.rows`), in CargoDeck's order, `rank` their place in its answer; none is
  moved or hidden for its verdict. A row is left out only by these, counted in `cargodeck.left_out`
  under the first that applies: outside `options["systems"]` (`outside_systems`); a terminal the reader
  cannot match (`unknown_place`: the reader cannot show it is a station, plan D6); the commodity illegal
  or of unknown legality without `illegal` (`illegal`, `unknown_legality`, by `routes.legality`); with
  `auto_load`, a matched terminal UEX does not mark auto-loading (`manual_load`, `routes.auto_load_end`);
  with `stations_only`, one at a place that does not dock like a station (`not_station`,
  `routes.station_end`). `top` cuts what is left.
- **The match and the verdict** are `cdcheck`'s rule for a route's sell end: the terminal by
  `cdcheck.end_of`; the verdict the first of `unknown` (no figure of ours there), `differs` (ours not
  within 2 %), `unconfirmed`, `no stock` (the buyer full, level 7), `ok`.
- **Origins** (H-T8): the independent origins with a passing report for that terminal, commodity and
  side, within `model.AGREE` (10 %) of the row's price and inside the age limit: `UEX`, `SCTT`, `scan`
  (CargoDeck's player scans, `CD` in the reader's data). CargoDeck's row adds its own stated source:
  "Player Scan" is `scan`, **"UEX" is `UEX` and adds nothing beside UEX's own report** (P15). One origin
  gives the note `one source` (and `one scan` when that origin is a scan). `age_h` is the age of the
  newest report among them (CargoDeck's `updatedUtc` counts as one).
- **Stock** (H-T9, plan D18): `stock` is the stock level the terminal had when the price was read, from
  **the newest report that states one among the reports `origins` counted for the row** (the same
  terminal, commodity and side, within `AGREE` of the row's price, inside the age limit): the smallest
  `age_h`, on a tie the origin order `UEX`, `SCTT`, `scan`. A newer counted report with no level does
  not hide an older counted one with a level. `{"level": 1 to 7, "name": sources.LEVEL_NAMES[level],
  "src": the origin as `origins` spells it, "age_h": that report's age, rounded as the row's}`. Only a
  whole number 1 to 7 is a level (UEX's `status_sell`, sc-trade.tools' saturation, a CargoDeck scan's
  `status`); 0, 8, a float, a string or a bool is none. **None when no counted report states a level:**
  never a default, never a level from a report at another price or terminal. CargoDeck's own
  `get_commodity_prices` row states no level, so it never supplies one. The key stands on every row,
  after `origins`. It is handed on only: no rank, verdict, note, `origins`, `age_h` or `best_*` reads it.
- `best_confirmed`: the rank of the first shown row with verdict `ok` and two origins or more;
  `best_single`: the first shown row with verdict `ok`. Both None with none.
- **The reader's own rows** (`rows`, plan 4.1 step 3): its sell figures for the commodity in the chosen
  systems that pass the same filters (and `routes.confirmed_ok`: an `unconfirmed` figure only with
  `unconfirmed`), counted in the hold's `left_out`; highest price first, a shorter trip first among
  equal prices, then the name; at most `top`.
- **Every row**: `demand` null for a demand of 0 or none (unknown, as UEX's); `takes` the smaller of the
  hold's SCU and a known demand; `fetch` = `takes` x `price`, by the listed price (the kiosk has the
  last word); `minutes` the reader's estimate from the start to the terminal (`routes.Geo`) plus its
  unloading there (`routes.handle_min`: `AUTOLOAD_MIN` at an auto-load terminal), `jumps` the jump
  points on the way; both null with no start, and `minutes` null with no ship (no drive speed known).

No fee and no fuel is counted: `fetch` is before the kiosk's auto-loading fees, charged on the buy and
on the sale [told, the user, Dec 17], which `get_commodity_prices` does not state; no fee rate is assumed.
Reads only; sends nothing.
"""
import math
import re

from . import cache, cdcheck, routes
from .model import AGREE, age_mark, agree
from .names import norm
from .render import age_text, money
from .sources import LEVEL_NAMES

MAX_HOLDS = 3                   # H-T1, plan D7
SCU_MAX = 100_000               # H-T1
SCU_TEXT = re.compile(r'\d{1,6}(\.\d{1,2})?\Z')   # H-T1: at most two decimals
TOP = 6                         # plan D7: rows kept a commodity
ORIGIN_OF = {'UEX': 'UEX', 'SCTT': 'SCTT', 'CD': 'scan'}   # H-T8: a report's source -> its origin
ORIGIN_ORDER = ('UEX', 'SCTT', 'scan')
CD_SOURCE = {'uex': 'UEX', 'playerscan': 'scan'}   # H-T8: CargoDeck's stated source -> its origin
NOTES = ('one source', 'one scan', 'stale', 'sources differ', 'auto-load ? (UEX: no)', 'legality ?',
         'load > demand')
CD_LEFT = ('outside_systems', 'unknown_place', 'illegal', 'unknown_legality', 'manual_load', 'not_station')
OWN_LEFT = ('illegal', 'unknown_legality', 'unconfirmed', 'manual_load', 'not_station')
ANSWERED = ('ok', 'cached', 'file')


def parse_hold(text):
    """H-T1: `NAME=SCU` -> (name, SCU as a float); `ValueError` with one line of reason."""
    name, eq, scu = str(text).rpartition('=')
    name = name.strip()
    if not eq or not name:
        raise ValueError(f'--hold must be NAME=SCU: {text}')
    scu = scu.strip().replace(',', '')
    if not SCU_TEXT.match(scu):
        raise ValueError(f'--hold {name}: the SCU must be a number with at most two decimals: {scu or "(none)"}')
    v = float(scu)
    if not 0 < v <= SCU_MAX:
        raise ValueError(f'--hold {name}: the SCU must be above 0 and at most {SCU_MAX:,}: {scu}')
    return name, v


def _age_of(ds, iso):
    t = cache.parse_utc(iso) if isinstance(iso, str) else None
    return None if t is None else (ds.now - t).total_seconds() / 3600


def counted(reps, terminal, price):
    """H-T8: the reports `origins` counts for a sell price at `terminal` (the same terminal, within
    `AGREE` of the price); `reps` are the passing sell reports of the commodity, inside the age limit."""
    return [r for r in reps if r['terminal'] == terminal and agree(r['price'], price, AGREE)]


def origins(ds, reps, terminal, price, cd_source=None, cd_age=None):
    """H-T8: (the origins, the newest age among them) for a sell price at `terminal`; `reps` are the
    passing sell reports of the commodity, inside the age limit."""
    found, ages = set(), []
    for r in counted(reps, terminal, price):
        found.add(ORIGIN_OF[r['src']])
        ages.append(r['age_h'])
    o = CD_SOURCE.get(norm(cd_source)) if cd_source else None
    if o:
        found.add(o)
        if cd_age is not None:
            ages.append(cd_age)
    return [x for x in ORIGIN_ORDER if x in found], (round(min(ages), 2) if ages else None)


def is_level(v):
    """H-T9: a stock level is a whole number 1 to 7 (not a bool, a float or a string)."""
    return type(v) is int and 1 <= v <= 7


def stock(reps, terminal, price):
    """H-T9: the stock level of the newest report that states one among the reports `origins` counts for
    a sell price at `terminal` (on a tie in age, `ORIGIN_ORDER`), as the row's `stock`; None with none."""
    best = None
    for r in counted(reps, terminal, price):
        if not is_level(r.get('level')):
            continue
        key = (r['age_h'], ORIGIN_ORDER.index(ORIGIN_OF[r['src']]))
        if best is None or key < best[0]:
            best = (key, r)
    if best is None:
        return None
    r = best[1]
    return {'level': r['level'], 'name': LEVEL_NAMES[r['level']], 'src': ORIGIN_OF[r['src']],
            'age_h': round(r['age_h'], 2)}


def _left(ds, term, opts, left):
    """The filters of plan 4.2 at a matched terminal: the left-out key, counted in `left`, or None."""
    if opts.get('auto_load') and not routes.auto_load_end(term):
        key = 'manual_load'
    elif opts.get('stations_only') and not routes.station_end(ds, term):
        key = 'not_station'
    else:
        return None
    left[key] += 1
    return key


class _Trip:
    def __init__(self, ds, ship, start, commodity):
        self.ds, self.ship, self.start, self.c = ds, ship, start, commodity
        self.geo = routes.Geo(ds, (ship or {}).get('qt_speed'))

    def of(self, t, takes):
        """(minutes, jumps) from the start to terminal `t` and its unloading (H-T4)."""
        if not self.start or self.start.get('place') not in self.ds.places:
            return None, None
        term = self.ds.terminals[t]
        a, b = self.ds.places[self.start['place']], self.ds.places[term['place']]
        tr = self.geo.trip(self.start['place'], term['place'])
        if a['system'] and b['system'] and norm(a['system']) == norm(b['system']):
            jumps = 0
        else:
            jumps = tr['jumps'] or None
        if tr['minutes'] is None:
            return None, jumps
        unload = routes.handle_min(term, takes, self.ds.boxes_for(t, self.c), (self.ship or {}).get('max_box'))
        return round(tr['minutes'] + unload, 1), jumps


def _takes(scu, demand):
    d = demand if isinstance(demand, (int, float)) and demand > 0 else None
    takes = min(scu, d) if d else scu
    return d, takes, round(takes * 1.0 * 1, 2)


def _notes(base, origin_list, fig, cd_auto, term, commodity, options, demand, scu):
    have = set(base)
    if len(origin_list) == 1:
        have.add('one source')
        if origin_list == ['scan']:
            have.add('one scan')
    for f in (fig or {}).get('flags') or []:
        if f in ('one scan', 'stale', 'sources differ'):
            have.add(f)
    if cd_auto is True and term['auto_load'] is False:
        have.add('auto-load ? (UEX: no)')
    if commodity['illegal'] is not False and not options.get('illegal'):
        have.add('legality ?')
    if demand and demand < scu:
        have.add('load > demand')
    return [n for n in NOTES if n in have]


def verdict(ds, end, commodity_key):
    """`cdcheck`'s rule for a route's sell end: (verdict, detail or None)."""
    if commodity_key is None:
        return 'unknown', 'commodity not in our data'
    ours = end['ours']
    if ours is None:
        return 'unknown', 'no figure of ours there'
    if not cdcheck.same(ours['price'], end['price']):
        return 'differs', f"ours {money(ours['price'])} {ours['src']} {age_text(ours['age_h'], None)}"
    fig = end.get('_fig')
    if 'unconfirmed' in fig['flags']:
        return 'unconfirmed', None
    if fig['level'] == 7:
        return 'no stock', None
    return 'ok', None


def cd_rows(ds, hold, answer, options, trip, reps):
    """H-T3, H-T8: the hold's `cargodeck` object from the answer for its commodity."""
    c, scu = hold['key'], hold['scu']
    com = ds.commodities[c]
    left = dict.fromkeys(CD_LEFT, 0)
    out = {k: answer.get(k) for k in ('state', 'reason', 'note', 'asked_utc', 'age_min', 'patch', 'total')}
    out.update({'best_confirmed': None, 'best_single': None, 'left_out': left, 'passed': 0, 'rows': []})
    if answer.get('state') not in ANSWERED:
        return out
    systems = {norm(s) for s in options.get('systems') or []}
    legal_left, _flag = routes.legality(com, options)
    kept = []
    for i, r in enumerate(answer.get('rows') or []):
        if systems and norm(r['system']) not in systems:
            left['outside_systems'] += 1
            continue
        end = cdcheck.end_of(ds, {'station': r['station'], 'system': r['system'], 'price': r['price'],
                                  'source': r['source'], 'demand': r['demand'], 'auto_load': r['auto_load']},
                             'sell', c)
        if not end['_found'] or not end['terminal']:
            left['unknown_place'] += 1          # plan D6: no proof it is a station
            continue
        if legal_left:
            left[legal_left] += 1
            continue
        term = ds.terminals[end['terminal']]
        if _left(ds, term, options, left):
            continue
        kept.append((i + 1, r, end, term))
    out['passed'] = len(kept)
    for rank, r, end, term in kept[:options.get('top') or TOP]:
        v, detail = verdict(ds, end, c)
        cd_age = _age_of(ds, r['updated_utc'])
        olist, age = origins(ds, reps, end['terminal'], r['price'], r['source'], cd_age)
        demand, takes, _x = _takes(scu, r['demand'])
        minutes, jumps = trip.of(end['terminal'], takes)
        notes = _notes([], olist, end.get('_fig'), r['auto_load'], term, com, options, demand, scu)
        row = {'rank': rank, 'place': term['name'], 'system': ds.places[term['place']]['system'],
               'terminal': end['terminal'], 'price': r['price'], 'source': r['source'],
               'ts_utc': r['updated_utc'] if cd_age is not None else None,
               'age_h': age, 'origins': olist, 'stock': stock(reps, end['terminal'], r['price']),
               'demand': demand, 'takes': takes,
               'fetch': round(takes * r['price'], 2), 'minutes': minutes, 'jumps': jumps,
               'auto_load': term['auto_load'], 'verdict': v, 'detail': detail, 'notes': notes, 'ours': end['ours']}
        out['rows'].append(row)
        if v == 'ok' and out['best_single'] is None:
            out['best_single'] = rank
        if v == 'ok' and len(olist) >= 2 and out['best_confirmed'] is None:
            out['best_confirmed'] = rank
    return out


def own_rows(ds, hold, options, trip, reps):
    """Plan 4.1 step 3: (the reader's own rows, their `left_out`, how many passed before `top`)."""
    c, scu = hold['key'], hold['scu']
    com = ds.commodities[c]
    left = dict.fromkeys(OWN_LEFT, 0)
    systems = {norm(s) for s in options.get('systems') or []}
    cand = []
    legal_left, _flag = routes.legality(com, options)
    for (t, cc, side), fig in ds.figures.items():
        if cc != c or side != 'sell':
            continue
        term = ds.terminals[t]
        place = ds.places[term['place']]
        if systems and norm(place['system'] or '') not in systems:
            continue
        if legal_left:
            left[legal_left] += 1
            continue
        if not routes.confirmed_ok(fig, options):
            left['unconfirmed'] += 1
            continue
        if _left(ds, term, options, left):
            continue
        demand, takes, _x = _takes(scu, fig['demand'])
        minutes, jumps = trip.of(t, takes)
        cand.append((fig, t, term, place, demand, takes, minutes, jumps))
    cand.sort(key=lambda x: (-x[0]['price'], x[6] is None, x[6] or 0, x[2]['name'].lower(), x[1]))
    rows = []
    for i, (fig, t, term, place, demand, takes, minutes, jumps) in enumerate(cand[:options.get('top') or TOP], 1):
        olist, age = origins(ds, reps, t, fig['price'])
        rows.append({'rank': i, 'place': term['name'], 'system': place['system'], 'terminal': t,
                     'price': fig['price'], 'src': fig['src'], 'ts_utc': fig['ts_utc'], 'age_h': age,
                     'age_mark': None if age is None else age_mark(age), 'flags': list(fig['flags']),
                     'origins': olist, 'stock': stock(reps, t, fig['price']),
                     'demand': demand, 'takes': takes, 'fetch': round(takes * fig['price'], 2),
                     'minutes': minutes, 'jumps': jumps, 'auto_load': term['auto_load'],
                     'notes': _notes([], olist, fig, None, term, com, options, demand, scu)})
    return rows, left, len(cand)


def build(ds, holds, ship, start, options, answers):
    """See the module's docstring."""
    limit_h = ds.max_age_days * 24
    out = {'command': 'sell',
           'options': {'systems': list(options.get('systems') or []), 'auto_load': bool(options.get('auto_load')),
                       'stations_only': bool(options.get('stations_only')), 'illegal': bool(options.get('illegal')),
                       'unconfirmed': bool(options.get('unconfirmed')), 'top': options.get('top') or TOP},
           'ship': None if ship is None else {'name': ship['name'], 'qt_speed': ship.get('qt_speed'),
                                              'qt_how': ship.get('qt_how'), 'max_box': ship.get('max_box')},
           'start': None if start is None else {'place': start['name'], 'key': start['place'], 'how': start['how']},
           'holds': []}
    for key, scu in holds:
        com = ds.commodities[key]
        hold = {'key': key, 'scu': float(scu)}
        reps = [r for r in ds.reports if r['commodity'] == key and r['side'] == 'sell' and not r['reason']
                and r['age_h'] <= limit_h]
        trip = _Trip(ds, ship, start, key)
        answer = answers.get(key) or {'state': 'off'}
        rows, left, passed = own_rows(ds, hold, options, trip, reps)
        out['holds'].append({'commodity': com['name'], 'key': key, 'scu': float(scu), 'illegal': com['illegal'],
                             'cargodeck': cd_rows(ds, hold, answer, options, trip, reps),
                             'rows': rows, 'passed': passed, 'left_out': left})
    return out


def failed(hold):
    """True when CargoDeck was asked for this hold and did not answer (H-T6: exit 4)."""
    return hold['cargodeck']['state'] == 'failed'


def fetch_total(x):
    """`fetch` as money text (never a guess)."""
    return '?' if x is None or (isinstance(x, float) and not math.isfinite(x)) else money(x)
