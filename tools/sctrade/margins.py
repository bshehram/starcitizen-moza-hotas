"""The best margins, with no ship (plan T998 section 4, M-T1 to M-T10): `trade.py margins`.

`build(ds, options, asks) -> dict` is the seam with `trade.py`. `options` is {"system" (a system name of
the reader's data, or None for anywhere mode), "sort" (`scu` or `pct`), "top", "auto_load",
"stations_only", "illegal", "unconfirmed", "any_stock"}; `asks` is `plan_asks(...)`'s list, each with its
`answer` (R-K8's dict: `fetch.ask_margins`, `cargodeck.load_file`, or a dict with `state` `off` or `not
asked`). The result is M-T8's `--json` object without `generated_utc`, `sources` and `warnings`, which
`trade.py` sets. Reads only; sends nothing.

- **The divisions** (M-T7, plan 3.4): with a system S, `within` (buy and sell terminal both in S) and
  `out` (bought in S, sold in another of the reader's systems, `to` alphabetical); in anywhere mode
  (`system` None) `within` is every leg whose two ends are in one system and `out` every leg whose ends
  are in two. An end of unknown system is in neither.
- **A leg** (M-T2): one commodity's buy figure and sell figure at two different places, the sell price
  above the buy price. Left out, each leg once, under the first that applies, counted in the division's
  `left_out`, through `routes`' own functions (one rule, not a copy): `illegal` / `unknown_legality`
  (`routes.legality`; `illegal` keeps them, flagged), `unconfirmed` (`routes.confirmed_ok`), `no_stock`
  (buy `qty` 0 or `level` 1, or sell `level` 7; `any_stock` keeps them, flagged), `manual_load` (with
  `auto_load`, `routes.auto_load_end` false at either end), `not_station` (with `stations_only`,
  `routes.station_end` false at either end). Its flags are `routes`' for the two figures, in
  `routes.FLAG_ORDER`, without the ship's (`box ?`, `load > demand`).
- **One row a trade** (M-T3): a trade is (commodity, buy terminal); its row is its leg with the highest
  figure of the sort (`margin` for `scu`, `margin_pct` for `pct`; equal figures: the sell terminal's
  name, then its key), `more_buyers` the number of its other legs. Rows by that figure, highest first;
  equal figures by commodity name, then buy terminal name, then the trade's keys. `top` cuts;
  `totals.trades` and `totals.legs` count before the cut. `margin` is sell less buy a SCU, before fees;
  `margin_pct` that over the buy price x 100, to one decimal.
- **An end** has the keys of a `find --json` row for its figure (`terminal` its name, `place`, `system`,
  `demand` null for 0 or none, and `render.figure_json`'s), plus `body` (the place's planet or moon, null
  when none) and `origins` and `stock` as `sell` computes them for a sell row (`sell.origins`,
  `sell.stock`, on the passing reports of that side inside the age limit), for either side.
- **`via` and `jumps`**: the gateways a trip passes through by the fewest jumps (`routes.system_path`
  over `routes.gateways`), each named as the game table names it ("Pyro Gateway", the gateway in the
  first system that leads to the next); `[]` and 0 inside one system; null and null with no path.
- **CargoDeck beside a row** (M-T5): each answered ask labeled by `cdcheck.check(ds, answer, {}, None,
  {"illegal": ...})` unchanged. A row's `cd` is the CargoDeck row of its division with the lowest rank
  (on equal ranks, the earlier ask) whose commodity and two matched terminals are the row's leg's:
  {"rank", "agrees" (its verdict is `ok`), "fee_per_scu" (its `fees` / its `scu`, whole, null unless both
  are above 0)}; none: null.
- **`above`** (M-T6): the division's CargoDeck rows, one a leg (the first: by commodity and both ends,
  matched terminal or CargoDeck's place), whose figure of the sort (from CargoDeck's two prices) is above
  the last shown row's, or all of them when the division shows fewer than `top` rows; without a row whose
  leg is shown, and without another buyer of a shown trade whose sell price is no higher than the shown
  row's. Each {"rank", "commodity", "buy", "sell" (CargoDeck's station names), "margin", "why",
  "detail"}; `why` the first of `WHY` that applies; for `not ranked` `detail` names the leg's place in the
  reader's own ranking when it has one ("ours #4"), else null. At most `ABOVE_MAX`, highest figure first
  (then CargoDeck's rank, then the ask's order), `above_more` the rest.
- **`cargodeck.state`** of a division: `ok` (every ask due answered, fresh, kept or from a file),
  `partial`, `failed` (none answered), `not asked` (none due, `--no-cd`, or nothing kept with
  `--offline`). An ask's `state` and `reason` are `routes`' own (R-K8), or `not asked` with its reason.

Unknown is null, never 0 or a guess. No fee and no load is counted: there is no ship.
"""
from . import cdcheck, routes, sell
from .cargodeck import SYSTEMS
from .names import norm, norm_commodity
from .render import figure_json

