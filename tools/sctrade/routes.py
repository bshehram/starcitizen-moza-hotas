"""Trade routes: legs, two-leg circuits, distances and minutes (plan T931 section 5.4, R-R1 to R-R8).

`build(dataset, ship, start, options) -> dict` is the seam with `trade.py` (R-C3; the shapes of
`ship`, `start` and `options` are in `trade.py`'s docstring). The result is R-O4's object without
the keys `trade.py` sets (`command`, `args`, `generated_utc`, `sources`, `warnings`, `data_line`):
`rows` (the shown one-leg rows, then the shown circuits; each row's `kind` is `leg` or `circuit`),
`totals`, `left_out`, `time_model`, and what `render_routes.text` prints in the header (`ship`,
`start`, `options`, `max_age_days`). Unknown is None (null), never 0 or a guess (R-O3).

What a leg is (R-R1, R-R2): buy a commodity at terminal A (a `buy` figure), sell it at terminal B
(a `sell` figure) of another place, both places in the chosen systems, the sell price above the buy
price. Left out and counted unless asked for: illegal commodities and those of unknown legality
(`--illegal`); a buy or sell figure that is `unconfirmed`, one report that no other source backs
(`--unconfirmed`, R-R1 as amended by review T935, the user's choice of Dec 16; with it the leg is
flagged `unconfirmed`); a buy figure with stock 0 or level 1, a sell figure at level 7 (`--any-stock`).
Always left out and counted: a leg whose smallest known box is larger than the ship's largest box
(`box_too_big`), and one the budget cannot buy one SCU of (`budget`). Left out when asked, after
all of those (plan T938 R-A1, R-A2; each leg counted once, under the first that applies): with
`auto_load`, a leg whose buy or sell terminal UEX does not mark `is_auto_load` (false or no record,
`manual_load`); with `stations_only`, one with an end at a place whose kind does not dock like a
station (`STOP_KINDS` gives it no `STATION_MIN`: an outpost, a point of interest, a place of unknown
kind; `not_station`). A circuit is made of listed legs only, so it passes both at all its terminals.
A leg is flagged `manual load` when either terminal is not auto-load, `auto-load ?` when either has
no record and neither is manual (R-A3), and `one scan` when either figure rests on a leading
CargoDeck scan (R-X3; such a leg is listed by default). Its `auto_load` is [buy end, sell end],
each true, false or None (R-A4). No fee and no fuel is taken off a profit (R-A5); since T1079 each leg
and row has `loading_fee`, the kiosks' fee for both ends, an estimate from the game's own figures
(`fees.py`: {"buy", "sell", "total", "box"} on a leg, the sum or None on a row), in the largest boxes of
the commodity that the ship and both terminals take.

Distance and minutes (R-R3, R-R4), every constant from `model.TIME_MODEL` (all assumed, T088's
estimates, never timed in flight):
- One system: the straight line between the two places' game positions; `~` (how `body`) when
  either position is its body's. Two places on one body, both with only the body's position: no
  distance (how `same body`), the flight takes `SAME_BODY_MIN`.
- Another system: the fewest jumps through the gateways of the game table (kind `gateway`, named
  "<System> Gateway"); the line from the place to the gateway toward the next system, between the
  two gateways of each system passed through, and from the arrival gateway to the place. Each
  jump adds `JUMP_MIN` and one arrival and one departure at a gateway (`STATION_MIN` each).
- A quantum leg (one straight line) takes distance / quantum speed + `QT_JUMP_MIN`. Every trip adds
  one departure and one arrival: `STATION_MIN` at a station, landing zone, city, gateway or
  asteroid base [assumed: an asteroid base docks like a station], `SURFACE_MIN` at an outpost or a
  point of interest, unknown (so the minutes are `?`) at a place of another kind or none.
- Loading or unloading at a terminal: `AUTOLOAD_MIN` where UEX marks it `is_auto_load`, else
  `MANUAL_BASE_MIN` + `PER_BOX_MIN` a box, boxes = ceil(load / the largest box size the leg's
  commodity comes in that both the ship and the terminal take; `UNKNOWN_BOXES` when no size is
  known).
- A missing position or speed makes the distance or the minutes, and so the profit an hour, None.

One leg's minutes (R-R5): start to A, load, A to B, unload. A circuit (R-R6): leg 1 A to B, then
leg 2 buys at B (any shop there) or at a third place C and sells at A (any shop there); its lap is
A, B, (C,) A with no start trip, and the row gives the start's minutes to A once. For circuits,
each (buy terminal, sell terminal) pair keeps its best commodity by profit (ties: the name). A lap
of two places is the same lap from either end: it is kept once, from the end nearer the start.
With no start (`start` None, `routes --no-start`, plan T943 R-T4) a leg's minutes are A to B with
its loading alone, `start_minutes` is None on every row, such a lap is kept from the end whose
names sort first, and the result's `start` is None.

The filters' rules are functions `market` uses too: `legality`, `confirmed_ok`, `auto_load_end`,
`station_end` (plan T943 R-T1: one rule, not a copy).

Order (R-R7, R-R8): `--sort hour` by profit an hour (rows whose minutes are `?` last, by profit),
`--sort profit` by profit; every tie breaks on the names, so the same inputs give the same bytes.
"""
import math
from collections import deque

