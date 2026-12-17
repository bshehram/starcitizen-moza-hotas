"""Text tables and `--json` for `prices`, `find`, `list` and `status` (R-O1 to R-O5).

Tables are ASCII only. Unknown is `?` in text and null in JSON, never 0 or a guess (R-O3).
Local times go through `tz` (a tzinfo, or None for the PC's own zone), so the tests fix it.
"""
import math

from . import cache, sources
from .model import TIME_MODEL, STALE_H, REASONS

LEFT_NOTE = 'Prices are players\' reports, not live.'


def money(x):
    return '?' if x is None else f'{x:,.0f}'


def local(iso, tz, now=None, date=True):
    """`Dec 16 2:58 PM` (or `2:58 PM` when `date` is False and the day is `now`'s), or `?`."""
    t = cache.parse_utc(iso)
    if t is None:
        return '?'
    t = t.astimezone(tz) if tz is not None else t.astimezone()
    h = t.hour % 12 or 12
    clock = f"{h}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"
    if not date and now is not None:
        n = now.astimezone(tz) if tz is not None else now.astimezone()
        if n.date() == t.date():
            return clock
    return f'{t:%b} {t.day} {clock}'


def age_text(age_h, mark):
    if age_h is None:
        return '?'
    m = age_h * 60
    a = f'{int(m)}m' if m < 60 else (f'{int(age_h)}h' if age_h < 24 else f'{int(age_h // 24)}d')
    return a + (f' {mark}' if mark else '')


def qty_text(q):
    return '?' if q is None else ('0?' if q == 0 else f'{q:,}')


def table(headers, rows, right=()):
    """Columns two spaces apart; the columns named in `right` aligned right."""
    cells = [headers] + [[str(c) for c in r] for r in rows]
    widths = [max(len(r[i]) for r in cells) for i in range(len(headers))]
    out = []
    for r in cells:
        line = '  '.join(c.rjust(w) if headers[i] in right else c.ljust(w) for i, (c, w) in enumerate(zip(r, widths)))
        out.append(line.rstrip())
    return out


def data_line(ds, tz):
    parts = []
    for s in cache.SOURCES:
        v = ds.sources[s]
        if v['state'] == 'missing':
            parts.append(f'{s} no data')
            continue
        p = f"{s} {v['reports']:,}"
        if s == 'SCTT':
            p += f" reports to {local(v['newest_utc'], tz)}"
        p += f", fetched {local(v['fetched_utc'], tz, ds.now, date=False)}"
        if v['state'] == 'expired':
            p += ' (expired)'
        parts.append(p)
    return 'Data: ' + ' | '.join(parts) + ' | times local'


def place_header(ds, place_key):
    p = ds.places[place_key]
    kind = p['kind'] or 'place ? (not in the game table)'
    return f"{p['name']} - {kind}, {p['body'] or '?'}, {p['system'] or '?'}"


def others_text(fig, ds):
    if not fig['others']:
        return '-'
    out = []
    for o in fig['others']:
        age_h = (ds.now - cache.parse_utc(o['ts_utc'])).total_seconds() / 3600
        mark = 'stale' if age_h > STALE_H else None
        out.append(f"{o['src']} {money(o['price'])}{'?' if o.get('unconfirmed') else ''} {age_text(age_h, mark)}")
    return ', '.join(out)


def flags_text(fig):
    return ''.join(f'  [{f}]' for f in fig['flags'] if f != 'stale')


def figure_json(fig):
    return {'price': fig['price'], 'qty': fig['qty'], 'level': fig['level'], 'level_name': fig['level_name'],
            'boxes': fig['boxes'], 'ts_utc': fig['ts_utc'], 'age_h': fig['age_h'], 'age_mark': fig['age_mark'],
            'src': fig['src'], 'flags': list(fig['flags']),
            'others': [{'src': o['src'], 'price': o['price'], 'ts_utc': o['ts_utc'],
                        'unconfirmed': bool(o.get('unconfirmed'))} for o in fig['others']]}