TOP = 3                         # M-T1
SORT_KEY = {'scu': 'margin', 'pct': 'margin_pct'}
LEFT_KEYS = ('illegal', 'unknown_legality', 'unconfirmed', 'no_stock', 'manual_load', 'not_station')
SHIP_FLAGS = ('box ?', 'load > demand')
WHY = ('unknown', 'differs', 'unconfirmed', 'no stock', 'not station', 'manual load', 'illegal', 'legality ?',
       'no margin', 'not ranked')
ANSWERED = ('ok', 'cached', 'file')
ABOVE_MAX = 5


def plan_asks(system, cd_systems=SYSTEMS):
    """M-T4: the asks a run makes, in order, each {"division", "from", "to", "system" or "pair", "known"}.
    With a system S: one for `within` (`system` S) and one for each other system X of `cd_systems[1:]`
    (`pair` (S, X)); in anywhere mode one (`system` "All") for both divisions. `known` is False when
    CargoDeck knows no system S (then nothing is asked for it)."""
    if system is None:
        return [{'division': ('within', 'out'), 'from': 'All', 'to': 'All', 'system': 'All', 'pair': None,
                 'known': True}]
    by_lower = {s.lower(): s for s in cd_systems[1:]}
    s = by_lower.get(system.lower())
    name = s or system
    out = [{'division': ('within',), 'from': name, 'to': name, 'system': s, 'pair': None, 'known': s is not None}]
    for x in cd_systems[1:]:
        if x != s:
            out.append({'division': ('out',), 'from': name, 'to': x, 'system': None, 'pair': (s, x),
                        'known': s is not None})
    return out


def _sys(ds, t):
    return ds.places[ds.terminals[t]['place']]['system']


def _belongs(key, sa, sb, system):
    """M-T7: whether a leg from system `sa` to `sb` is in division `key`."""
    if not sa or not sb:
        return False
    if system is not None:
        if norm(sa) != norm(system):
            return False
        return (norm(sb) == norm(system)) == (key == 'within')
    return (norm(sa) == norm(sb)) == (key == 'within')


def _flags(ds, com, fb, fs, ta, tb, legal_flag):
    """M-T2: `routes`' flags for the two figures, without the ship's."""
    flags = [legal_flag] if legal_flag else []
    if 'unconfirmed' in fb['flags'] or 'unconfirmed' in fs['flags']:
        flags.append('unconfirmed')
    flags += ['stock 0?'] if fb['qty'] == 0 else []
    flags += ['stock empty'] if fb['level'] == 1 else []
    flags += ['buyer full'] if fs['level'] == 7 else []
    if 'one scan' in fb['flags'] or 'one scan' in fs['flags']:
        flags.append('one scan')
    ends = [ta['auto_load'], tb['auto_load']]
    if False in ends:
        flags.append('manual load')
    elif None in ends:
        flags.append('auto-load ?')
    if fs['level'] == 6:
        flags.append('nearly full')
    if 'stale' in (fb['age_mark'], fs['age_mark']):
        flags.append('stale')
    for f in ('sources differ', 'unchecked'):
        if f in fb['flags'] or f in fs['flags']:
            flags.append(f)
    if com['volatile']:
        flags.append('volatile')
    if not fs['demand']:
        flags.append('room ?')
    return [f for f in routes.ordered(flags) if f not in SHIP_FLAGS]