from . import fees, render
from .model import TIME_MODEL
from .names import norm

STOP_KINDS = {'station': 'STATION_MIN', 'landing zone': 'STATION_MIN', 'city': 'STATION_MIN',
              'gateway': 'STATION_MIN', 'asteroid base': 'STATION_MIN',
              'outpost': 'SURFACE_MIN', 'point of interest': 'SURFACE_MIN'}
FLAG_ORDER = ('illegal', 'legality ?', 'unconfirmed', 'one scan', 'stock 0?', 'stock empty', 'buyer full', 'box ?',
              'manual load', 'auto-load ?', 'nearly full', 'stale', 'sources differ', 'unchecked', 'volatile',
              'room ?', 'load > demand')
LEFT_KEYS = ('misreads', 'illegal', 'unknown_legality', 'unconfirmed', 'no_stock', 'box_too_big', 'budget',
             'manual_load', 'not_station')


def is_station(place):
    """R-A2: a place whose kind docks like a station (`STOP_KINDS` maps it to `STATION_MIN`)."""
    return STOP_KINDS.get((place or {}).get('kind')) == 'STATION_MIN'


def legality(commodity, opts):
    """R-R1's legality rule for one commodity (a `Dataset.commodities` entry): (left-out key, flag).
    Legal: (None, None). Illegal or of unknown legality: left out as `illegal` or `unknown_legality`
    unless `opts['illegal']`, then kept with the flag `illegal` or `legality ?`. `market` uses it too."""
    if commodity['illegal'] is False:
        return None, None
    if not opts.get('illegal'):
        return ('illegal' if commodity['illegal'] else 'unknown_legality'), None
    return None, ('illegal' if commodity['illegal'] else 'legality ?')


def confirmed_ok(fig, opts):
    """R-R1 (the user's choice of Dec 16): a figure flagged `unconfirmed` counts only with
    `opts['unconfirmed']`. `market` uses it too."""
    return 'unconfirmed' not in fig['flags'] or bool(opts.get('unconfirmed'))


def auto_load_end(terminal):
    """R-A1 at one end: UEX marks the terminal auto-loading (true; false or unknown is not)."""
    return terminal['auto_load'] is True


def station_end(ds, terminal):
    """R-A2 at one end: the terminal's place docks like a station (`is_station`)."""
    return is_station(ds.places[terminal['place']])


def stop_min(place):
    """The minutes of one departure from or arrival at `place`, or None for an unknown kind."""
    k = STOP_KINDS.get((place or {}).get('kind'))
    return TIME_MODEL[k] if k else None


def gateways(game):
    """{system (normalized): {next system (normalized): the gateway's pos or None}} from the game
    table's places of kind `gateway` named "<System> Gateway"."""
    out = {}
    for p in game.places.values():
        name = str(p.get('name') or '')
        if p.get('kind') != 'gateway' or not p.get('system') or not name.lower().endswith(' gateway'):
            continue
        out.setdefault(norm(p['system']), {})[norm(name[:-len(' gateway')])] = p.get('pos')
    return out


def system_path(gw, a, b):
    """The systems from `a` to `b` (normalized names) by the fewest jumps, or None. Ties break on
    the names (neighbors are visited in sorted order)."""
    if a == b:
        return [a]
    seen, todo = {a: None}, deque([a])
    while todo:
        s = todo.popleft()
        for n in sorted(gw.get(s, {})):
            if n not in seen and s in gw.get(n, {}):
                seen[n] = s
                if n == b:
                    path = [b]
                    while seen[path[-1]] is not None:
                        path.append(seen[path[-1]])
                    return path[::-1]
                todo.append(n)
    return None


