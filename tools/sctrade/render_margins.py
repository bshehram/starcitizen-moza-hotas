"""The text of `trade.py margins` (plan T998 M-T9), from `margins.build`'s result alone.

`text(result, ds, tz)` -> the lines: a head line (the system or "every system", the filters, the sort,
"before fees"), the data line of every command, then per division its heading, CargoDeck's state, a table
(rank, commodity, the buy end: place, price, age, stock; the sell end: place, price, age; the margin, the
percent, `via`, and a check column: "CD #2 agrees", "CD #4 differs", "not in CD's 20", then the flags),
a "CargoDeck ranks higher: ..." line per `above` row, the `left_out` line in `routes`' words, "+N more
trades"; and the footer. Reads nothing else; sends nothing.
"""
from . import render
from .margins import ask_label, margin_text
from .render import age_text, money, qty_text

SORT_WORDS = {'scu': 'by aUEC a SCU', 'pct': 'by percent of the buy price'}
FOOTER = ('A margin is sell less buy a SCU, before kiosk fees{fee}. The kiosk has the last word on price and '
          'stock.')


def head_line(result, max_age_days):
    o = result['options']
    where = (f"in {o['system']} and from it to another system" if o['system'] else
             'in every system: inside one system, and between systems')
    parts = [f'Margins: the best trades {where}, {SORT_WORDS[o["sort"]]}, before fees',
             'illegal and unknown legality included' if o['illegal'] else 'legal only']
    if o['unconfirmed']:
        parts.append('unconfirmed prices included')
    if o['any_stock']:
        parts.append('empty terminals and full buyers included')
    if o['auto_load']:
        parts.append('auto-load terminals only')
    if o['stations_only']:
        parts.append('stations only')
    parts.append(f"top {o['top']}")
    parts.append(f'reports up to {max_age_days:g} d')
    return ' - '.join(parts)


def heading(d, system):
    if d['key'] == 'within':
        return f'In {system}:' if system else 'Inside one system:'
    if system:
        return f"From {system} to {', '.join(d['to']) or '?'}:"
    return 'Between systems:'


def cd_line(d):
    cd = d['cargodeck']
    parts = []
    for a in cd['asks']:
        p = f"{ask_label(a)} {a['state']}"
        if a['reason']:
            p += f" ({a['reason']})"
        if a['rows'] is not None:
            p += f", {a['rows']} rows"
        if a['age_min'] is not None:
            p += f", {a['age_min']} min old"
        parts.append(p)
    return f"CargoDeck ({cd['state']}): " + ('; '.join(parts) if parts else 'no ask') + ' [ref CD]'


def stock_text(end):
    q = qty_text(end['qty']) + ' SCU' if end['qty'] is not None else '?'
    s = end.get('stock')
    return q + (f", {s['name']}" if s else '')


def check_text(row, answered):
    """M-T9's check column: CargoDeck's row beside ours ("not in CD's 20" only when an ask of the division
    answered), then the flags; "-" when there is nothing to say."""
    cd = row['cd']
    if cd is not None:
        c = [f"CD #{cd['rank']} {'agrees' if cd['agrees'] else 'differs'}"]
    else:
        c = ["not in CD's 20"] if answered else []
    return ', '.join(c + list(row['flags'])) or '-'


ANSWERED = ('ok', 'cached', 'file')


def via_text(row):
    if row['via'] is None:
        return '?'
    return ', '.join(row['via']) if row['via'] else '-'


def left_line(left, o):
    parts = []
    if not o['unconfirmed']:
        parts.append(f"{left['unconfirmed']:,} on unconfirmed prices (--unconfirmed)")
    if not o['any_stock']:
        parts.append(f"{left['no_stock']:,} at an empty terminal or a full buyer (--any-stock)")
    if o['auto_load']:
        parts.append(f"{left['manual_load']:,} with no auto-load at an end (--auto-load)")
    if o['stations_only']:
        parts.append(f"{left['not_station']:,} at an outpost (--stations-only)")
    if not o['illegal']:
        parts.append(f"{left['illegal']:,} illegal and {left['unknown_legality']:,} of unknown legality (--illegal)")
    return ('Left out: ' + ', '.join(parts) + '. ' if parts else '') + render.LEFT_NOTE


def above_line(a):
    detail = f", {a['detail']}" if a['detail'] else ''
    return (f"CargoDeck ranks higher: #{a['rank']} {a['commodity']}, {a['buy']} > {a['sell']}, "
            f"{margin_text(a['margin'])} ({a['why']}{detail})")


def division_lines(d, result):
    o = result['options']
    lines = ['', heading(d, result['system']), cd_line(d)]
    answered = any(a['state'] in ANSWERED for a in d['cargodeck']['asks'])
    if d['rows']:
        cells = []
        for i, r in enumerate(d['rows'], 1):
            b, s = r['buy'], r['sell']
            cells.append([str(i), r['commodity'], b['terminal'], money(b['price']),
                          age_text(b['age_h'], b['age_mark']), stock_text(b), s['terminal'], money(s['price']),
                          age_text(s['age_h'], s['age_mark']), margin_text(r['margin']), f"{r['margin_pct']:.1f} %",
                          via_text(r), check_text(r, answered)])
        lines += render.table(['#', 'commodity', 'buy at', 'aUEC', 'age', 'stock', 'sell at', 'aUEC ', 'age ',
                               'margin', '%', 'via', 'check'], cells,
                              right=('#', 'aUEC', 'aUEC ', 'margin', '%'))
    else:
        lines.append('No trade passes the filters here.')
    cd = d['cargodeck']
    lines += [above_line(a) for a in cd['above']]
    if cd['above_more']:
        lines.append(f"+{cd['above_more']} more CargoDeck rows ranked higher.")
    lines.append(left_line(d['left_out'], o))
    more = d['totals']['trades'] - len(d['rows'])
    if more > 0:
        lines.append(f'+{more:,} more trades (--top).')
    return lines


def fee_estimate(result):
    """CargoDeck's fee a SCU for both ends: the rounded mean of the shown rows' `fee_per_scu`, or None."""
    fees = [r['cd']['fee_per_scu'] for d in result['divisions'] for r in d['rows']
            if r['cd'] and r['cd']['fee_per_scu'] is not None]
    return round(sum(fees) / len(fees)) if fees else None


def text(result, ds, tz=None):
    lines = [head_line(result, ds.max_age_days), render.data_line(ds, tz)]
    for d in result['divisions']:
        lines += division_lines(d, result)
    fee = fee_estimate(result)
    lines += ['', FOOTER.format(fee='' if fee is None else
                                f" [CargoDeck's estimate: about {fee:,} a SCU for both ends, ref CD]")]
    return lines