def legs(ds, key, system, opts):
    """M-T2: (the division's legs, its `left_out`)."""
    left = dict.fromkeys(LEFT_KEYS, 0)
    buys, sells = {}, {}
    for (t, c, side), f in ds.figures.items():
        (buys if side == 'buy' else sells).setdefault(c, []).append((t, f))
    out = []
    for c in sorted(buys):
        com = ds.commodities[c]
        legal_out, legal_flag = routes.legality(com, opts)
        for tb, fb in sorted(buys[c], key=lambda x: x[0]):
            for ts, fs in sorted(sells.get(c, []), key=lambda x: x[0]):
                ta_, tb_ = ds.terminals[tb], ds.terminals[ts]
                if not _belongs(key, _sys(ds, tb), _sys(ds, ts), system):
                    continue
                if ta_['place'] == tb_['place'] or not fs['price'] > fb['price']:
                    continue
                if legal_out:
                    left[legal_out] += 1
                    continue
                if not (routes.confirmed_ok(fb, opts) and routes.confirmed_ok(fs, opts)):
                    left['unconfirmed'] += 1
                    continue
                if (fb['qty'] == 0 or fb['level'] == 1 or fs['level'] == 7) and not opts.get('any_stock'):
                    left['no_stock'] += 1
                    continue
                if opts.get('auto_load') and not (routes.auto_load_end(ta_) and routes.auto_load_end(tb_)):
                    left['manual_load'] += 1
                    continue
                if opts.get('stations_only') and not (routes.station_end(ds, ta_) and routes.station_end(ds, tb_)):
                    left['not_station'] += 1
                    continue
                margin = fs['price'] - fb['price']
                out.append({'c': c, 'buy_t': tb, 'sell_t': ts, 'fb': fb, 'fs': fs, 'margin': margin,
                            'margin_pct': round(margin / fb['price'] * 100, 1),
                            'flags': _flags(ds, com, fb, fs, ta_, tb_, legal_flag)})
    return out, left


def rank(ds, all_legs, sort):
    """M-T3: one row a trade, ordered; each its best leg with `more_buyers`."""
    k = SORT_KEY[sort]
    trades = {}
    for leg in all_legs:
        trades.setdefault((leg['c'], leg['buy_t']), []).append(leg)
    rows = []
    for (c, tb), ls in trades.items():
        best = min(ls, key=lambda x: (-x[k], ds.terminals[x['sell_t']]['name'].lower(), x['sell_t']))
        rows.append(dict(best, more_buyers=len(ls) - 1))
    rows.sort(key=lambda r: (-r[k], ds.commodities[r['c']]['name'].lower(),
                             ds.terminals[r['buy_t']]['name'].lower(), r['c'], r['buy_t']))
    return rows


def _gate_names(game):
    """{(system, next system) (normalized): the gateway's name in the game table}."""
    out = {}
    for p in game.places.values():
        name = str(p.get('name') or '')
        if p.get('kind') == 'gateway' and p.get('system') and name.lower().endswith(' gateway'):
            out[(norm(p['system']), norm(name[:-len(' gateway')]))] = name
    return out


def via_of(ds, sa, sb, gw, names):
    """(via, jumps): the gateway names from system `sa` to `sb`; ([], 0) in one; (None, None) with no path."""
    a, b = norm(sa), norm(sb)
    if a == b:
        return [], 0
    path = routes.system_path(gw, a, b)
    if not path:
        return None, None
    via = [names.get((path[i], path[i + 1])) for i in range(len(path) - 1)]
    if None in via:
        return None, None
    return via, len(via)


def _reports(ds, c, side):
    limit_h = ds.max_age_days * 24
    return [r for r in ds.reports if r['commodity'] == c and r['side'] == side and not r['reason']
            and r['age_h'] <= limit_h]


def end_json(ds, t, fig, reps):
    term = ds.terminals[t]
    place = ds.places[term['place']]
    d = fig.get('demand')
    out = {'terminal': term['name'], 'place': place['name'], 'body': place.get('body') or None,
           'system': place['system'], 'demand': d if isinstance(d, (int, float)) and d > 0 else None}
    out.update(figure_json(fig))
    out['origins'] = sell.origins(ds, reps, t, fig['price'])[0]
    out['stock'] = sell.stock(reps, t, fig['price'])
    return out