class Geo:
    """Trips between places, cached: {"distance_m", "how", "jumps", "minutes"}."""

    def __init__(self, ds, speed):
        self.ds, self.speed, self.gw, self.cache = ds, speed, gateways(ds.game), {}

    def fly(self, meters):
        return meters / self.speed / 60 + TIME_MODEL['QT_JUMP_MIN'] if self.speed else None

    def trip(self, a_key, b_key):
        k = (a_key, b_key)
        if k not in self.cache:
            self.cache[k] = self._trip(a_key, b_key)
        return self.cache[k]

    def _trip(self, a_key, b_key):
        if a_key == b_key:
            return {'distance_m': 0.0, 'how': 'pos', 'jumps': 0, 'minutes': 0.0}
        a, b = self.ds.places[a_key], self.ds.places[b_key]
        out = {'distance_m': None, 'how': None, 'jumps': 0, 'minutes': None}
        fly = None
        if not a['system'] or not b['system']:
            pass
        elif norm(a['system']) == norm(b['system']):
            if (a['pos_how'] == 'body' and b['pos_how'] == 'body' and a['body']
                    and norm(a['body']) == norm(b['body'])):
                out['how'], fly = 'same body', TIME_MODEL['SAME_BODY_MIN']
            elif a['pos'] and b['pos']:
                d = math.dist(a['pos'], b['pos'])
                out['distance_m'] = d
                out['how'] = 'body' if 'body' in (a['pos_how'], b['pos_how']) else 'pos'
                fly = self.fly(d)
        else:
            path = system_path(self.gw, norm(a['system']), norm(b['system']))
            if path:
                out['jumps'] = len(path) - 1
                points = [a['pos']]
                for i, s in enumerate(path):
                    if i > 0:
                        points.append(self.gw.get(s, {}).get(path[i - 1]))     # arrival gateway
                    if i < len(path) - 1:
                        points.append(self.gw.get(s, {}).get(path[i + 1]))     # departure gateway
                points.append(b['pos'])
                if all(points):
                    segs = [math.dist(points[i], points[i + 1]) for i in range(0, len(points), 2)]
                    out['distance_m'] = sum(segs)
                    out['how'] = 'body' if 'body' in (a['pos_how'], b['pos_how']) else 'pos'
                    if self.speed:
                        jumps = out['jumps']
                        fly = (sum(self.fly(s) for s in segs)
                               + jumps * (TIME_MODEL['JUMP_MIN'] + 2 * TIME_MODEL['STATION_MIN']))
        dep, arr = stop_min(a), stop_min(b)
        if fly is not None and dep is not None and arr is not None:
            out['minutes'] = dep + fly + arr
        return out


def box_for(sizes, *limits):
    """The largest box size in `sizes` no larger than every known limit, or the smallest known limit
    when `sizes` is unknown; None when nothing is known or no size fits."""
    known = [x for x in limits if x]
    lim = min(known) if known else None
    if sizes:
        fit = [s for s in sizes if lim is None or s <= lim]
        return max(fit) if fit else None
    return lim


def handle_min(terminal, load, sizes, ship_box):
    """Minutes to load or unload `load` SCU at `terminal` (R-R4)."""
    if terminal.get('auto_load'):
        return TIME_MODEL['AUTOLOAD_MIN']
    box = box_for(sizes, ship_box, terminal.get('max_box'))
    n = math.ceil(load / box) if box else TIME_MODEL['UNKNOWN_BOXES']
    return TIME_MODEL['MANUAL_BASE_MIN'] + TIME_MODEL['PER_BOX_MIN'] * n


def ordered(flags):
    s = set(flags)
    return [f for f in FLAG_ORDER if f in s]


def add(*xs):
    return None if any(x is None for x in xs) else sum(xs)


def per_hour(profit, minutes):
    return profit / minutes * 60 if minutes else None


