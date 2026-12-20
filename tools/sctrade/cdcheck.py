"""SC CargoDeck's ranking checked row by row against the reader's own figures (plan T938 section 4.7,
R-V1 to R-V4, R-V6).

`check(ds, answer, ship, start, options) -> dict` takes `fetch.ask_cargodeck`'s (or
`cargodeck.load_file`'s) answer, R-K8's dict, and gives R-V6's object: the answer's state and times,
`outside_systems`, `best_confirmed` and one row per CargoDeck row shown, in CargoDeck's order.

- **An end** (R-V1) is matched to one of the reader's terminals by the functions that file a
  CargoDeck report: the place by its normalized name inside its normalized system
  (`<system>/<name>`, `names.norm`, which applies the alias table), never by prefix or substring and
  never the nearest name; at a place with several shops, the shop by R-N1a (the shop UEX has a
  report for of that commodity and side, the nearest UEX price when several do, ties by the shop's
  name), else the place's shop-less terminal. The commodity by `names.norm_commodity`. An end whose
  place or commodity is not found is `not in our data`.
- **Per end** (R-V2): the reader's figure for (terminal, commodity, side) as `ours`; `same` when the
  two prices are within `CD_SAME` of the larger; the matching report, the newest passing report at
  the key within `CD_SAME` of CargoDeck's price, one of CargoDeck's stated source first ("UEX" ->
  `UEX`, "Player Scan" -> `CD`), else any, gives the end's age (`?` when none).
- **The verdict** (R-V3) is the first of `VERDICTS` that applies; the notes follow in `NOTES`' order,
  each only when true.
- **Rows** (R-V4) keep CargoDeck's order; none is hidden for its verdict. A row with an end outside
  `options["systems"]` is not shown and is counted; `options["top"]` cuts what is left.
  `best_confirmed` is the rank of the first shown row whose verdict is `ok`, else None, and
  `best_confirmed_age_h` that row's two ages, `{"buy": h, "sell": h}` (each end's matching report's
  `age_h`, the table's `age b/s`; None for an end with none), else None.

CargoDeck's own figures (`net_profit`, `minutes`, `profit_per_hour`, fees, fuel) are carried as given,
never recomputed here; `start_minutes` is the reader's estimate (`routes.Geo`) [assumed]. Reads only.

A budget kept on this PC (plan T1000 T1, `trade.py routes --local-budget`) is applied before this check, by
`cargodeck.apply_budget`: the rows come in its order and with its figures, `rank` is a row's place in that
order, and each row also carries `cd_rank` (its place in CargoDeck's answer) and `capped` (CargoDeck's own
figures for a row whose load the budget cut, else None); the object carries `local_budget` ({"budget",
"capped", "left_out"}). Without one, none of the three keys is there.
"""
from . import cargodeck, fees, routes
from .names import norm, norm_commodity
from .render import age_text, money

CD_SAME = 0.02                  # R-V2: two prices are the same within 2 % of the larger
SOURCE_OF = {'uex': 'UEX', 'playerscan': 'CD'}   # R-V2: CargoDeck's stated source -> the reader's label
VERDICTS = ('unknown', 'differs', 'unconfirmed', 'no stock', 'ok')       # R-V3, in this order
NOTES = ('one scan', 'stale', 'sources differ', 'auto-load ? (UEX: no)', 'legality ?', 'load > demand')
SIDES = (('from', 'buy'), ('to', 'sell'))
ANSWERED = ('ok', 'cached', 'file')


def place_key(system, station):
    """The reader's place key for a CargoDeck end, as `Dataset.place` makes it."""
    return f"{norm(system) or '?'}/{norm(station)}"


def same(a, b):
    return abs(a - b) <= CD_SAME * max(a, b)


def terminal_for(ds, place, commodity, side, price):
    """R-V1 / R-N1a: the terminal at `place` for (commodity, side), or None."""
    terms = ds.terminals_of(place)
    if len(terms) == 1:
        return terms[0]
    shops = {k for k in terms if ds.terminals[k]['shop']}
    uex = {}
    for r in ds.reports:
        if r['src'] == 'UEX' and r['terminal'] in shops and r['commodity'] == commodity and r['side'] == side:
            uex.setdefault(r['terminal'], []).append(r['price'])
    cands = sorted((min(abs(p - price) for p in ps), ds.terminals[k]['shop'].lower(), k) for k, ps in uex.items())
    if cands:
        return cands[0][2]
    bare = [k for k in terms if not ds.terminals[k]['shop']]
    return bare[0] if bare else None


def matching_report(ds, key, price, source):
    """R-V2: the newest passing report at `key` within `CD_SAME` of `price`, CargoDeck's stated
    source first."""
    t, c, side = key
    near = [r for r in ds.reports if not r.get('reason') and r['terminal'] == t and r['commodity'] == c
            and r['side'] == side and same(r['price'], price)]
    want = SOURCE_OF.get(norm(source)) if source else None
    pick = [r for r in near if r['src'] == want] or near
    if not pick:
        return None
    r = max(pick, key=lambda x: (x['ts'], x['price']))
    return {'src': r['src'], 'age_h': round(r['age_h'], 2)}