def left_out_lines(ds, items):
    out = []
    for x in items:
        c = ds.commodities[x['commodity']]['name']
        t = ds.terminals[x['terminal']]['name']
        age_h = (ds.now - cache.parse_utc(x['ts_utc'])).total_seconds() / 3600
        out.append(f"  {x['src']} {x['side']} {c} {money(x['price'])} at {t} ({age_text(age_h, None)}): "
                   f"{REASONS[x['reason']]}, {x['why']}")
    return out


def misread_footer(ds, items, show):
    n = len(items)
    word = 'report' if n == 1 else 'reports'
    lines = [f"{n} {word} left out as misreads{' (--show-left-out)' if n and not show else ''}. {LEFT_NOTE}"]
    if show and n:
        lines += left_out_lines(ds, items)
    return lines


# ---------------------------------------------------------------- prices
def prices(ds, terms, commodity=None, show_all=False, show_left_out=False, tz=None):
    """(lines, rows) for `prices`: one table of the place's terminals' figures."""
    place_key = ds.terminals[terms[0]]['place']
    multi = len(terms) > 1
    keys = []
    for (t, c, side), fig in list(ds.figures.items()) + (list(ds.old.items()) if show_all else []):
        if t in terms and (commodity is None or c == commodity):
            keys.append((t, c, side, fig))
    keys.sort(key=lambda k: (0 if k[2] == 'buy' else 1, ds.commodities[k[1]]['name'].lower(),
                             ds.terminals[k[0]]['name']))
    rows, jrows = [], []
    for t, c, side, fig in keys:
        r = [side] + ([ds.terminals[t]['shop'] or '-'] if multi else []) + [
            ds.commodities[c]['name'], money(fig['price']), qty_text(fig['qty']), fig['level_name'] or '?',
            age_text(fig['age_h'], fig['age_mark']), fig['src'], others_text(fig, ds) + flags_text(fig)]
        rows.append(r)
        jrows.append({'terminal': ds.terminals[t]['name'], 'place': ds.places[place_key]['name'],
                      'shop': ds.terminals[t]['shop'], 'side': side, 'commodity': ds.commodities[c]['name'],
                      **figure_json(fig)})
    lines = [place_header(ds, place_key), data_line(ds, tz)]
    if rows:
        head = ['side'] + (['shop'] if multi else []) + ['commodity', 'aUEC/SCU', 'stock', 'level', 'age', 'src',
                                                         'other sources']
        lines += table(head, rows, right=('aUEC/SCU', 'stock'))
    else:
        what = f'{ds.commodities[commodity]["name"]} ' if commodity else ''
        lines.append(f"No reports {'for ' + what if what else ''}at {ds.places[place_key]['name']} in the last "
                     f"{ds.max_age_days} days" + ('.' if show_all else ' (--all shows older ones).'))
    mis = [x for x in ds.left_out if x['terminal'] in terms and (commodity is None or x['commodity'] == commodity)]
    lines += misread_footer(ds, mis, show_left_out)
    return lines, jrows, len(mis)


# ---------------------------------------------------------------- find
def distance(ds, a_place, b_place):
    """(text, meters, how) of the straight line between two places of one system, or `?`."""
    a, b = ds.places[a_place], ds.places[b_place]
    if not a['pos'] or not b['pos'] or a['system'] != b['system']:
        return '?', None, None
    d = math.dist(a['pos'], b['pos'])
    how = 'body' if 'body' in (a['pos_how'], b['pos_how']) else 'pos'
    return ('~' if how == 'body' else '') + f'{d / 1e9:.1f} Gm', d, how