def _cd_rows(ds, asks, key, opts):
    """The division's CargoDeck rows, each (rank, ask index, checked row, the raw row), one a leg."""
    rows, seen = [], set()
    for i, a in enumerate(asks):
        if key not in a['division'] or a['answer'].get('state') not in ANSWERED:
            continue
        checked = a.get('_checked')
        if checked is None:
            checked = a['_checked'] = cdcheck.check(ds, a['answer'], {}, None, {'illegal': bool(opts.get('illegal'))})
        raw = a['answer'].get('routes') or []
        for row in checked['rows']:
            r = raw[row['rank'] - 1]
            sa, sb = r['from']['system'], r['to']['system']
            if len(a['division']) > 1 and (norm(sa) == norm(sb)) != (key == 'within'):
                continue                                    # M-T7: the one ask split as the legs are
            c = norm_commodity(r['commodity'])
            leg = (c, row['buy']['terminal'] or cdcheck.place_key(sa, r['from']['station']),
                   row['sell']['terminal'] or cdcheck.place_key(sb, r['to']['station']))
            if leg in seen:
                continue
            seen.add(leg)
            rows.append((row['rank'], i, row, r, c))
    return rows


def _cd_of(cd_rows, c, tb, ts):
    best = None
    for rank_, i, row, r, rc in cd_rows:
        if rc == c and row['buy']['terminal'] == tb and row['sell']['terminal'] == ts:
            if best is None or (rank_, i) < best[0]:
                best = ((rank_, i), row, r)
    if best is None:
        return None
    _k, row, r = best
    fee = None
    if isinstance(r.get('fees'), (int, float)) and isinstance(r.get('scu'), (int, float)) and r['fees'] > 0 \
            and r['scu'] > 0:
        fee = int(round(r['fees'] / r['scu']))
    return {'rank': row['rank'], 'agrees': row['check']['verdict'] == 'ok', 'fee_per_scu': fee}


def _why(ds, row, r, c, opts, ranked):
    """M-T6: (why, detail) for a CargoDeck row the list does not show."""
    v = row['check']['verdict']
    if v != 'ok':
        return v, row['check']['detail']
    ta, tb = (ds.terminals[row[s]['terminal']] for s in ('buy', 'sell'))
    if opts.get('stations_only') and not (routes.station_end(ds, ta) and routes.station_end(ds, tb)):
        return 'not station', None
    if opts.get('auto_load') and not (routes.auto_load_end(ta) and routes.auto_load_end(tb)):
        return 'manual load', None
    com = ds.commodities[c]
    if com['illegal'] is not False and not opts.get('illegal'):
        return ('illegal' if com['illegal'] else 'legality ?'), None
    fb, fs = row['buy']['_fig'], row['sell']['_fig']
    if ta['place'] == tb['place'] or not fs['price'] > fb['price']:
        return 'no margin', None
    n = ranked.get((c, row['buy']['terminal']))
    return 'not ranked', (None if n is None else f'ours #{n}')


def above(ds, cd_rows, shown, ranked, sort, opts, top):
    """M-T6: (`above`, `above_more`)."""
    k = SORT_KEY[sort]
    last = shown[-1][k] if len(shown) >= top and shown else None
    shown_legs = {(x['c'], x['buy_t'], x['sell_t']) for x in shown}
    shown_trades = {(x['c'], x['buy_t']): x for x in shown}
    out = []
    for rank_, i, row, r, c in cd_rows:
        bp, sp = r['from']['price'], r['to']['price']
        margin = sp - bp
        fig = margin if sort == 'scu' else round(margin / bp * 100, 1)
        if last is not None and not fig > last:
            continue
        tb, ts = row['buy']['terminal'], row['sell']['terminal']
        if (c, tb, ts) in shown_legs:
            continue
        mate = shown_trades.get((c, tb)) if tb else None
        if mate is not None and sp <= mate['fs']['price']:
            continue
        why, detail = _why(ds, row, r, c, opts, ranked)
        out.append(((-fig, rank_, i), {'rank': rank_, 'commodity': r['commodity'], 'buy': r['from']['station'],
                                       'sell': r['to']['station'], 'margin': margin, 'why': why, 'detail': detail}))
    out.sort(key=lambda x: x[0])
    items = [x[1] for x in out]
    return items[:ABOVE_MAX], max(0, len(items) - ABOVE_MAX)


