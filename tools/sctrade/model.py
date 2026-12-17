"""Merge the three sources, filter misreads, pick the figures (plan T931 sections 5.1 to 5.3).

`load(cache_dir, now, max_age_days)` is the seam the other stages use (R-C3). `TIME_MODEL` is
the one table of assumed minutes (R-R4): it lives here so that `status` (stage A) prints it, and
`routes.py` (stage B) imports it from here.
"""
import datetime as dt
import re

from . import cache, game as game_mod, names, sources
from .names import norm, norm_commodity

TIME_MODEL = {          # minutes, all [assumed]: T088's estimates, never timed in flight (R-R4)
    'QT_JUMP_MIN': 1.5, 'STATION_MIN': 2.0, 'SURFACE_MIN': 4.0, 'SAME_BODY_MIN': 6.0, 'JUMP_MIN': 5.0,
    'AUTOLOAD_MIN': 4.0, 'MANUAL_BASE_MIN': 3.0, 'PER_BOX_MIN': 0.2, 'UNKNOWN_BOXES': 8,
}
PRICE_BAND = (0.4, 2.5)     # R-M1 (a)
BOX_SIZES = (2, 4, 8, 16, 24, 32)
BOX_TOL = 0.02              # R-M1 (c)
MEDIAN_MIN = 5              # R-M1: the median rule needs this many reports
DIFFER = 0.15               # R-M3: `sources differ`
FRESH_H, STALE_H = 24, 7 * 24
SRC_ORDER = {'SCTT': 0, 'CD': 1, 'UEX': 2}
STATION_KINDS = {'Space station', 'City'}
REASONS = {'not_traded': 'UEX lists it as not traded on that side',
           'box_price': "a whole box's price", 'band': "outside 0.4 to 2.5 x the commodity's average"}


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if not n else (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2)


def age_mark(age_h):
    return 'fresh' if age_h <= FRESH_H else ('stale' if age_h > STALE_H else None)


def shop_name(nickname, place_name):
    """A UEX nickname without the place's own name: `TDD Area 18` at Area18 -> `TDD`."""
    words, want = str(nickname or '').split(), norm(place_name)
    for i in range(len(words)):
        for j in range(len(words), i, -1):
            if norm(''.join(words[i:j])) == want:
                rest = words[:i] + words[j:]
                return ' '.join(rest) or nickname
    return nickname