def candidate_legs(ds, ship, systems, opts, geo, left):
    """Every leg of R-R1 and R-R2 in the chosen systems, with what was left out counted in `left`."""
    buys, sells = {}, {}
    for (t, c, side), f in ds.figures.items():
        p = ds.places[ds.terminals[t]['place']]
        if p['system'] in systems:
            (buys if side == 'buy' else sells).setdefault(c, []).append((t, f))
    budget, ship_box, scu = opts.get('budget'), ship.get('max_box'), ship['cargo_scu']
    legs = []
    for c in sorted(buys):
        com = ds.commodities[c]
        for tb, fb in sorted(buys[c], key=lambda x: x[0]):
            for ts, fs in sorted(sells.get(c, []), key=lambda x: x[0]):
                ta_, tb_ = ds.terminals[tb], ds.terminals[ts]
                if ta_['place'] == tb_['place'] or not fs['price'] > fb['price']:
                    continue
                flags = []
                out, flag = legality(com, opts)
                if out:
                    left[out] += 1
                    continue
                if flag:
                    flags.append(flag)
                if not (confirmed_ok(fb, opts) and confirmed_ok(fs, opts)):
                    left['unconfirmed'] += 1
                    continue
                if 'unconfirmed' in fb['flags'] or 'unconfirmed' in fs['flags']:
                    flags.append('unconfirmed')
                no_stock = fb['qty'] == 0 or fb['level'] == 1 or fs['level'] == 7
                if no_stock and not opts.get('any_stock'):
                    left['no_stock'] += 1
                    continue
                flags += ['stock 0?'] if fb['qty'] == 0 else []
                flags += ['stock empty'] if fb['level'] == 1 else []
                flags += ['buyer full'] if fs['level'] == 7 else []
                sizes = fb['boxes'] or ds.boxes_for(tb, c)
                if sizes and ship_box and min(sizes) > ship_box:
                    left['box_too_big'] += 1
                    continue
                load = scu
                if isinstance(fb['qty'], (int, float)) and fb['qty'] > 0:
                    load = min(load, fb['qty'])
                if budget is not None:
                    load = min(load, math.floor(budget / fb['price']))
                load = int(load)
                if load < 1:
                    left['budget'] += 1
                    continue
                ends = [ta_['auto_load'], tb_['auto_load']]
                if opts.get('auto_load') and not (auto_load_end(ta_) and auto_load_end(tb_)):    # R-A1
                    left['manual_load'] += 1
                    continue
                if opts.get('stations_only') and not (station_end(ds, ta_) and station_end(ds, tb_)):  # R-A2
                    left['not_station'] += 1
                    continue
                if 'one scan' in fb['flags'] or 'one scan' in fs['flags']:              # R-X3
                    flags.append('one scan')
                if not sizes:
                    flags.append('box ?')
                if False in ends:                                                       # R-A3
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
                if not fs['demand']:        # R-R2a: a demand of 0 is not reported, like a stock of 0
                    flags.append('room ?')
                elif fs['demand'] < load:
                    flags.append('load > demand')
                trip = geo.trip(ta_['place'], tb_['place'])
                handling = (handle_min(ta_, load, sizes, ship_box) + handle_min(tb_, load, sizes, ship_box))
                legs.append({'buy_t': tb, 'sell_t': ts, 'c': c, 'fb': fb, 'fs': fs, 'load': load, 'auto_load': ends,
                             'profit': load * (fs['price'] - fb['price']), 'sizes': sizes,
                             'fee': fees.trip(load, box_for(sizes, ship_box, ta_.get('max_box')),
                                              box_for(sizes, ship_box, tb_.get('max_box')), ends),
                             'flags': ordered(flags), 'trip': trip, 'minutes': add(trip['minutes'], handling)})
    return legs


def leg_json(ds, leg):
    def side(t, f):
        out = {'terminal': ds.terminals[t]['name'], 'system': ds.places[ds.terminals[t]['place']]['system']}
        out.update(render.figure_json(f))
        return out
    d = leg['trip']['distance_m']
    return {'commodity': ds.commodities[leg['c']]['name'], 'buy': side(leg['buy_t'], leg['fb']),
            'sell': side(leg['sell_t'], leg['fs']), 'load': leg['load'], 'profit': leg['profit'],
            'distance_m': None if d is None else round(d), 'distance_how': leg['trip']['how'],
            'jumps': leg['trip']['jumps'], 'minutes': rnd(leg['minutes']), 'flags': list(leg['flags']),
            'auto_load': list(leg['auto_load']), 'loading_fee': dict(leg['fee'])}


def rnd(x, n=2):
    return None if x is None else round(x, n)


def sort_key(pph, profit, by, names):
    """R-R7 and R-R8: by profit an hour (unknown last) or by profit, then the names."""
    pph = None if pph is None else round(pph)
    hour = (pph is None, -(pph or 0))
    return ((hour + (-profit,)) if by == 'hour' else ((-profit,) + hour)) + tuple(names)


