"""`market`: which commodities sell furthest from UEX's own average (plan T943 R-T1, R-T2).

`build(ds, options) -> dict` and `text(result, ds, tz) -> [lines]`; `trade.py` resolves the options
and adds `sources` and `warnings`. `options`: {"systems" (system names), "auto_load",
"stations_only", "illegal", "unconfirmed" (booleans), "min_change" (a percent, >= 0), "top" (>= 1)}.

The rule, per commodity with a sell figure (what a terminal pays, `Dataset.figures`) in the chosen
systems:
- an illegal commodity, or one of unknown legality, only with `illegal` (`routes.legality`; counted
  per commodity as `illegal` or `unknown_legality`);
- of its sell figures, those that pass the filters as `routes` applies them, in its order:
  `routes.confirmed_ok` (`unconfirmed`), `routes.auto_load_end` (`manual_load`, with `auto_load`),
  `routes.station_end` (`not_station`, with `stations_only`); each figure left out is counted once,
  under the first filter that leaves it out. A commodity with no figure left is in no row and in no
  count but `totals.commodities`;
- the best terminal: the highest figure (ties: the terminal's name, then its key);
- its average: `price_sell_avg` of UEX's newest sell row for that terminal and commodity
  (`sources.average`: absent, not a number or 0 is None). None: the commodity is left out, counted in
  `no_average` (never another terminal's, never a default);
- `change_pct` = (price - average) / average x 100, rounded to one decimal; a size under
  `min_change` (the rounded value, so 2.0 at `--min-change 2` is kept) is left out, counted in `flat`.
Order: the size of the change, largest first, then the commodity's name; `top` cuts, and
`totals.listed` counts the rows before the cut. Unknown is None (null) in JSON and `?` in text.
UEX does not state its average's window [ref UEX], and the footer says so.
"""
from . import render, routes

LEFT_KEYS = ('flat', 'no_average', 'unconfirmed', 'manual_load', 'not_station', 'illegal', 'unknown_legality')
FOOTER = "The average is UEX's own for that terminal [ref UEX]; its window is not stated."


def averages(ds):
    """{(terminal key, commodity key): `price_sell_avg` of UEX's newest sell report there, or None}."""
    newest = {}
    for r in ds.reports:
        if r['src'] != 'UEX' or r['side'] != 'sell':
            continue
        k = (r['terminal'], r['commodity'])
        if k not in newest or (r['ts'], r['price']) > (newest[k]['ts'], newest[k]['price']):
            newest[k] = r
    return {k: r.get('price_sell_avg') for k, r in newest.items()}


