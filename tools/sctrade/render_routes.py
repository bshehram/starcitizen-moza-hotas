"""The route tables as text (plan T931 section 6, R-O1 to R-O3): `text(result) -> str`.

Everything printed comes from `routes.build`'s result (and the `Data:` line `trade.py` puts in it
as `data_line`), so the text and `--json` cannot disagree. ASCII only; unknown is `?` (R-O3).
"""
from . import render

HOW = {'game': '[game]', 'SCTT': '[ref SCTT]', '--scu': '(--scu)', '--max-box': '(--max-box)',
       '--qt-speed': '(--qt-speed)'}
LEFT_TEXT = (('illegal', '{} illegal'), ('unknown_legality', '{} of unknown legality (--illegal)'),
             ('unconfirmed', '{} on unconfirmed prices (--unconfirmed)'),
             ('no_stock', '{} with no stock or a full buyer (--any-stock)'),
             ('box_too_big', '{} in boxes larger than the ship takes'),
             ('budget', '{} the budget cannot buy one SCU of'),
             ('manual_load', '{} need manual loading or have no auto-load record (--auto-load)'),
             ('not_station', '{} at outposts (--stations-only)'), ('misreads', '{} misreads'))
FEE_HEAD = 'loading fee, est.'
FEE_NOTE = ("Loading fee, est.: what the kiosks ask for both ends, from the game's own figures (150 a load, then 30 to 680 "
            "a box\nof 1 to 32 SCU [game]; that they add up is inferred: a rough figure), in the largest boxes that fit. Not taken off the "
            "profit,\nand no fuel is counted (CargoDeck's net counts its own fees and fuel).")   # R-A5, T1079


def minutes_text(m):
    return '?' if m is None else f'{m:.0f}'


def dist_text(leg):
    how, d, j = leg['distance_how'], leg['distance_m'], leg['jumps']
    if how == 'same body':
        return 'same body'
    if d is None:
        return '?'
    return ('~' if how == 'body' else '') + f'{d / 1e9:.1f} Gm' + (f' {j} jump' + ('s' if j > 1 else '') if j else '')


def ship_line(s):
    cargo = f"{s['cargo_scu']:,} SCU {HOW.get(s['cargo_how'], '')}".rstrip()
    box = (f"largest box {s['max_box']} {HOW.get(s['max_box_how'], '')}".rstrip() if s['max_box']
           else 'largest box ? (--max-box N)')
    if s['qt_speed']:
        q = f"quantum {s['qt_speed'] / 1e6:,.0f} Mm/s"
        q += (f" ({s['qt_drive']}, base stats [game])" if s['qt_how'] == 'game'
              else f" {HOW.get(s['qt_how'], '')}".rstrip())
    else:
        q = 'quantum ? (no fitted drive known: --qt-speed MM_S)'
    return f"Ship: {s['name']} - {cargo} - {box} - {q}"


def from_line(r):
    st, o = r['start'], r['options']
    if st is None:
        first = 'From: ? (--no-start)'                  # plan T943 R-T4
    else:
        how = '(where the store has the ship)' if st['how'] == 'store' else '(--from)'
        first = f"From: {st['name']} {how}"
    parts = [first, 'systems: ' + (', '.join(o['systems']) or '?'),
             'illegal and unknown legality included' if o['illegal'] else 'legal only',
             f"budget {o['budget']:,} aUEC a leg" if o['budget'] is not None else 'no budget cap']
    if o['any_stock']:
        parts.append('any stock')
    if o.get('auto_load'):
        parts.append('auto-load at both ends')          # R-A4
    if o.get('stations_only'):
        parts.append('stations only')
    parts.append(f"reports up to {r['max_age_days']:g} d")
    return ' - '.join(parts)


def ages(leg):
    b, s = leg['buy'], leg['sell']
    return f"{render.age_text(b['age_h'], None)}/{render.age_text(s['age_h'], None)}"