class Dataset:
    """What the cache holds, merged. Attributes:

    - `now` (aware UTC datetime), `max_age_days`, `game` (a `game.Tables`), `files` (per cache
      file: `cache.file_states`).
    - `places`: {place key: {"key", "name", "system", "body", "kind", "pos", "pos_how" ("pos",
      "body" or None), "game" (bool), "srcs" (sorted source labels that name it)}}. A place key is
      `<system>/<name>`, normalized (`?` for an unknown system).
    - `terminals`: {terminal key: {"key", "place", "shop", "name", "auto_load", "max_box"}}; `shop`
      is set only where one place has several commodity shops (R-N1).
    - `commodities`: {commodity key: {"key", "name", "illegal" (True, False or None), "volatile",
      "uex" (UEX's record or None), "srcs"}}.
    - `figures`: {(terminal key, commodity key, side): figure} (R-M3). A figure: {"price", "qty",
      "level", "level_name", "boxes", "ts_utc", "age_h", "age_mark", "src", "flags", "others":
      [{"src", "price", "ts_utc", "boxes"}], "demand"}.
    - `old`: {(terminal, commodity, side): figure} of the newest report past the age limit, for
      places with no figure in it (`prices --all`).
    - `left_out`: [{"src", "terminal", "commodity", "side", "price", "ts_utc", "reason", "why"}]
      (R-M1); `ships`: sc-trade.tools' ships {normalized name: {"name", "max_box"}}.
    - `sources`: {label: {"fetched_utc", "reports", "newest_utc", "oldest_utc", "state", "error",
      "counts"}}, state `cached`, `expired` or `missing` (stage C's fetch may set `fresh`).
    - `alone`: {"places": {src: {name: n}}, "commodities": {src: {name: n}}}: names one source
      gives alone (R-N2).
    """

    def __init__(self, now, max_age_days, tables):
        self.now, self.max_age_days, self.game = now, max_age_days, tables
        self.places, self.terminals, self.commodities, self.figures, self.old = {}, {}, {}, {}, {}
        self.left_out, self.ships, self.sources, self.files = [], {}, {}, {}
        self.alone = {'places': {}, 'commodities': {}}
        self.reports = []

    # ------------------------------------------------------------ index building
    def place(self, system, name, src, proper=None):
        key = f"{norm(system) or '?'}/{norm(name)}"
        p = self.places.get(key)
        if p is None:
            g = self.game.place(system, name) if system else None
            pos, how = (g or {}).get('pos'), 'pos' if (g or {}).get('pos') else None
            if g and not pos:
                pos = self.game.body_pos(system, g.get('body'))
                how = 'body' if pos else None
            p = self.places[key] = {'key': key, 'name': (g or {}).get('name') or proper or name,
                                    'system': (g or {}).get('system') or (system.title() if system else None),
                                    'body': (g or {}).get('body'), 'kind': (g or {}).get('kind'),
                                    'pos': pos, 'pos_how': how, 'game': g is not None, 'srcs': set()}
        p['srcs'].add(src)
        return key

    def commodity(self, raw, src):
        key = norm_commodity(raw)
        c = self.commodities.get(key)
        if c is None:
            c = self.commodities[key] = {'key': key, 'name': raw if raw != raw.lower() else raw.title(),
                                         'illegal': None, 'volatile': None, 'uex': None, 'srcs': set()}
        c['srcs'].add(src)
        return key

    def terminal(self, place_key, shop):
        key = place_key + (f'/{norm(shop)}' if shop else '')
        if key not in self.terminals:
            p = self.places[place_key]
            self.terminals[key] = {'key': key, 'place': place_key, 'shop': shop,
                                   'name': p['name'] + (f' / {shop}' if shop else ''),
                                   'auto_load': None, 'max_box': None}
        return key

    # ------------------------------------------------------------ queries
    def terminals_of(self, place_key):
        return sorted(k for k, t in self.terminals.items() if t['place'] == place_key)

    def place_label(self, key):
        p = self.places[key]
        return f"{p['name']} ({p['system'] or 'system ?'})"

    def resolve_place(self, text):
        """R-N5: terminal keys named by `text` (a place means all its shops). Raises Unresolved."""
        items = {}
        for k, p in self.places.items():
            items['P' + k] = [p['name']]
        for k, t in self.terminals.items():
            if t['shop']:
                items['T' + k] = [t['name'], t['shop'] + ' ' + self.places[t['place']]['name']]
        found = names.resolve(text, items, 'place', names.PLACE_ALIASES)
        places = sorted({f[1:] for f in found if f[0] == 'P'})
        terms = sorted({f[1:] for f in found if f[0] == 'T'})
        if len(places) == 1 and all(self.terminals[t]['place'] == places[0] for t in terms):
            return self.terminals_of(places[0])
        if not places and len(terms) == 1:
            return terms
        labels = sorted({self.place_label(p) for p in places} | {self.terminals[t]['name'] for t in terms})
        raise names.Unresolved('place', text, labels)

    def resolve_commodity(self, text):
        items = {k: [c['name']] for k, c in self.commodities.items()}
        found = names.resolve(text, items, 'commodity', normalize=norm_commodity)
        if len(found) != 1:
            raise names.Unresolved('commodity', text, sorted(self.commodities[k]['name'] for k in found))
        return found[0]

    def resolve_system(self, text):
        systems = sorted({p['system'] for p in self.places.values() if p['system']})
        found = names.resolve(text, {s: [s] for s in systems}, 'system')
        if len(found) != 1:
            raise names.Unresolved('system', text, found)
        return found[0]

    def ship(self, text, scu=None, max_box=None, qt_mm=None):
        """R-N6: {"name", "game_key", "cargo_scu", "cargo_how", "max_box", "max_box_how",
        "qt_speed", "qt_how", "qt_drive", "at", "at_how"}; unknown values are None.
        `qt_speed` is in m/s; `qt_mm` (an override) in Mm/s. Raises Unresolved."""
        items = {}
        for k, s in self.ships.items():
            items[k] = [s['name']]
        for s in self.game.store_ships:
            gkey = str(s.get('ship', '')).split(':', 1)[-1]
            rec = next((r for kk, r in self.game.ships.items() if kk.lower() == gkey), None)
            if rec and rec.get('name'):
                short = rec['name'].split(' ', 1)[1] if ' ' in rec['name'] else rec['name']
                items.setdefault(norm(short), [short])
        found = names.resolve(text, items, 'ship', names.SHIP_ALIASES)
        if len(found) != 1:
            raise names.Unresolved('ship', text, sorted(items[k][0] for k in found))
        key = found[0]
        sname = items[key][0]
        recs = self.game.ship_records(sname)
        gkey, rec = recs[0] if recs else (None, None)
        out = {'name': rec['name'] if rec else sname, 'game_key': gkey,
               'cargo_scu': None, 'cargo_how': None, 'max_box': None, 'max_box_how': None,
               'qt_speed': None, 'qt_how': None, 'qt_drive': None, 'at': None, 'at_how': None}
        if rec and isinstance(rec.get('cargo_scu'), (int, float)) and rec['cargo_scu'] > 0:
            out['cargo_scu'], out['cargo_how'] = rec['cargo_scu'], 'game'
        sc = self.ships.get(key) or self.ships.get(norm(out['name']))
        if sc and sc.get('max_box'):
            out['max_box'], out['max_box_how'] = sc['max_box'], 'SCTT'
        st = self.game.store_ship(gkey) if gkey else None
        if st:
            iid, drec = self.game.fitted_drive(st)
            speed = ((drec or {}).get('stats') or {}).get('qt_speed')
            if isinstance(speed, (int, float)) and speed > 0:
                out['qt_speed'], out['qt_how'], out['qt_drive'] = float(speed), 'game', (drec or {}).get('name') or iid
            g = self.game.place_of_slug(st.get('at'))
            if g:
                pk = f"{norm(g['system'])}/{norm(g['name'])}"
                if pk in self.places:
                    out['at'], out['at_how'] = pk, 'store'
        if scu is not None:
            out['cargo_scu'], out['cargo_how'] = scu, '--scu'
        if max_box is not None:
            out['max_box'], out['max_box_how'] = max_box, '--max-box'
        if qt_mm is not None:
            out['qt_speed'], out['qt_how'], out['qt_drive'] = qt_mm * 1e6, '--qt-speed', None
        return out

    def boxes_for(self, terminal, commodity):
        """Box sizes any source gives for a terminal and commodity, or None (R-R2)."""
        for side in ('buy', 'sell'):
            f = self.figures.get((terminal, commodity, side))
            for b in [f['boxes'] if f else None] + [o.get('boxes') for o in (f or {}).get('others', [])]:
                if b:
                    return b
        return None