def find(ds, commodity, side, system=None, near=None, top=10, show_left_out=False, tz=None, unconfirmed=False):
    """(lines, rows, misreads, unconfirmed left out) for `find`. An `unconfirmed` figure is left out and
    counted unless `unconfirmed` (R-O8, the user's choice of Dec 16)."""
    c = ds.commodities[commodity]
    legal = {True: 'ILLEGAL [ref UEX]', False: 'legal [ref UEX]', None: 'legality unknown'}[c['illegal']]
    where = 'where to BUY (you pay)' if side == 'buy' else 'where to SELL (you get)'
    cand, hidden = [], 0
    for (t, cc, s), fig in ds.figures.items():
        if cc != commodity or s != side:
            continue
        pl = ds.places[ds.terminals[t]['place']]
        if system and pl['system'] != system:
            continue
        if 'unconfirmed' in fig['flags'] and not unconfirmed:
            hidden += 1
            continue
        cand.append((t, fig))
    sign = 1 if side == 'buy' else -1
    cand.sort(key=lambda x: (sign * x[1]['price'], ds.terminals[x[0]]['name']))
    total = len(cand)
    cand = cand[:top]
    lines = [f"{c['name']} - {where} - {system or 'all systems'} - {legal}", data_line(ds, tz)]
    rows, jrows = [], []
    for i, (t, fig) in enumerate(cand, 1):
        r = [str(i), ds.terminals[t]['name'], money(fig['price'])]
        r += [qty_text(fig['qty'])] if side == 'buy' else []
        r += [fig['level_name'] or '?']
        r += [qty_text(fig['demand'])] if side == 'sell' else []
        r += [age_text(fig['age_h'], fig['age_mark']), fig['src']]
        j = {'rank': i, 'terminal': ds.terminals[t]['name'], 'place': ds.places[ds.terminals[t]['place']]['name'],
             'system': ds.places[ds.terminals[t]['place']]['system'], 'commodity': c['name'], 'side': side,
             'demand': fig['demand'], **figure_json(fig)}
        if near:
            txt, m, how = distance(ds, near, ds.terminals[t]['place'])
            r.append(txt)
            j['distance_m'], j['distance_how'] = (round(m) if m is not None else None), how
        r[-1 if not near else -2] += flags_text(fig)
        rows.append(r)
        jrows.append(j)
    if rows:
        head = ['#', 'place', 'aUEC/SCU'] + (['stock'] if side == 'buy' else []) + ['level'] + \
               (['demand'] if side == 'sell' else []) + ['age', 'src'] + \
               ([f"from {ds.places[near]['name']}"] if near else [])
        lines += table(head, rows, right=('#', 'aUEC/SCU', 'stock', 'demand'))
        if total > len(cand):
            lines.append(f'{len(cand)} of {total} places (--top).')
        if near:
            lines.append('Distances are straight lines between the game\'s positions; ~ = a body\'s position, '
                         '? = no position or another system.')
    else:
        verb = 'sold' if side == 'buy' else 'bought'
        lines.append(f"No reports of {c['name']} being {verb} in {system or 'any system'} in the last "
                     f"{ds.max_age_days} days.")
    if hidden:
        lines.append(f"{hidden} unconfirmed {'price' if hidden == 1 else 'prices'} left out (--unconfirmed).")
    mis = [x for x in ds.left_out if x['commodity'] == commodity and x['side'] == side and
           (not system or ds.places[ds.terminals[x['terminal']]['place']]['system'] == system)]
    lines += misread_footer(ds, mis, show_left_out)
    return lines, jrows, len(mis), hidden


# ---------------------------------------------------------------- list
def list_places(ds, system=None, tz=None):
    counts = {}
    for (t, c, s) in ds.figures:
        counts[ds.terminals[t]['place']] = counts.get(ds.terminals[t]['place'], 0) + 1
    keys = sorted((k for k, p in ds.places.items() if not system or p['system'] == system),
                  key=lambda k: ((ds.places[k]['system'] or '~'), ds.places[k]['name'].lower()))
    rows, jrows = [], []
    for k in keys:
        p = ds.places[k]
        shops = [ds.terminals[t]['shop'] for t in ds.terminals_of(k) if ds.terminals[t]['shop']]
        pos = {'pos': 'own', 'body': 'body', None: '?'}[p['pos_how']]
        rows.append([p['name'], p['kind'] or '?', p['body'] or '?', p['system'] or '?', ', '.join(shops) or '-',
                     str(counts.get(k, 0)), pos, ','.join(p['srcs'])])
        jrows.append({'place': p['name'], 'kind': p['kind'], 'body': p['body'], 'system': p['system'],
                      'shops': shops, 'figures': counts.get(k, 0), 'pos_how': p['pos_how'], 'in_game_table': p['game'],
                      'sources': p['srcs']})
    lines = [f"Places with reports - {system or 'all systems'} ({len(rows)})", data_line(ds, tz)]
    lines += table(['place', 'kind', 'body', 'system', 'shops', 'figures', 'pos', 'sources'], rows,
                   right=('figures',))
    return lines, jrows


