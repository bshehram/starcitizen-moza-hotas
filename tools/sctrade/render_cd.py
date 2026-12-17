"""SC CargoDeck's checked ranking as text (plan T938 R-V5, R-V8): `text(result, tz=None) -> str`, where
`result` is `cdcheck.check`'s object, and the one line printed instead when CargoDeck did not answer
(`warning`, `not_asked`).

CargoDeck's `net`, `min` and `aUEC/h` are printed as given, labeled `[ref CD]`; `+start` is the
reader's estimate [assumed]; `age` and `check` come from the reader's own data. A matched end is
printed under the reader's own terminal name, an unmatched one under CargoDeck's station with ` (CD)`.
The `Best confirmed: #N (buy 5d, sell 16h).` line gives that row's two ages in the words of its
`age b/s` cell (review T942's suggestion, adopted by the lead).
"""
from . import cargodeck
from .cache import parse_utc
from .render import age_text, local, money, table

DATA_OLD_MIN = 30      # R-V5: the bracket says "its data is N min old" past this
SRC_WORD = {'UEX': 'UEX', 'Player Scan': 'scan'}
HEADERS = ['#', 'buy at -> sell at', 'commodity', 'load', 'buy', 'sell', 'net', 'min', 'aUEC/h', '+start',
           'age b/s', 'src b/s', 'check']
RIGHT = ('#', 'load', 'buy', 'sell', 'net', 'min', 'aUEC/h', '+start')
FOOTER = ["net, min and aUEC/h are CargoDeck's [ref CD]: one way from the buy terminal to the sell terminal, "
          "after its fees and fuel.",
          "+start is the reader's estimate of the minutes from the ship's place to the buy terminal [assumed]. "
          "age and check come from the reader's own data."]


def warning(reason):
    """R-V8: the first line when CargoDeck's route finder was asked and did not answer."""
    return f"WARNING: CargoDeck's route finder did not answer ({reason}); the ranking below is the reader's own"


def not_asked(note=None):
    """R-V8: the line for `--offline` with nothing cached; with `note` (a saved answer that failed its check,
    T942 F5), a second line saying why the saved answer was not used."""
    line = "CargoDeck's ranking: not asked (--offline, nothing cached for these options)"
    return f'{line}\n  {note}' if note else line


def _ago(minutes):
    if minutes is None:
        return '?'
    return f'{minutes} min ago' if minutes < 60 else f'{age_text(minutes / 60, None)} ago'


def bracket(result, tz):
    now = result.get('_now')
    parts = [f"ref CD: patch {result.get('patch') or '?'}",
             f"its data of {local(result.get('updated_utc'), tz, now, date=False)}"]
    if result['state'] == 'file':
        parts.append(result.get('note') or 'from a file')
    else:
        asked = f"asked {local(result.get('asked_utc'), tz, now, date=False)}"
        if result['state'] == 'cached':
            asked += f", {_ago(result.get('age_min'))}"
        parts.append(asked)
    upd, ref = parse_utc(result.get('updated_utc')), parse_utc(result.get('asked_utc')) or now
    if upd is not None and ref is not None and (ref - upd).total_seconds() > DATA_OLD_MIN * 60:
        parts.append(f'its data is {int((ref - upd).total_seconds() // 60)} min old')
    return '[' + ', '.join(parts) + ']'


def what_asked(args):
    if not args:
        return '?'
    out = [args['ship'] if 'ship' in args else f"{args.get('scu')} SCU"]
    b = args.get('budget')
    out.append('no budget cap' if b is None or b >= cargodeck.NO_BUDGET else f'budget {money(b)}')
    if args.get('auto_load_only'):
        out.append('auto-load at both ends')
    if args.get('stations_only'):
        out.append('stations only')
    if args.get('include_illegal'):
        out.append('illegal included')
    out.append('all systems' if args.get('system') in (None, 'All') else args['system'])
    if args.get('sort_by') == 'profit_per_trip':
        out.append('by profit a trip')
    return ', '.join(out)


def _age(e):
    m = e.get('match')
    return '?' if not m else age_text(m['age_h'], None)


def _src(e):
    s = e.get('source')
    return SRC_WORD.get(s, s or '?')


def check_text(c):
    out = c['verdict'] + (f": {c['detail']}" if c.get('detail') else '')
    return '; '.join([out] + list(c.get('notes') or []))


def text(result, tz=None):
    """R-V5: the checked table, its `Best confirmed` line and its footer, as lines joined by `\\n`."""
    lines = [f"CargoDeck's ranking {bracket(result, tz)} - {what_asked(result.get('args'))}"]
    if result.get('note') and result['state'] != 'file':     # R-K3: asked by cargo size
        lines.append(result['note'])
    rows = []
    for r in result['rows']:
        b, s = r['buy'], r['sell']
        mins = '?' if r.get('minutes') is None else f"{r['minutes']:.1f}"
        start = '?' if r.get('start_minutes') is None else str(r['start_minutes'])
        rows.append([r['rank'], f"{b['_name']} -> {s['_name']}", r['_commodity'], money(r['load']), money(b['price']),
                     money(s['price']), money(r['net_profit']), mins, money(r.get('profit_per_hour')), start,
                     f'{_age(b)}/{_age(s)}', f'{_src(b)}/{_src(s)}', check_text(r['check'])])
    if rows:
        lines += table(HEADERS, rows, RIGHT)
    else:
        lines.append('No row to show' + (' in the chosen systems.' if result.get('outside_systems') else '.'))
    if result.get('outside_systems'):
        n = result['outside_systems']
        lines.append(f"{n} of CargoDeck's rows {'is' if n == 1 else 'are'} outside the chosen systems.")
    best = result.get('best_confirmed')
    if best:
        row = next((r for r in result['rows'] if r['rank'] == best), None)
        ages = f" (buy {_age(row['buy'])}, sell {_age(row['sell'])})" if row else ''
        lines.append(f'Best confirmed: #{best}{ages}.')
    else:
        lines.append('Best confirmed: none of these rows passes the check.')
    lines += FOOTER
    return '\n'.join(lines)
