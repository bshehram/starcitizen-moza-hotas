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
PRICE_BAND = (0.5, 1.5)     # R-M1 (a), D7: UEX's own terminal prices sit at 0.54 to 1.42 x its average
BOX_SIZES = (2, 4, 8, 16, 24, 32)
BOX_TOL = 0.02              # R-M1 (c)
DIGIT_TOL = 0.05            # R-M1 (d): the rest after the first digit, against another report's price
AGREE = 0.10                # R-M1 (e) and R-M5: two prices agree within 10 % of the larger
INDEPENDENT_H = 24          # R-M1 (e): one source's two reports count apart this many hours or more
MEDIAN_MIN = 5              # R-M1: the median rule needs this many reports
DIFFER = 0.15               # R-M3: `sources differ`
CD_LEAD_H = 72              # R-X1 (a): a CargoDeck scan leads only this many hours old or less (CargoDeck's cap)
CD_MOVE = 0.25              # R-X1 (c): ... and within 25 % of the newest other source's report
FRESH_H, STALE_H = 24, 7 * 24
SRC_ORDER = {'SCTT': 0, 'CD': 1, 'UEX': 2}
STATION_KINDS = {'Space station', 'City'}
REASONS = {'not_traded': 'UEX lists it as not traded on that side',
           'digit': 'a digit too many',
           'box_price': "a whole box's price",
           'band': f"outside {PRICE_BAND[0]:g} to {PRICE_BAND[1]:g} x the commodity's average"}


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if not n else (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2)


def age_mark(age_h):
    return 'fresh' if age_h <= FRESH_H else ('stale' if age_h > STALE_H else None)


def digit_rest(price):
    """R-M1 (d): the price as a whole number without its first digit (45,600 -> 5,600), or None
    when that does not count: fewer than two digits, or a second digit of 0."""
    s = str(int(round(price)))
    return None if len(s) < 2 or s[1] == '0' else int(s[1:])


def agree(a, b, tol=AGREE):
    """R-M1 (e) and R-M5: two prices within `tol` (`AGREE`) of the larger of the two."""
    return abs(a - b) <= tol * max(a, b)


def leading(rep, young):
    """R-X1: a passing CargoDeck report not backed by R-M5 leads when (a) it is at most `CD_LEAD_H`
    hours old, (b) another source has a passing report for its terminal, commodity and side inside
    the age limit (`young`, newest first) and the scan is newer than every one of them, and (c) its
    price is within `CD_MOVE` of the newest of them (of the larger of the two prices)."""
    if rep['src'] != 'CD' or rep['age_h'] > CD_LEAD_H or not any(rep is y for y in young):
        return False
    others = [o for o in young if o['src'] != 'CD']
    if not others:
        return False
    t_max = max(o['_t'] for o in others)
    newest = next(o for o in others if o['_t'] == t_max)      # `young` is in a fixed order: ties are stable
    return rep['_t'] > t_max and agree(rep['price'], newest['price'], CD_MOVE)