def _sctt_types(rows):
    out = {}
    for r in rows or []:
        if isinstance(r, dict) and r.get('name'):
            segs = [s.strip() for s in r['name'].split('>')]
            out['>'.join(norm(s) for s in segs)] = (r.get('type'), segs)
    return out


def load(cache_dir, now, max_age_days=30, game=None):
    """The Dataset for the cache in `cache_dir` at the clock `now` (aware UTC). `game` is a
    `game.Tables` (default: the real files, `game.load()`)."""
    tables = game if game is not None else game_mod.load()
    ds = Dataset(now, max_age_days, tables)
    ds.files = cache.file_states(cache_dir, now)
    raw = {name: cache.read(cache_dir, name)[0] for name in cache.FILES}
    data = {name: (obj or {}).get('data') for name, obj in raw.items()}

    # reference lists
    types = _sctt_types(data['sctt_locations.json'])
    for r in data['sctt_ships.json'] or []:
        if isinstance(r, dict) and r.get('name'):
            ds.ships[norm(r['name'])] = {'name': r['name'], 'max_box': r.get('maxBoxSizeInScu')}
    for r in data['sctt_items.json'] or []:
        if isinstance(r, dict) and r.get('name'):
            ds.commodities.setdefault(norm_commodity(r['name']), {
                'key': norm_commodity(r['name']), 'name': r['name'], 'illegal': None, 'volatile': None,
                'uex': None, 'srcs': set()})['srcs'].add('SCTT')
    for r in data['uex_commodities.json'] or []:
        if isinstance(r, dict) and r.get('name'):
            c = ds.commodities.setdefault(norm_commodity(r['name']), {
                'key': norm_commodity(r['name']), 'name': r['name'], 'illegal': None, 'volatile': None,
                'uex': None, 'srcs': set()})
            c['uex'], c['illegal'] = r, bool(r.get('is_illegal'))
            c['volatile'] = bool(r.get('is_volatile_qt') or r.get('is_volatile_time'))
            c['srcs'].add('UEX')
    uex_terms, live_count = {}, {}
    for t in data['uex_terminals.json'] or []:
        if not isinstance(t, dict):
            continue
        pname = t.get('space_station_name') or t.get('outpost_name') or t.get('city_name')
        if not pname or not t.get('star_system_name'):
            continue
        uex_terms[t.get('id')] = (t, pname)
        if t.get('is_available_live') and t.get('type', 'commodity') == 'commodity':
            k = (norm(t['star_system_name']), norm(pname))
            live_count[k] = live_count.get(k, 0) + 1
    multi = {k for k, n in live_count.items() if n > 1}

    counts = {s: {'reports': 0, 'duplicates': 0, 'too_old': 0, 'not_live': 0, 'not_traded': 0,
                  'box_price': 0, 'band': 0, 'unchecked': 0} for s in cache.SOURCES}
    reports = []

    def add(rep, system, place, proper, shop):
        pk = ds.place(system, place, rep['src'], proper)
        if shop and (norm(system), norm(place)) not in multi:
            shop = None
        rep['terminal'] = ds.terminal(pk, shop)
        rep['commodity'] = ds.commodity(rep['commodity_raw'], rep['src'])
        reports.append(rep)

    # SCTT: the deepest prefix typed station or city is the place, the rest the shop (R-N1)
    srows, dups = sources.sctt_reports(data['sctt_listings.json'])
    counts['SCTT']['duplicates'] = dups
    for rep in srows:
        segs = [s.strip() for s in rep['place_raw'].split('>') if s.strip()]
        if not segs:
            continue
        system = segs[0] if len(segs) > 1 else ds.game.system_of(segs[0])
        place, proper, shop = segs[-1], None, None
        for i in range(len(segs), 1, -1):
            ty = types.get('>'.join(norm(s) for s in segs[:i]))
            if ty and ty[0] in STATION_KINDS:
                place, proper, shop = segs[i - 1], ty[1][-1], (' > '.join(segs[i:]) or None)
                break
        else:
            ty = types.get('>'.join(norm(s) for s in segs))
            proper = ty[1][-1] if ty else None
        add(rep, system, place, proper, shop)
    # UEX: the terminal's station, outpost or city is the place; its nickname the shop
    for rep in sources.uex_reports(data['uex_prices.json']):
        t = uex_terms.get(rep.get('terminal_id'))
        if not t or not t[0].get('is_available_live'):
            counts['UEX']['not_live'] += 1
            continue
        term, pname = t
        add(rep, term['star_system_name'], pname, pname, shop_name(term.get('nickname') or term.get('name'), pname))
        tt = ds.terminals[rep['terminal']]
        tt['auto_load'] = bool(term.get('is_auto_load')) or bool(tt['auto_load'])
        mb = term.get('max_container_size')
        if isinstance(mb, int) and mb > 0:
            tt['max_box'] = max(tt['max_box'] or 0, mb)
    # CD: from the last segment to the second, the first that names a known place (R-N1)
    for rep in sources.cd_reports(data['cd_reports.json']):
        segs = [s.strip() for s in rep['place_raw'].split('>') if s.strip()]
        if not segs:
            continue
        if len(segs) > 1 and norm(segs[-1]) == norm(segs[-2]):
            segs = segs[:-1]
        system = segs[0] if len(segs) > 1 else ds.game.system_of(segs[0])
        place, shop = segs[-1], None
        for i in range(len(segs) - 1, 0, -1):
            known = f"{norm(system) or '?'}/{norm(segs[i])}" in ds.places
            if known or (system and ds.game.place(system, segs[i])):
                place, shop = segs[i], (' '.join(segs[i + 1:]) or None)
                break
        add(rep, system, place, place, shop)

    # ages (R-M2) and the misread filter (R-M1)
    limit_h = max_age_days * 24
    by_key, by_cs = {}, {}
    for rep in reports:
        counts[rep['src']]['reports'] += 1
        rep['age_h'] = (now - cache.parse_utc(rep['ts'])).total_seconds() / 3600
        by_key.setdefault((rep['terminal'], rep['commodity'], rep['side']), []).append(rep)
        by_cs.setdefault((rep['commodity'], rep['side']), []).append(rep.get('price'))
    for rep in reports:
        rep['reason'] = rep['why'] = None
        rep['unchecked'] = False
        c = ds.commodities[rep['commodity']]['uex']
        if c and not c.get('is_buyable' if rep['side'] == 'buy' else 'is_sellable', 1):
            rep['reason'] = 'not_traded'
            rep['why'] = 'is_buyable 0' if rep['side'] == 'buy' else 'is_sellable 0'
            continue
        ref = None
        if c:
            ref = c.get('price_buy' if rep['side'] == 'buy' else 'price_sell') or c.get('price_sell') or c.get('price_buy')
        elif len(by_cs[(rep['commodity'], rep['side'])]) >= MEDIAN_MIN:
            ref = median(by_cs[(rep['commodity'], rep['side'])])
        rep['_band_ok'] = not ref or PRICE_BAND[0] <= rep['price'] / ref <= PRICE_BAND[1]
        rep['_ref'] = ref
        rep['unchecked'] = not ref
    for rep in reports:
        if rep['reason']:
            continue
        for o in by_key[(rep['terminal'], rep['commodity'], rep['side'])]:
            if o['src'] == rep['src'] or o['reason'] or not o.get('_band_ok'):
                continue
            r = rep['price'] / o['price']
            b = next((b for b in BOX_SIZES if abs(r - b) / b < BOX_TOL), None)
            if b:
                rep['reason'], rep['why'] = 'box_price', f"{b} x {o['src']}'s {o['price']:,.0f}"
                break
        if not rep['reason'] and not rep['_band_ok']:
            rep['reason'] = 'band'
            rep['why'] = f"{rep['price'] / rep['_ref']:.1f} x the average of {rep['_ref']:,.0f}"
    for rep in reports:
        if rep['reason']:
            counts[rep['src']][rep['reason']] += 1
            ds.left_out.append({'src': rep['src'], 'terminal': rep['terminal'], 'commodity': rep['commodity'],
                                'side': rep['side'], 'price': rep['price'], 'ts_utc': rep['ts'],
                                'reason': rep['reason'], 'why': rep['why']})
        elif rep['age_h'] > limit_h:
            counts[rep['src']]['too_old'] += 1
        elif rep['unchecked']:
            counts[rep['src']]['unchecked'] += 1
    ds.left_out.sort(key=lambda x: (x['terminal'], x['commodity'], x['side'], x['src'], x['ts_utc']))

    # figures (R-M3)
    def order(rep):
        return (rep['ts'], -SRC_ORDER[rep['src']], rep['price'])

    for key, reps in by_key.items():
        good = [r for r in reps if not r['reason']]
        young = sorted((r for r in good if r['age_h'] <= limit_h), key=order, reverse=True)
        target, pool = (ds.figures, young) if young else (ds.old, sorted(good, key=order, reverse=True))
        if not pool:
            continue
        top = pool[0]
        others = []
        for s in sorted(cache.SOURCES, key=SRC_ORDER.get):
            o = next((r for r in pool if r['src'] == s), None)
            if o is not None and s != top['src']:
                others.append({'src': s, 'price': o['price'], 'ts_utc': o['ts'], 'boxes': o['boxes']})
        flags = []
        if any(abs(o['price'] - top['price']) / top['price'] > DIFFER for o in others):
            flags.append('sources differ')
        if top['age_h'] > STALE_H:
            flags.append('stale')
        if top['unchecked']:
            flags.append('unchecked')
        target[key] = {'price': top['price'], 'qty': top['qty'], 'level': top['level'],
                       'level_name': sources.LEVEL_NAMES.get(top['level']), 'boxes': top['boxes'],
                       'ts_utc': top['ts'], 'age_h': round(top['age_h'], 3),
                       'age_mark': 'old' if target is ds.old else age_mark(top['age_h']),
                       'src': top['src'], 'flags': flags, 'others': others, 'demand': top['demand']}
    ds.reports = reports

    # per source state (R-O4) and names one source gives alone (R-N2)
    for s in cache.SOURCES:
        f = ds.files[cache.PRICE_FILE[s]]
        mine = [r['ts'] for r in reports if r['src'] == s]
        ds.sources[s] = {'fetched_utc': f['fetched_utc'], 'reports': len(mine),
                         'newest_utc': max(mine) if mine else None, 'oldest_utc': min(mine) if mine else None,
                         'state': 'missing' if not f['found'] else ('expired' if f['expired'] else 'cached'),
                         'error': None if f['problem'] in (None, 'missing') else f['problem'],
                         'counts': counts[s]}
    named = {}
    for rep in reports:
        named.setdefault(('places', rep['src'], rep['terminal']), 0)
        named[('places', rep['src'], rep['terminal'])] += 1
        named[('commodities', rep['src'], rep['commodity'])] = named.get(('commodities', rep['src'], rep['commodity']), 0) + 1
    for (kind, src, key), n in sorted(named.items()):
        if kind == 'places':
            p = ds.places[ds.terminals[key]['place']]
            if p['srcs'] == {src}:
                label = ds.terminals[key]['name'] + ('' if p['game'] else ' (not in the game table)')
                ds.alone['places'].setdefault(src, {})[label] = n
        elif ds.commodities[key]['srcs'] == {src}:
            ds.alone['commodities'].setdefault(src, {})[ds.commodities[key]['name']] = n
    for p in ds.places.values():
        p['srcs'] = sorted(p['srcs'], key=SRC_ORDER.get)
    for c in ds.commodities.values():
        c['srcs'] = sorted(c['srcs'], key=SRC_ORDER.get)
    return ds
