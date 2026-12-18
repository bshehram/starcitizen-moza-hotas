"""`trade.py sell` as text (plan T964 H-T5): `text(result, tz=None) -> str`, from `sell.build`'s result
(with `data_line` set by `trade.py`), so the text and `--json` cannot disagree. ASCII only; unknown is `?`.

Per hold: a head line, CargoDeck's table with its check column (verdict, origins, age, and the stock
level with that report's age where a counted report states one, H-T9: "ok, UEX alone, 11h, empty 11h"),
its left-out line and both "Best" lines, then the reader's own table; the footer once.
"""
from .render import age_text, local, money, table
from .sell import fetch_total

FOOTER = 'Minutes are assumed; no fee or fuel is counted; the kiosk has the last word.'
SUB = ('fetch is the listed price times what the terminal takes, before the kiosk\'s loading and unloading '
       'fees (no source states them); the kiosk has the last word.')
CD_HEAD = ['#', 'sell at', 'system', 'aUEC/SCU', 'src', 'demand', 'takes', 'fetch', 'min', 'jumps', 'check']
OWN_HEAD = ['#', 'sell at', 'system', 'aUEC/SCU', 'age', 'src', 'demand', 'takes', 'fetch', 'min', 'jumps', 'origins']
RIGHT = ('#', 'aUEC/SCU', 'demand', 'takes', 'fetch', 'min', 'jumps')
CD_LEFT = (('outside_systems', '{} outside the chosen systems'),
           ('unknown_place', '{} at a place the reader cannot match (no proof it is a station)'),
           ('illegal', '{} illegal (--illegal)'), ('unknown_legality', '{} of unknown legality (--illegal)'),
           ('manual_load', '{} need manual loading or have no auto-load record'),
           ('not_station', '{} at outposts or places of unknown kind'))
OWN_LEFT = (('illegal', '{} illegal (--illegal)'), ('unknown_legality', '{} of unknown legality (--illegal)'),
            ('unconfirmed', '{} on unconfirmed prices (--unconfirmed)'),
            ('manual_load', '{} need manual loading or have no auto-load record'),
            ('not_station', '{} at outposts or places of unknown kind'))
SRC_WORD = {'UEX': 'UEX', 'Player Scan': 'scan'}


def scu_text(x):
    return f'{x:,.2f}'.rstrip('0').rstrip('.')


def origins_text(origins):
    if not origins:
        return 'no source'
    return f'{origins[0]} alone' if len(origins) == 1 else ' + '.join(origins)


def stock_text(stock):
    """H-T9: the level's name and that report's age ("empty 12h"), or None with no level."""
    if not stock:
        return None
    return f"{stock['name']} {age_text(stock['age_h'], None)}"


def check_text(r):
    head = r['verdict'] + (f": {r['detail']}" if r.get('detail') else '')
    parts = [head, origins_text(r['origins']), age_text(r['age_h'], None)]
    st = stock_text(r.get('stock'))
    if st:
        parts.append(st)
    return ', '.join(parts) + ''.join(f'; {n}' for n in r['notes'] if n != 'one source')


def _num(x):
    return '?' if x is None else (f'{x:g}' if isinstance(x, float) else str(x))


def _left_line(left, words, lead):
    parts = [t.format(left[k]) for k, t in words if left.get(k)]
    return [f"{lead}: {'; '.join(parts)}."] if parts else []


def _bracket(cd, tz, now):
    parts = [f"ref CD: patch {cd.get('patch') or '?'}"]
    if cd['state'] == 'file':
        parts.append(cd.get('note') or 'from a file')
    else:
        asked = f"asked {local(cd.get('asked_utc'), tz, now, date=False)}"
        if cd['state'] == 'cached' and cd.get('age_min') is not None:
            asked += f", {cd['age_min']} min ago"
        parts.append(asked)
    if cd.get('total') is not None:
        parts.append(f"{cd['total']} sell terminals in all")
    return '[' + ', '.join(parts) + ']'


def cd_lines(hold, opts, tz, now):
    cd = hold['cargodeck']
    if cd['state'] == 'off':
        return []
    if cd['state'] == 'failed':
        return [f"CargoDeck did not answer ({cd.get('reason')}); the reader's own figures follow."]
    if cd['state'] == 'skipped':
        out = [f"CargoDeck: not asked ({cd.get('reason') or 'skipped'})."]
        return out + ([f"  {cd['note']}"] if cd.get('note') else [])
    asked = 'auto-load only' if opts['auto_load'] else 'any loading'
    lines = [f"CargoDeck's highest sell prices {_bracket(cd, tz, now)} - {asked}"]
    rows = [[r['rank'], r['place'], r['system'] or '?', money(r['price']), SRC_WORD.get(r['source'], r['source'] or '?'),
             _num(r['demand']), scu_text(r['takes']), fetch_total(r['fetch']), _num(r['minutes']), _num(r['jumps']),
             check_text(r)] for r in cd['rows']]
    lines += table(CD_HEAD, rows, RIGHT) if rows else ['No row of CargoDeck\'s passes the filters.']
    if cd.get('passed', 0) > len(cd['rows']):
        lines.append(f"{len(cd['rows'])} of {cd['passed']} of CargoDeck's rows that pass the filters (--top).")
    lines += _left_line(cd['left_out'], CD_LEFT, "Left out of CargoDeck's rows")
    bc, bs = cd.get('best_confirmed'), cd.get('best_single')
    lines.append(f'Best confirmed: #{bc} (two sources or more agree).' if bc else
                 'Best confirmed: none (no ok row has a price two sources agree on).')
    lines.append(f'Best single: #{bs}.' if bs else 'Best single: none of these rows passes the check.')
    return lines


def own_lines(hold):
    rows = [[r['rank'], r['place'], r['system'] or '?', money(r['price']), age_text(r['age_h'], r['age_mark']),
             r['src'] + ''.join(f' [{f}]' for f in r['flags'] if f != 'stale'), _num(r['demand']),
             scu_text(r['takes']), fetch_total(r['fetch']), _num(r['minutes']), _num(r['jumps']),
             origins_text(r['origins'])] for r in hold['rows']]
    lines = ["The reader's own figures:"]
    lines += table(OWN_HEAD, rows, RIGHT) if rows else ['  No sell figure passes the filters.']
    if hold['passed'] > len(hold['rows']):
        lines.append(f"{len(hold['rows'])} of {hold['passed']} places (--top).")
    return lines + _left_line(hold['left_out'], OWN_LEFT, 'Left out')


def text(result, tz=None, now=None):
    """The whole answer as lines joined by `\\n`."""
    o = result['options']
    ship = result.get('ship')
    start = result.get('start')
    head = [f"Ship: {ship['name'] if ship else '? (no --ship: minutes not counted)'}",
            f"From: {start['place'] + ' (' + start['how'] + ')' if start else '? (--no-start)'}",
            'Systems: ' + (', '.join(o['systems']) or 'all'),
            'auto-load only' if o['auto_load'] else 'any loading',
            'stations and cities only' if o['stations_only'] else 'any place']
    lines = [' | '.join(head)]
    if result.get('data_line'):
        lines.append(result['data_line'])
    for h in result['holds']:
        lines += ['', f"{h['commodity']}, {scu_text(h['scu'])} SCU: where it sells"]
        lines += cd_lines(h, o, tz, now)
        lines += own_lines(h)
    lines += ['', SUB, FOOTER]
    return '\n'.join(lines)