def list_commodities(ds, system=None, tz=None):
    counts = {}
    for (t, c, s) in ds.figures:
        if not system or ds.places[ds.terminals[t]['place']]['system'] == system:
            counts[c] = counts.get(c, 0) + 1
    keys = sorted((k for k in ds.commodities if counts.get(k)), key=lambda k: ds.commodities[k]['name'].lower())
    rows, jrows = [], []
    for k in keys:
        c = ds.commodities[k]
        legal = {True: 'illegal', False: 'legal', None: '?'}[c['illegal']]
        u = c['uex'] or {}
        rows.append([c['name'], legal, money(u.get('price_buy') or None), money(u.get('price_sell') or None),
                     str(counts[k]), ','.join(c['srcs'])])
        jrows.append({'commodity': c['name'], 'illegal': c['illegal'], 'uex_avg_buy': u.get('price_buy') or None,
                      'uex_avg_sell': u.get('price_sell') or None, 'figures': counts[k], 'sources': c['srcs']})
    lines = [f"Commodities with reports - {system or 'all systems'} ({len(rows)})", data_line(ds, tz)]
    lines += table(['commodity', 'legal', 'UEX avg buy', 'UEX avg sell', 'figures', 'sources'], rows,
                   right=('UEX avg buy', 'UEX avg sell', 'figures'))
    return lines, jrows


def list_ships(ds, tz=None):
    names = sorted({s['name'] for s in ds.ships.values()}, key=str.lower)
    rows, jrows = [], []
    for n in names:
        sh = ds.ship(n)
        at = ds.places[sh['at']]['name'] if sh['at'] else '-'
        rows.append([n, money(sh['cargo_scu']), money(sh['max_box']),
                     '?' if sh['qt_speed'] is None else f"{sh['qt_speed'] / 1e6:.0f}", at])
        jrows.append({'ship': n, **{k: sh[k] for k in ('name', 'cargo_scu', 'max_box', 'qt_speed', 'qt_drive')},
                      'at': at if sh['at'] else None})
    lines = [f'Ships sc-trade.tools lists ({len(rows)}): cargo SCU [game], largest box [ref SCTT], '
             'quantum Mm/s and place from the store', data_line(ds, tz)]
    lines += table(['ship', 'cargo SCU', 'largest box', 'quantum Mm/s', 'at'], rows,
                   right=('cargo SCU', 'largest box', 'quantum Mm/s'))
    return lines, jrows


# ---------------------------------------------------------------- status
def one_scan_count(ds):
    """R-X4: how many figures rest on one CargoDeck scan."""
    return sum(1 for f in ds.figures.values() if 'one scan' in f['flags'])


def cd_status(entries, now, fresh_s):
    """T938 R-V9: the route finder's cache, from `fetch.cd_entries` (newest first): None when it was
    never asked, else {"last_asked_utc", "state" (`fresh` under `fresh_s` old: used without asking;
    else `expired`), "patch", "answers"}."""
    if not entries:
        return None
    e = entries[0]
    t = cache.parse_utc(e['asked_utc'])
    age = (now - t).total_seconds()
    return {'last_asked_utc': cache.utc_iso(t), 'state': 'fresh' if 0 <= age < fresh_s else 'expired',
            'patch': e.get('patch'), 'answers': len(entries)}