def refile(ds, reports):
    """R-N1a: an SCTT or CD report on a place's shop-less terminal, where the place has shops, is
    filed at the shop that UEX has a report for of that commodity and side; with several, at the
    one whose UEX price is nearest (ties: the shop's name); with none, it stays. A shop-less
    terminal no report is left on is taken out of the index."""
    shops = {}
    for k in sorted(ds.terminals):
        if ds.terminals[k]['shop']:
            shops.setdefault(ds.terminals[k]['place'], []).append(k)
    uex = {}
    for r in reports:
        if r['src'] == 'UEX':
            uex.setdefault((r['terminal'], r['commodity'], r['side']), []).append(r['price'])
    for r in reports:
        t = ds.terminals[r['terminal']]
        if r['src'] == 'UEX' or t['shop'] or t['place'] not in shops:
            continue
        cands = sorted((min(abs(p - r['price']) for p in uex[(k, r['commodity'], r['side'])]),
                        ds.terminals[k]['shop'].lower(), k)
                       for k in shops[t['place']] if (k, r['commodity'], r['side']) in uex)
        if cands:
            r['terminal'] = cands[0][2]
    used = {r['terminal'] for r in reports}
    for k in [k for k, t in ds.terminals.items() if not t['shop'] and t['place'] in shops and k not in used]:
        del ds.terminals[k]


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
      [{"src", "price", "ts_utc", "boxes", "unconfirmed"}], "demand"}. The figure is the newest report
      that passed R-M1 and that another source backs (R-M5: UEX's, or one of another source within
      `AGREE`); with none backed, the newest, flagged `unconfirmed`. A CargoDeck scan that leads
      (R-X1, `leading`: at most `CD_LEAD_H` old, newer than every other source's report, within
      `CD_MOVE` of the newest of them) counts as backed, and a figure taken from it is flagged `one
      scan`, never `unconfirmed`. `flags` may hold `sources differ`, `stale`, `unchecked`,
      `unconfirmed`, `one scan` and `off average` (R-M1 (e)), in that order (R-X2). `others`: each
      other source's newest, and the newer report passed over as not backed (R-M3).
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
        `qt_speed` is in m/s; `qt_mm` (an override) in Mm/s. Raises Unresolved.

        Which ship `text` is (T950), by the first of four rules that finds one:
        1. a class key of the game's ship table (`DRAK_Golem_OX`), whole, letter case aside: that record;
        2. a name of that table, maker and model (`Drake Golem OX`, what the dashboard sends), whole
           after `norm`: the first record of that name in `game.ship_records`' order;
        3. R-N5 over the reader's own list, sc-trade.tools' ships and the store's (`ox`, `golem ox`), as
           before T950;
        4. when 3 finds nothing: a model name of the table (`Avenger Stalker`, the name without its first
           word), whole after `norm`.
        Rules 1, 2 and 4 never take a prefix or a part of a name, and a leading "the" is dropped as in
        R-N5a; a text that is two ships (two makers' `Blade`) is refused with both names, never a pick.
        A ship found by 1, 2 or 4 takes sc-trade.tools' largest box by its model name only when no other
        ship of the table has that model name, else by its whole name."""
        gkey, rec = self._game_ship(text, model=False)
        if rec is None:
            items = {}
            for k, s in self.ships.items():
                items[k] = [s['name']]
            for s in self.game.store_ships:
                skey = str(s.get('ship', '')).split(':', 1)[-1]
                srec = next((r for kk, r in self.game.ships.items() if kk.lower() == skey), None)
                if srec and srec.get('name'):
                    short = game_mod.model_name(srec['name'])
                    items.setdefault(norm(short), [short])
            try:
                found = names.resolve(text, items, 'ship', names.SHIP_ALIASES)
            except names.Unresolved:
                gkey, rec = self._game_ship(text, model=True)
                if rec is None:
                    raise
            else:
                if len(found) != 1:
                    raise names.Unresolved('ship', text, sorted(items[k][0] for k in found))
        if rec is not None:
            short = game_mod.model_name(rec['name'])
            key = norm(short) if len(self.game.ship_names(short, model=True)) == 1 else None
            sname = rec['name']
        else:
            key = found[0]
            sname = items[key][0]
            recs = self.game.ship_records(sname)
            gkey, rec = recs[0] if recs else (None, None)
        out = {'name': rec['name'] if rec else sname, 'game_key': gkey,
               'cargo_scu': None, 'cargo_how': None, 'max_box': None, 'max_box_how': None,
               'qt_speed': None, 'qt_how': None, 'qt_drive': None, 'at': None, 'at_how': None}
        if rec and isinstance(rec.get('cargo_scu'), (int, float)) and rec['cargo_scu'] > 0:
            out['cargo_scu'], out['cargo_how'] = rec['cargo_scu'], 'game'
        sc = (self.ships.get(key) if key else None) or self.ships.get(norm(out['name']))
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

    def _game_ship(self, text, model):
        """T950's rules 1 and 2 (`model` False) or 4 (`model` True) of `ship`: (class key, record), or
        (None, None) when the rule finds no ship. Raises Unresolved when it finds two or more."""
        if not model:
            keys = self.game.ship_keys(text)
            if len(keys) > 1:
                raise names.Unresolved('ship', text, keys)
            if keys:
                return keys[0], self.game.ships[keys[0]]
        full = self.game.ship_names(names.drop_the(text), model=model)
        if len(full) > 1:
            raise names.Unresolved('ship', text, full)
        if not full:
            return None, None
        return self.game.ship_records(full[0], whole=True)[0]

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

    counts = {s: {'reports': 0, 'duplicates': 0, 'too_old': 0, 'not_live': 0, 'not_traded': 0, 'digit': 0,
                  'box_price': 0, 'band': 0, 'unchecked': 0} for s in cache.SOURCES}
    reports = []

    def add(rep, system, place, proper, shop):
        pk = ds.place(system, place, rep['src'], proper)
        if shop and (norm(system), norm(place)) not in multi:
            shop = None
        rep['terminal'] = ds.terminal(pk, shop)
        rep['commodity'] = ds.commodity(rep['commodity_raw'], rep['src'])
        reports.append(rep)

    # SCTT: the deepest prefix typed station or city is the place, the rest the shop (R-N1); a
    # one-segment path takes its system from the site's own place list when one entry ends in that
    # name (R-N1b), else from the game table
    last_of = {}
    for _ty, lsegs in types.values():
        if len(lsegs) > 1:
            last_of.setdefault(norm(lsegs[-1]), []).append(lsegs)
    srows, dups = sources.sctt_reports(data['sctt_listings.json'])
    counts['SCTT']['duplicates'] = dups
    for rep in srows:
        segs = [s.strip() for s in rep['place_raw'].split('>') if s.strip()]
        if not segs:
            continue
        hits = last_of.get(norm(segs[0]), []) if len(segs) == 1 else []
        system = segs[0] if len(segs) > 1 else (hits[0][0] if len(hits) == 1 else ds.game.system_of(segs[0]))
        place, proper, shop = segs[-1], (hits[0][-1] if len(hits) == 1 else None), None
        for i in range(len(segs), 1, -1):
            ty = types.get('>'.join(norm(s) for s in segs[:i]))
            if ty and ty[0] in STATION_KINDS:
                place, proper, shop = segs[i - 1], ty[1][-1], (' > '.join(segs[i:]) or None)
                break
        else:
            ty = types.get('>'.join(norm(s) for s in segs))
            proper = ty[1][-1] if ty else proper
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

    # a report that names no shop joins its place's shop (R-N1a), before ages and the filter
    refile(ds, reports)

    # ages (R-M2) and the misread filter (R-M1): (b), (d), (c), then (a) unless (e)
    limit_h = max_age_days * 24
    lo, hi = PRICE_BAND
    by_key, by_cs = {}, {}
    for rep in reports:
        counts[rep['src']]['reports'] += 1
        rep['_t'] = cache.parse_utc(rep['ts'])
        rep['age_h'] = (now - rep['_t']).total_seconds() / 3600
        by_key.setdefault((rep['terminal'], rep['commodity'], rep['side']), []).append(rep)
        by_cs.setdefault((rep['commodity'], rep['side']), []).append(rep.get('price'))

    def siblings(rep):
        return [o for o in by_key[(rep['terminal'], rep['commodity'], rep['side'])] if o is not rep]

    for rep in reports:
        rep['reason'] = rep['why'] = None
        rep['unchecked'] = rep['off_average'] = False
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
        rep['_band_ok'] = not ref or lo <= rep['price'] / ref <= hi
        rep['_ref'] = ref
        rep['unchecked'] = not ref
    for rep in reports:          # (d) a digit read in front: beside the true price, or the rest in the band
        q = None if rep['reason'] else digit_rest(rep['price'])
        if q is None:
            continue
        beside = any(abs(q - o['price']) <= DIGIT_TOL * o['price'] for o in siblings(rep))
        ref = rep['_ref']
        if beside or (ref and rep['price'] / ref > hi and lo <= q / ref <= hi):
            rep['reason'], rep['why'] = 'digit', f'a digit in front of {q:,}'
    for rep in reports:          # (c) a whole box's price of another source's passing price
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
    for rep in reports:          # (a) the band, unless (e) an independent report at the terminal agrees
        if rep['reason'] or rep['_band_ok']:
            continue
        if any(o['reason'] not in ('not_traded', 'digit', 'box_price') and agree(rep['price'], o['price']) and
               (o['src'] != rep['src'] or abs((o['_t'] - rep['_t']).total_seconds()) >= INDEPENDENT_H * 3600)
               for o in siblings(rep)):
            rep['off_average'] = True
            continue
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

    # backed (R-M5) and the figures (R-M3): the newest backed report, else the newest, `unconfirmed`
    def order(rep):
        return (rep['ts'], -SRC_ORDER[rep['src']], rep['price'])

    for key, reps in by_key.items():
        good = [r for r in reps if not r['reason']]
        young = sorted((r for r in good if r['age_h'] <= limit_h), key=order, reverse=True)
        for r in good:
            r['backed'] = r['src'] == 'UEX' or any(o['src'] != r['src'] and agree(r['price'], o['price'])
                                                   for o in young)
            r['one_scan'] = not r['backed'] and leading(r, young)       # R-X1, tried after R-M5's 10 %
            r['backed'] = r['backed'] or r['one_scan']
        target, pool = (ds.figures, young) if young else (ds.old, sorted(good, key=order, reverse=True))
        if not pool:
            continue
        top = next((r for r in pool if r['backed']), pool[0])
        beside = [next((r for r in pool if r['src'] == s), None) for s in cache.SOURCES if s != top['src']]
        if pool[0] is not top:
            beside.append(pool[0])          # the newer report passed over as not backed
        beside = sorted(sorted({id(r): r for r in beside if r is not None}.values(), key=order, reverse=True),
                        key=lambda r: SRC_ORDER[r['src']])
        others = [{'src': o['src'], 'price': o['price'], 'ts_utc': o['ts'], 'boxes': o['boxes'],
                   'unconfirmed': not o['backed']} for o in beside]
        flags = []
        if any(abs(o['price'] - top['price']) / top['price'] > DIFFER for o in others):
            flags.append('sources differ')
        if top['age_h'] > STALE_H:
            flags.append('stale')
        if top['unchecked']:
            flags.append('unchecked')
        if not top['backed']:
            flags.append('unconfirmed')
        if top['one_scan']:
            flags.append('one scan')
        if top['off_average']:
            flags.append('off average')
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