def build(ds, options):
    systems = set(options.get('systems') or [])
    min_change, top = float(options.get('min_change', 2.0)), int(options.get('top') or 10)
    left = {k: 0 for k in LEFT_KEYS}
    sells = {}
    for (t, c, side), fig in ds.figures.items():
        if side == 'sell' and ds.places[ds.terminals[t]['place']]['system'] in systems:
            sells.setdefault(c, []).append((t, fig))
    avg = averages(ds)
    rows = []
    for c in sorted(sells, key=lambda k: (ds.commodities[k]['name'], k)):
        com = ds.commodities[c]
        out, flag = routes.legality(com, options)
        if out:
            left[out] += 1
            continue
        cand = []
        for t, fig in sells[c]:
            term = ds.terminals[t]
            if not routes.confirmed_ok(fig, options):
                left['unconfirmed'] += 1
            elif options.get('auto_load') and not routes.auto_load_end(term):          # R-A1
                left['manual_load'] += 1
            elif options.get('stations_only') and not routes.station_end(ds, term):    # R-A2
                left['not_station'] += 1
            else:
                cand.append((t, fig))
        if not cand:
            continue
        t, fig = min(cand, key=lambda x: (-x[1]['price'], ds.terminals[x[0]]['name'], x[0]))
        a = avg.get((t, c))
        if a is None:
            left['no_average'] += 1
            continue
        change = round((fig['price'] - a) / a * 100, 1) + 0.0         # + 0.0: never -0.0
        if abs(change) < min_change:
            left['flat'] += 1
            continue
        term = ds.terminals[t]
        place = ds.places[term['place']]
        rows.append({'rank': None, 'commodity': com['name'], 'terminal': term['name'], 'place': place['name'],
                     'system': place['system'], 'price': fig['price'], 'src': fig['src'], 'ts_utc': fig['ts_utc'],
                     'age_h': fig['age_h'], 'age_mark': fig['age_mark'],
                     'flags': ([flag] if flag else []) + list(fig['flags']),
                     'average': a, 'average_src': 'UEX', 'change_pct': change, 'auto_load': term['auto_load']})
    rows.sort(key=lambda r: (-abs(r['change_pct']), r['commodity'], r['terminal']))
    listed = len(rows)
    rows = rows[:top]
    for i, r in enumerate(rows, 1):
        r['rank'] = i
    return {'command': 'market', 'generated_utc': None,
            'options': {'systems': sorted(systems), 'auto_load': bool(options.get('auto_load')),
                        'stations_only': bool(options.get('stations_only')),
                        'illegal': bool(options.get('illegal')), 'unconfirmed': bool(options.get('unconfirmed')),
                        'min_change': min_change, 'top': top},
            'rows': rows, 'totals': {'commodities': len(sells), 'listed': listed}, 'left_out': left,
            'sources': {}, 'warnings': []}


def change_text(pct):
    return f'{pct:+.1f} %'


def head_line(o, max_age_days):
    parts = ["Market: the best sell price against UEX's average, the largest change first",
             'systems: ' + (', '.join(o['systems']) or '?'),
             'illegal and unknown legality included' if o['illegal'] else 'legal only']
    if o['unconfirmed']:
        parts.append('unconfirmed prices included')
    if o['auto_load']:
        parts.append('auto-load terminals only')
    if o['stations_only']:
        parts.append('stations only')
    parts.append(f"a change of {o['min_change']:g} % or more")
    parts.append(f'reports up to {max_age_days:g} d')
    return ' - '.join(parts)


def left_line(left, o):
    parts = [f"{left['flat']:,} changed less than {o['min_change']:g} % (--min-change)",
             f"{left['no_average']:,} with no average at their best terminal"]
    if not o['unconfirmed']:
        parts.append(f"{left['unconfirmed']:,} unconfirmed prices (--unconfirmed)")
    if o['auto_load']:
        parts.append(f"{left['manual_load']:,} prices at terminals with no auto-load (--auto-load)")
    if o['stations_only']:
        parts.append(f"{left['not_station']:,} prices at outposts (--stations-only)")
    if not o['illegal']:
        parts.append(f"{left['illegal']:,} illegal and {left['unknown_legality']:,} of unknown legality (--illegal)")
    return 'Left out: ' + ', '.join(parts) + '. ' + render.LEFT_NOTE


def text(result, ds, tz=None):
    """The lines of `market`'s table (R-T2): commodity, price, change, place, age, source, flags."""
    o, rows = result['options'], result['rows']
    lines = [head_line(o, ds.max_age_days), render.data_line(ds, tz)]
    if rows:
        cells = [[str(r['rank']), r['commodity'], render.money(r['price']), change_text(r['change_pct']),
                  r['terminal'], render.age_text(r['age_h'], r['age_mark']), r['src'], ', '.join(r['flags'])]
                 for r in rows]
        lines += render.table(['#', 'commodity', 'aUEC/SCU', 'change', 'place', 'age', 'src', 'flags'], cells,
                              right=('#', 'aUEC/SCU', 'change'))
        if result['totals']['listed'] > len(rows):
            lines.append(f"{len(rows)} of {result['totals']['listed']:,} commodities (--top).")
    else:
        lines.append(f"No sell price is {o['min_change']:g} % or more off its average, after what is left out "
                     f"below.")
    lines.append(left_line(result['left_out'], o))
    lines.append(FOOTER)
    return lines