def _ask_json(a):
    ans = a['answer']
    state = ans.get('state')
    return {'from': a['from'], 'to': a['to'], 'state': state, 'reason': ans.get('reason'),
            'asked_utc': ans.get('asked_utc'), 'age_min': ans.get('age_min'), 'patch': ans.get('patch'),
            'updated_utc': ans.get('updated_utc'),
            'rows': len(ans.get('routes') or []) if state in ANSWERED else None}


def division_state(asks):
    """A division's `cargodeck.state` from its asks' states."""
    due = [a for a in asks if a['state'] not in ('off', 'not asked', 'skipped')]
    if not due:
        return 'not asked'
    answered = [a for a in due if a['state'] in ANSWERED]
    if len(answered) == len(due):
        return 'ok' if len(due) == len(asks) else 'partial'
    return 'failed' if not answered else 'partial'


def build(ds, options, asks):
    """See the module's docstring."""
    system, sort = options.get('system'), options.get('sort') or 'scu'
    top = options.get('top') or TOP
    all_systems = sorted({p['system'] for p in ds.places.values() if p['system']})
    gw, names = routes.gateways(ds.game), _gate_names(ds.game)
    out = {'command': 'margins', 'generated_utc': None, 'system': system,
           'options': {'system': system, 'sort': sort, 'top': top, 'auto_load': bool(options.get('auto_load')),
                       'stations_only': bool(options.get('stations_only')), 'illegal': bool(options.get('illegal')),
                       'unconfirmed': bool(options.get('unconfirmed')), 'any_stock': bool(options.get('any_stock'))},
           'divisions': []}
    reps = {}
    for key in ('within', 'out'):
        if system is None:
            frm, to = list(all_systems), list(all_systems)
        else:
            frm = [system]
            to = [system] if key == 'within' else [s for s in all_systems if norm(s) != norm(system)]
        ls, left = legs(ds, key, system, options)
        ranked_rows = rank(ds, ls, sort)
        shown = ranked_rows[:top]
        ranked = {(x['c'], x['buy_t']): n for n, x in enumerate(ranked_rows, 1)}
        cd_rows = _cd_rows(ds, asks, key, options)
        rows = []
        for x in shown:
            for side in ('buy', 'sell'):
                if (x['c'], side) not in reps:
                    reps[(x['c'], side)] = _reports(ds, x['c'], side)
            sa, sb = _sys(ds, x['buy_t']), _sys(ds, x['sell_t'])
            via, jumps = via_of(ds, sa, sb, gw, names)
            rows.append({'commodity': ds.commodities[x['c']]['name'], 'margin': x['margin'],
                         'margin_pct': x['margin_pct'],
                         'buy': end_json(ds, x['buy_t'], x['fb'], reps[(x['c'], 'buy')]),
                         'sell': end_json(ds, x['sell_t'], x['fs'], reps[(x['c'], 'sell')]),
                         'jumps': jumps, 'via': via, 'flags': list(x['flags']), 'more_buyers': x['more_buyers'],
                         'cd': _cd_of(cd_rows, x['c'], x['buy_t'], x['sell_t'])})
        ab, more = above(ds, cd_rows, shown, ranked, sort, options, top)
        mine = [_ask_json(a) for a in asks if key in a['division']]
        out['divisions'].append({'key': key, 'from': frm, 'to': sorted(to), 'rows': rows,
                                 'totals': {'trades': len(ranked_rows), 'legs': len(ls)}, 'left_out': left,
                                 'cargodeck': {'state': division_state(mine), 'asks': mine, 'above': ab,
                                               'above_more': more}})
    out.update({'sources': {}, 'warnings': []})
    return out


def failed_asks(result):
    """The asks that were due and got no answer (M-T9: exit 4), each once, in order."""
    out, seen = [], set()
    for d in result['divisions']:
        for a in d['cargodeck']['asks']:
            k = (a['from'], a['to'])
            if a['state'] == 'failed' and k not in seen:
                seen.add(k)
                out.append(a)
    return out


def ask_label(a):
    """M-T9's words for an ask: "In Pyro", "Pyro to Stanton", "every system"."""
    if a['from'] == 'All':
        return 'every system'
    return f"In {a['from']}" if a['from'] == a['to'] else f"{a['from']} to {a['to']}"


def margin_text(x):
    return '?' if x is None else f'{x:+,.0f}'