def cd_status_line(cd, tz=None):
    if cd is None:
        return "CargoDeck's route finder: never asked"
    n = cd['answers']
    return (f"CargoDeck's route finder: last asked {local(cd['last_asked_utc'], tz)}, {cd['state']}, "
            f"patch {cd['patch'] or '?'}, {n} answer{'' if n == 1 else 's'} cached")


def status(ds, cache_dir_label, tz=None, cd=None):
    lines = [f'Cache: {cache_dir_label}']
    rows = []
    for name, f in ds.files.items():
        exp = '?' if f['expired'] is None else ('expired' if f['expired'] else 'ok')
        age = age_text(f['age_s'] / 3600, None) if f['age_s'] is not None else '-'
        rows.append([name, f['source'], 'yes' if f['found'] else (f['problem'] or 'missing'),
                     local(f['fetched_utc'], tz) if f['fetched_utc'] else '-', age,
                     age_text(f['ttl_s'] / 3600, None), exp])
    lines += table(['file', 'source', 'found', 'fetched', 'age', 'expires after', 'state'], rows)
    lines.append('')
    rows = []
    for s in cache.SOURCES:
        v = ds.sources[s]
        c = v['counts']
        rows.append([s, v['state'], f"{v['reports']:,}", local(v['oldest_utc'], tz), local(v['newest_utc'], tz),
                     str(c['too_old']), str(c['not_traded']), str(c['digit']), str(c['box_price']), str(c['band']),
                     str(c['unchecked']), str(c['duplicates']), str(c['not_live'])])
    lines += table(['source', 'state', 'reports', 'oldest', 'newest', 'too old', 'not traded', 'digit',
                    'box price', 'band', 'unchecked', 'duplicates', 'not live'], rows,
                   right=('reports', 'too old', 'not traded', 'digit', 'box price', 'band', 'unchecked', 'duplicates',
                          'not live'))
    lines.append(f'Left out: too old = past {ds.max_age_days} days; not traded, digit, box price, band = misreads (R-M1); '
                 'unchecked = kept with no reference price; duplicates = repeated listing rows; not live = a UEX '
                 'terminal not available on LIVE.')
    lines.append(f'Figures on one scan: {one_scan_count(ds)}')   # R-X4
    lines.append(cd_status_line(cd, tz))                         # T938 R-V9
    lines.append('')
    for kind in ('places', 'commodities'):
        for s in cache.SOURCES:
            got = ds.alone[kind].get(s) or {}
            lines.append(f'{kind.capitalize()} only {s} names: {len(got)}' + (':' if got else ''))
            for n, k in sorted(got.items(), key=lambda x: (-x[1], x[0].lower())):
                lines.append(f'  {n} ({k})')
    pos = {h: sum(1 for p in ds.places.values() if p['pos_how'] == h) for h in ('pos', 'body', None)}
    lines.append(f"Places: {len(ds.places)}, positions own {pos['pos']}, a body's {pos['body']}, none {pos[None]}.")
    lines.append('Game tables: ' + ', '.join(f"{k} {'found' if v else 'missing'}" for k, v in ds.game.found.items()
                                             if k != 'store') +
                 f"; the store {'found' if ds.game.found['store'] else 'missing'}.")
    lines.append('Time model [assumed]: ' + ', '.join(f'{k} {v}' for k, v in TIME_MODEL.items()))
    return lines


def json_doc(command, args, ds, rows, warnings, misreads=0, unconfirmed=0):
    srcs = {s: {k: ds.sources[s][k] for k in ('fetched_utc', 'reports', 'newest_utc', 'state', 'error')}
            for s in cache.SOURCES}
    return {'command': command, 'args': args, 'generated_utc': cache.utc_iso(ds.now), 'sources': srcs,
            'warnings': warnings, 'rows': rows,
            'left_out': {'misreads': misreads, 'illegal': 0, 'unknown_legality': 0, 'no_stock': 0,
                         'unconfirmed': unconfirmed},
            'time_model': dict(TIME_MODEL)}


LEVEL_NAMES = sources.LEVEL_NAMES