def build(ds, ship, start, options):
    systems = set(options.get('systems') or [])
    left = {k: 0 for k in LEFT_KEYS}
    geo = Geo(ds, ship.get('qt_speed'))
    legs = candidate_legs(ds, ship, systems, options, geo, left)
    left['misreads'] = sum(1 for x in ds.left_out
                           if ds.places[ds.terminals[x['terminal']]['place']]['system'] in systems)
    s_key, by, top = (start or {}).get('place'), options.get('sort') or 'hour', options.get('top') or 10
    legs_opt = options.get('legs') or 'both'
    tname = lambda t: ds.terminals[t]['name']             # noqa: E731
    cname = lambda c: ds.commodities[c]['name']           # noqa: E731
    place_of = lambda t: ds.terminals[t]['place']         # noqa: E731
    to_start = lambda p: geo.trip(s_key, p)['minutes'] if s_key else None     # noqa: E731  (T943 R-T4)

    one = []
    for leg in legs:
        st = to_start(place_of(leg['buy_t']))
        minutes = add(st, leg['minutes']) if s_key else leg['minutes']      # --no-start: no trip to A
        names = (tname(leg['buy_t']), tname(leg['sell_t']), cname(leg['c']))
        one.append((sort_key(per_hour(leg['profit'], minutes), leg['profit'], by, names), leg, st, minutes))
    one.sort(key=lambda x: x[0])

    best = {}
    for leg in legs:
        k = (leg['buy_t'], leg['sell_t'])
        if k not in best or (-leg['profit'], cname(leg['c'])) < (-best[k]['profit'], cname(best[k]['c'])):
            best[k] = leg
    selling_at = {}
    for k in sorted(best):
        selling_at.setdefault(place_of(best[k]['sell_t']), []).append(best[k])
    laps = {}
    if legs_opt in ('2', 'both'):
        for k in sorted(best):
            l1 = best[k]
            a, b = place_of(l1['buy_t']), place_of(l1['sell_t'])
            st = to_start(a)
            for l2 in selling_at.get(a, []):
                x = place_of(l2['buy_t'])
                lap = add(l1['minutes'], 0.0 if x == b else geo.trip(b, x)['minutes'], l2['minutes'])
                names = (tname(l1['buy_t']), tname(l1['sell_t']), tname(l2['buy_t']), tname(l2['sell_t']),
                         cname(l1['c']), cname(l2['c']))
                key = (frozenset((id(l1), id(l2))),) if x == b else (id(l1), id(l2))
                rank = (st is None, st or 0.0) + names
                if key not in laps or rank < laps[key][0]:
                    laps[key] = (rank, names, l1, l2, x, lap, st)
    circ = sorted(((sort_key(per_hour(l1['profit'] + l2['profit'], lap), l1['profit'] + l2['profit'], by, names),
                    l1, l2, x, lap, st) for _, names, l1, l2, x, lap, st in laps.values()), key=lambda x: x[0])

    shown = []
    if legs_opt in ('1', 'both'):
        for _, leg, st, minutes in one[:top]:
            shown.append({'kind': 'leg', 'legs': [leg_json(ds, leg)], 'profit': leg['profit'],
                          'minutes': rnd(minutes), 'profit_per_hour': rnd(per_hour(leg['profit'], minutes), 0),
                          'start_minutes': rnd(st), 'flags': list(leg['flags']), 'loading_fee': fees.whole([leg['fee']])})
    if legs_opt in ('2', 'both'):
        for _, l1, l2, x, lap, st in circ[:top]:
            profit = l1['profit'] + l2['profit']
            row = {'kind': 'circuit', 'legs': [leg_json(ds, l1), leg_json(ds, l2)], 'profit': profit,
                   'minutes': rnd(lap), 'profit_per_hour': rnd(per_hour(profit, lap), 0),
                   'start_minutes': rnd(st), 'flags': ordered(l1['flags'] + l2['flags']),
                   'loading_fee': fees.whole([l1['fee'], l2['fee']])}
            row['legs'][1]['via'] = None if x == place_of(l1['sell_t']) else ds.places[x]['name']
            shown.append(row)
    sp = ds.places[s_key] if s_key else None
    return {'rows': shown,
            'totals': {'one_leg': len(one) if legs_opt in ('1', 'both') else None,
                       'circuits': len(circ) if legs_opt in ('2', 'both') else None},
            'left_out': left, 'time_model': dict(TIME_MODEL),
            'ship': dict(ship), 'start': None if sp is None else {
                'place': s_key, 'name': start.get('name') or sp['name'], 'system': sp['system'],
                'how': start.get('how')},
            'options': {'budget': options.get('budget'), 'systems': sorted(systems), 'legs': legs_opt,
                        'sort': by, 'top': top, 'illegal': bool(options.get('illegal')),
                        'any_stock': bool(options.get('any_stock')),
                        'unconfirmed': bool(options.get('unconfirmed')),
                        'auto_load': bool(options.get('auto_load')),
                        'stations_only': bool(options.get('stations_only'))},
            'max_age_days': ds.max_age_days}