def end_of(ds, e, side, commodity):
    """One end: CargoDeck's figures as given, and the reader's terminal, figure and matching report."""
    out = {'name': e['station'], 'system': e['system'], 'price': e['price'], 'source': e['source']}
    out['stock' if side == 'buy' else 'demand'] = e['stock' if side == 'buy' else 'demand']
    out.update({'auto_load': e['auto_load'], 'terminal': None, 'ours': None, 'match': None})
    pk = place_key(e['system'], e['station'])
    found = pk in ds.places
    if found and commodity is not None:
        out['terminal'] = terminal_for(ds, pk, commodity, side, e['price'])
    if out['terminal'] and commodity is not None:
        fig = ds.figures.get((out['terminal'], commodity, side))
        if fig is not None:
            out['ours'] = {'price': fig['price'], 'src': fig['src'], 'age_h': fig['age_h'],
                           'flags': list(fig['flags'])}
            out['_fig'] = fig
        out['match'] = matching_report(ds, (out['terminal'], commodity, side), e['price'], e['source'])
    out['_found'] = found
    if out['terminal']:
        out['_name'] = ds.terminals[out['terminal']]['name']
    else:
        out['_name'] = ds.places[pk]['name'] if found else f"{e['station']} (CD)"
    return out


def verdict(ds, row, commodity, options):
    """R-V3: (verdict, detail or None, notes)."""
    ends = [('buy', row['buy']), ('sell', row['sell'])]
    v, detail = None, None
    if commodity is None:
        v, detail = 'unknown', 'commodity not in our data'
    else:
        for s, e in ends:
            if not e['_found']:
                v, detail = 'unknown', f'{s} end not in our data'
                break
            if e['ours'] is None:
                v, detail = 'unknown', f'no figure of ours at the {s} end'
                break
    if v is None:
        diff = [f"{s} ours {money(e['ours']['price'])} {e['ours']['src']} {age_text(e['ours']['age_h'], None)}"
                for s, e in ends if not same(e['ours']['price'], e['price'])]
        if diff:
            v, detail = 'differs', ', '.join(diff)
    fb, fs = row['buy'].get('_fig'), row['sell'].get('_fig')
    if v is None and any('unconfirmed' in f['flags'] for f in (fb, fs)):
        v = 'unconfirmed'
    if v is None and (fb['qty'] == 0 or fb['level'] == 1 or fs['level'] == 7):
        v = 'no stock'
    v = v or 'ok'
    flags = set()
    for f in (fb, fs):
        flags.update((f or {}).get('flags') or [])
    notes = [n for n in NOTES[:3] if n in flags]
    if any(e['auto_load'] is True and e['terminal'] and ds.terminals[e['terminal']]['auto_load'] is False
           for _s, e in ends):
        notes.append(NOTES[3])
    if commodity is not None and ds.commodities[commodity]['illegal'] is not False and not options.get('illegal'):
        notes.append(NOTES[4])
    if fs is not None and fs.get('demand') and fs['demand'] < row['load']:
        notes.append(NOTES[5])
    return v, detail, notes


def _args(answer, ship, options):
    if answer.get('args'):
        return answer['args']
    try:
        return cargodeck.args_for(ship, options)
    except ValueError:
        return None


def check(ds, answer, ship, start, options):
    """R-V6's object for `answer` (R-K8's dict); see the module's docstring."""
    options = options or {}
    out = {k: answer.get(k) for k in ('state', 'reason', 'asked_utc', 'age_min', 'patch', 'updated_utc')}
    out['args'] = _args(answer, ship, options)
    out['note'] = answer.get('note')
    out.update({'outside_systems': 0, 'best_confirmed': None, 'best_confirmed_age_h': None, 'rows': [],
                '_now': ds.now})
    if answer.get('local_budget') is not None:             # plan T1000 T1
        out['local_budget'] = dict(answer['local_budget'])
    if answer.get('state') not in ANSWERED:
        return out
    systems = {norm(s) for s in options.get('systems') or []}
    geo = routes.Geo(ds, ship.get('qt_speed'))
    shown = []
    for i, r in enumerate(answer.get('routes') or []):
        if systems and not (norm(r['from']['system']) in systems and norm(r['to']['system']) in systems):
            out['outside_systems'] += 1
            continue
        shown.append((i + 1, r))
    top = options.get('top')
    if top:
        shown = shown[:top]
    for rank, r in shown:
        c = norm_commodity(r['commodity'])
        commodity = c if c in ds.commodities else None
        row = {'rank': rank, 'commodity': r['commodity'], 'load': r['scu'], 'net_profit': r['net_profit'],
               'fees': r['fees'], 'fuel': r['fuel'], 'minutes': r['minutes'], 'profit_per_hour': r['profit_per_hour'],
               'distance_gm': r['distance_gm'], 'jump': r['jump'], 'start_minutes': None,
               # T1079: our own estimate of the kiosks' fee for both ends, beside CargoDeck's `fees`
               'loading_fee': fees.trip(r['scu'], r['max_box'], r['max_box'])['total'] if r.get('max_box') else None}
        if 'cd_rank' in r:                                  # plan T1000 T1: a budget applied here
            row['cd_rank'], row['capped'] = r['cd_rank'], r.get('capped')
        for cd_side, side in SIDES:
            row[side] = end_of(ds, r[cd_side], side, commodity)
        bt = row['buy']['terminal']
        if bt and start and start.get('place') in ds.places:
            m = geo.trip(start['place'], ds.terminals[bt]['place'])['minutes']
            row['start_minutes'] = None if m is None else int(round(m))
        v, detail, notes = verdict(ds, row, commodity, options)
        row['check'] = {'verdict': v, 'detail': detail, 'notes': notes}
        row['_commodity'] = ds.commodities[commodity]['name'] if commodity else r['commodity']
        if out['best_confirmed'] is None and v == 'ok':
            out['best_confirmed'] = rank
            out['best_confirmed_age_h'] = {s: (row[s]['match'] or {}).get('age_h') for s in ('buy', 'sell')}
        out['rows'].append(row)
    return out


def public(result):
    """The object for `--json` (R-V6): the private keys (`_fig`, `_found`, `_commodity`) left out."""
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items() if not k.startswith('_')}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return x
    return clean(result)