def leg_rows(rows):
    out = []
    for i, r in enumerate(rows, 1):
        leg = r['legs'][0]
        out.append([str(i), f"{leg['buy']['terminal']} -> {leg['sell']['terminal']}", leg['commodity'],
                    f"{leg['load']:,}", render.money(leg['buy']['price']), render.money(leg['sell']['price']),
                    render.money(r['profit']), render.money(r['loading_fee']), minutes_text(r['minutes']), render.money(r['profit_per_hour']),
                    dist_text(leg), ages(leg), f"{leg['buy']['src']}/{leg['sell']['src']}", ', '.join(r['flags'])])
    return out


def lap_text(r):
    l1, l2 = r['legs']
    stops = [l1['buy']['terminal'], l1['sell']['terminal']]
    if l2['buy']['terminal'] != l1['sell']['terminal']:
        stops.append(l2['buy']['terminal'])
    stops.append(l2['sell']['terminal'])
    return ' -> '.join(stops)


def circuit_rows(rows):
    out = []
    for i, r in enumerate(rows, 1):
        l1, l2 = r['legs']
        st = r['start_minutes']
        out.append([str(i), lap_text(r), f"{l1['commodity']} / {l2['commodity']}", f"{l1['load']:,}/{l2['load']:,}",
                    render.money(r['profit']), render.money(r['loading_fee']), minutes_text(r['minutes']), render.money(r['profit_per_hour']),
                    '?' if st is None else f'{st:.0f} min', ', '.join(r['flags'])])
    return out


def left_line(left, opts):
    parts = []
    for k, t in LEFT_TEXT:
        if k in ('illegal', 'unknown_legality') and opts['illegal']:
            continue
        if k == 'no_stock' and opts['any_stock']:
            continue
        if k == 'unconfirmed' and opts.get('unconfirmed'):
            continue
        if k in ('box_too_big', 'budget') and not left.get(k):
            continue
        if (k == 'manual_load' and not opts.get('auto_load')) or (k == 'not_station' and not opts.get('stations_only')):
            continue                                    # R-A1, R-A2: said only when the filter is on
        parts.append(t.format(f'{left.get(k, 0):,}'))
    return 'Left out: ' + ', '.join(parts) + '. ' + render.LEFT_NOTE


def text(result):
    r, o = result, result['options']
    lines = [ship_line(r['ship']), from_line(r)]
    if r.get('data_line'):
        lines.append(r['data_line'])
    by = 'profit an hour' if o['sort'] == 'hour' else 'profit'
    legs = [x for x in r['rows'] if x['kind'] == 'leg']
    circs = [x for x in r['rows'] if x['kind'] == 'circuit']
    where = 'in ' + (', '.join(o['systems']) or 'no system')
    if r['totals']['one_leg'] is not None:
        if legs:
            lines.append(f"One leg, by {by} ({len(legs)} of {r['totals']['one_leg']:,})")
            lines += render.table(['#', 'buy at -> sell at', 'commodity', 'load', 'buy', 'sell', 'profit', FEE_HEAD, 'min',
                                   'aUEC/h', 'dist', 'age b/s', 'src b/s', 'flags'], leg_rows(legs),
                                  right=('#', 'load', 'buy', 'sell', 'profit', FEE_HEAD, 'min', 'aUEC/h'))
        else:
            lines.append(f"One leg: none. No commodity has a buy figure below a sell figure at another place {where}"
                         f" in the reports of the last {r['max_age_days']:g} days, after what is left out below.")
    if r['totals']['circuits'] is not None:
        if circs:
            lines.append(f"Two-leg circuits, by {by} per lap ({len(circs)} of {r['totals']['circuits']:,})")
            lines += render.table(['#', 'lap', 'goods', 'load', 'profit', FEE_HEAD, 'lap min', 'aUEC/h', 'to start', 'flags'],
                                  circuit_rows(circs), right=('#', 'profit', FEE_HEAD, 'lap min', 'aUEC/h', 'to start'))
        else:
            lines.append(f'Two-leg circuits: none. No leg {where} has a leg back to its start place.')
    lines.append(left_line(r['left_out'], o))
    lines.append(FEE_NOTE)
    lines.append("Time is an estimate [assumed]: straight lines between the game's positions, quantum at the "
                 "drive's top speed,")
    lines.append('fixed minutes per stop (python tools/trade.py status prints them). Check stock at the kiosk '
                 'before you buy.')
    return '\n'.join(lines) + '\n'
