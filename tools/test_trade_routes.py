"""Tests of `routes` (plan T931 stage B: R-R1 to R-R8, R-N6 and R-N7 as routes uses them, R-O1 to
R-O4 and R-O6 for the route tables). Run from the project root:

    python -B -m unittest discover -s tools -p "test_trade_routes.py"

Every test runs offline on the invented fixture `tools/trade_fixture/` (or a temporary copy of it
with a row added), with the clock fixed by `--now` and local times in a fixed UTC-8 zone: no socket,
no `guide/data/`, no `dashboard/data/` (R-T3). The two route tables pinned byte for byte are
`tools/trade_fixture/expected/routes_default.txt` and `routes_legs1_profit_budget_all.txt`
(written by the tool and read by eye; `.claude/scbot/notes/T933/make_expected.py` rewrites them).
The hand-computed routes (review item 11) take every figure from the fixture's positions and the
time model's minutes as literals, so a change to either is a change the test sees.
"""
import datetime as dt
import io
import json
import math
import re
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import trade  # noqa: E402
from sctrade import cache, game, model, routes  # noqa: E402

FIXTURE = TOOLS / 'trade_fixture'
CACHE = FIXTURE / 'cache'
GAME = FIXTURE / 'game'
EXPECTED = FIXTURE / 'expected'
NOW = '2026-12-16T03:00:00Z'
TZ = dt.timezone(dt.timedelta(hours=-8))
PINNED = {
    'routes_default.txt': ['routes', '--ship', 'ox'],
    'routes_legs1_profit_budget_all.txt': ['routes', '--ship', 'ox', '--legs', '1', '--sort', 'profit',
                                           '--budget', '100000', '--systems', 'all'],
}
PLAYER_NAMES = ('Fixture Pilot One', 'fixture_user_one')
SPEED = 240e6                      # the fixture store's Colossus, m/s (ship_components.json)


def run(argv, cache_dir=CACHE, game_dir=GAME, store=GAME / 'state.json', now=NOW):
    """trade.py in process, offline, on the fixture: (exit code, stdout). `routes` runs with `--no-cd`
    (the reader's own tables, as before plan T938 stage 3) unless the test names `--cd-file`."""
    buf = io.StringIO()
    if argv and argv[0] == 'routes' and '--cd-file' not in argv and '--no-cd' not in argv:
        argv = list(argv) + ['--no-cd']
    code = trade.main(list(argv) + ['--offline', '--cache', str(cache_dir), '--now', now,
                                    '--game-dir', str(game_dir), '--store', str(store)], tz=TZ, out=buf)
    return code, buf.getvalue()


def run_json(argv, **kw):
    code, out = run(list(argv) + ['--json'], **kw)
    return code, json.loads(out)


def leg_rows(doc):
    return [r for r in doc['rows'] if r['kind'] == 'leg']


def find_leg(doc, buy, sell, commodity):
    for r in leg_rows(doc):
        leg = r['legs'][0]
        if (leg['buy']['terminal'], leg['sell']['terminal'], leg['commodity']) == (buy, sell, commodity):
            return r
    return None


def dataset(cache_dir=CACHE, game_dir=GAME, store=GAME / 'state.json'):
    t = game.load_paths(game.paths(game_dir, store))
    return model.load(cache_dir, cache.parse_utc(NOW), 30, game=t)


class Temp(unittest.TestCase):
    """A temporary copy of the fixture's cache and game folders."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='trade_routes_'))
        self.cache = self.tmp / 'cache'
        self.game = self.tmp / 'game'
        shutil.copytree(CACHE, self.cache)
        shutil.copytree(GAME, self.game)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def edit(self, path, fn):
        doc = json.loads(path.read_text(encoding='utf-8'))
        fn(doc)
        path.write_text(json.dumps(doc), encoding='utf-8')


class Pinned(unittest.TestCase):
    def test_R_R8_pinned_tables_byte_for_byte_twice(self):
        for name, argv in PINNED.items():
            want = (EXPECTED / name).read_bytes().decode('utf-8')
            for _ in range(2):
                code, out = run(argv)
                self.assertEqual(code, 0, name)
                self.assertEqual(out, want, name)

    def test_R_R8_json_same_bytes_twice(self):
        argv = ['routes', '--ship', 'ox', '--systems', 'all', '--illegal', '--any-stock', '--json']
        self.assertEqual(run(argv)[1], run(argv)[1])

    def test_R_O4_json_shape(self):
        code, doc = run_json(['routes', '--ship', 'ox', '--systems', 'all'])
        self.assertEqual(code, 0)
        for k in ('command', 'args', 'generated_utc', 'sources', 'warnings', 'rows', 'left_out', 'time_model'):
            self.assertIn(k, doc)
        self.assertNotIn('data_line', doc)
        self.assertEqual(doc['command'], 'routes')
        self.assertEqual(doc['time_model'], model.TIME_MODEL)
        for r in doc['rows']:
            for k in ('legs', 'profit', 'minutes', 'profit_per_hour', 'start_minutes', 'flags'):
                self.assertIn(k, r)
            for leg in r['legs']:
                for k in ('buy', 'sell', 'commodity', 'load', 'profit', 'distance_m', 'distance_how', 'minutes'):
                    self.assertIn(k, leg)
                for side in ('buy', 'sell'):
                    for k in ('terminal', 'price', 'qty', 'level', 'level_name', 'boxes', 'ts_utc', 'age_h',
                              'age_mark', 'src', 'flags', 'others'):
                        self.assertIn(k, leg[side])
                self.assertIsInstance(leg['load'], int)
                self.assertIsInstance(leg['profit'], (int, float))
        self.assertEqual(sorted(doc['left_out']),
                         sorted(['misreads', 'illegal', 'unknown_legality', 'unconfirmed', 'no_stock', 'box_too_big',
                                 'budget', 'manual_load', 'not_station']))
        self.assertEqual((doc['options']['auto_load'], doc['options']['stations_only']), (False, False))   # R-A4
        for r in doc['rows']:
            for leg in r['legs']:
                self.assertEqual(len(leg['auto_load']), 2)
                self.assertTrue(all(x in (True, False, None) for x in leg['auto_load']))

    def test_R_O1_data_line_and_header(self):
        lines = run(['routes', '--ship', 'ox'])[1].splitlines()
        self.assertTrue(lines[0].startswith('Ship: Drake Golem OX - 64 SCU [game] - largest box 32 [ref SCTT]'))
        self.assertIn('quantum 240 Mm/s (Colossus, base stats [game])', lines[0])
        self.assertTrue(lines[1].startswith('From: Area18 (where the store has the ship) - systems: Stanton'))
        self.assertTrue(lines[2].startswith('Data: SCTT 18 reports'))
        self.assertTrue(lines[-2].startswith('Time is an estimate [assumed]'))

    def test_R_P5_no_player_name_in_any_output(self):
        for extra in ([], ['--json']):
            out = run(['routes', '--ship', 'ox', '--systems', 'all', '--illegal', '--any-stock', '--top', '1000']
                      + extra)[1]
            for n in PLAYER_NAMES:
                self.assertNotIn(n, out)


class HandComputed(unittest.TestCase):
    """Review item 11: distance, minutes and profit an hour recomputed by hand (R-R3 to R-R5)."""

    def test_R_R5_one_leg_by_hand(self):
        code, doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--top', '100'])
        self.assertEqual(code, 0)
        r = find_leg(doc, 'Port Tressler', 'Area18 / TDD', 'Laranite (Raw)')
        self.assertIsNotNone(r)
        # Port Tressler (22, 36, 0) Gm; Area18 (18, -24, 0.0003) Gm: one system, both positions their own.
        d = math.sqrt(4e9 ** 2 + 60e9 ** 2 + 3e5 ** 2)
        fly = d / SPEED / 60 + 1.5                       # QT_JUMP_MIN 1.5
        trip = 2 + fly + 2                               # STATION_MIN at the station and the landing zone
        load_min = 4                                     # Port Tressler is_auto_load: AUTOLOAD_MIN 4
        unload_min = 3 + 0.2 * 4                         # TDD manual: 64 SCU in boxes of 16 (the laranite's
        #                                                  largest size, ship 32, terminal 32) = 4 boxes
        start = 2 + fly + 2                              # Area18 (the store) to Port Tressler
        total = start + load_min + trip + unload_min
        leg = r['legs'][0]
        self.assertEqual(leg['load'], 64)
        self.assertEqual(r['profit'], 64 * (3200 - 2400))
        self.assertEqual(leg['distance_m'], round(d))
        self.assertEqual(leg['distance_how'], 'pos')
        self.assertAlmostEqual(leg['minutes'], load_min + trip + unload_min, places=2)
        self.assertAlmostEqual(r['start_minutes'], start, places=2)
        self.assertAlmostEqual(r['minutes'], total, places=2)
        self.assertAlmostEqual(r['profit_per_hour'], 51200 / total * 60, delta=1)

    def test_R_R3_cross_system_by_hand(self):
        code, doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--systems', 'all', '--top', '100'])
        self.assertEqual(code, 0)
        r = find_leg(doc, 'ArcCorp Mining Area 045', 'Checkmate', 'Laranite (Raw)')
        self.assertIsNotNone(r)
        # The outpost has no position: Wala's (18.5, -24, 0) Gm. Stanton's Pyro Gateway (3, -28, 0), Pyro's
        # Stanton Gateway (34, 40, 0), Checkmate (10, -1, 0).
        d1 = math.sqrt(15.5e9 ** 2 + 4e9 ** 2)
        d2 = math.sqrt(24e9 ** 2 + 41e9 ** 2)
        trip = (4                                         # SURFACE_MIN, leaving the outpost
                + d1 / SPEED / 60 + 1.5                   # to the Pyro Gateway
                + 2 + 5 + 2                               # arrive at the gateway, JUMP_MIN, leave Pyro's
                + d2 / SPEED / 60 + 1.5                   # to Checkmate
                + 2)                                      # STATION_MIN, arriving
        load_min = 3 + 0.2 * 4                            # manual: 64 SCU in boxes of 16 (terminal max 16)
        unload_min = 4                                    # Checkmate is_auto_load
        d0 = math.sqrt(0.5e9 ** 2 + 3e5 ** 2)             # Area18 to Wala
        start = 2 + d0 / SPEED / 60 + 1.5 + 4
        total = start + load_min + trip + unload_min
        leg = r['legs'][0]
        self.assertEqual(leg['jumps'], 1)
        self.assertEqual(leg['distance_how'], 'body')
        self.assertEqual(leg['distance_m'], round(d1 + d2))
        self.assertEqual(r['profit'], 64 * (3600 - 2350))
        self.assertAlmostEqual(r['start_minutes'], start, places=2)
        self.assertAlmostEqual(r['minutes'], total, places=2)
        self.assertAlmostEqual(r['profit_per_hour'], 80000 / total * 60, delta=1)
        text = run(['routes', '--ship', 'ox', '--legs', '1', '--systems', 'all', '--top', '100'])[1]
        self.assertIn(f'~{(d1 + d2) / 1e9:.1f} Gm 1 jump', text)

    def test_R_R6_circuit_lap_is_its_two_legs(self):
        code, doc = run_json(['routes', '--ship', 'ox', '--legs', '2', '--top', '1000', '--unconfirmed'])  # --unconfirmed: the fixture's lone SCTT figures stay in (R-R1 as amended)
        self.assertEqual(code, 0)
        circ = [r for r in doc['rows'] if r['kind'] == 'circuit']
        self.assertTrue(circ)
        two_place = 0
        for r in circ:
            l1, l2 = r['legs']
            self.assertEqual(r['profit'], l1['profit'] + l2['profit'])
            if l2['via'] is None:
                two_place += 1
                self.assertAlmostEqual(r['minutes'], l1['minutes'] + l2['minutes'], places=1)
            self.assertAlmostEqual(r['profit_per_hour'], r['profit'] / r['minutes'] * 60,
                                   delta=r['profit_per_hour'] / 1000)   # minutes are rounded to 0.01
        self.assertGreater(two_place, 0)

    def test_R_R6_two_place_lap_kept_once_from_the_start_end(self):
        doc = run_json(['routes', '--ship', 'ox', '--legs', '2', '--top', '1000', '--unconfirmed'])[1]
        seen = set()
        for r in doc['rows']:
            l1, l2 = r['legs']
            if l2['via'] is not None:
                continue
            k = (l1['buy']['terminal'], l1['sell']['terminal'], l1['commodity'],
                 l2['buy']['terminal'], l2['sell']['terminal'], l2['commodity'])
            mirror = k[3:] + k[:3]
            self.assertNotIn(mirror, seen)
            seen.add(k)
        r1 = next(r for r in doc['rows'] if r['legs'][1]['via'] is None and
                  {r['legs'][0]['buy']['terminal'], r['legs'][0]['sell']['terminal']} == {'Area18', 'Port Tressler'})
        self.assertEqual(r1['legs'][0]['buy']['terminal'], 'Area18')   # the end at the start
        self.assertEqual(r1['start_minutes'], 0.0)


class Traps(unittest.TestCase):
    """R-R1: the planted illegal commodity, the empty buy figure and the full buyer."""

    def test_R_R1_left_out_by_default_and_counted(self):
        code, doc = run_json(['routes', '--ship', 'ox', '--top', '1000', '--unconfirmed'])  # --unconfirmed: the fixture's lone SCTT figures stay in (R-R1 as amended)
        self.assertEqual(code, 0)
        goods = {(leg['buy']['terminal'], leg['sell']['terminal'], leg['commodity'])
                 for r in doc['rows'] for leg in r['legs']}
        self.assertNotIn(('Port Tressler', 'Area18 / TDD', 'Widow'), goods)
        self.assertFalse([g for g in goods if g[0] == 'Lorville' and g[2] == 'Gold'])
        self.assertFalse([g for g in goods if g[1] == 'Everus Harbor' and g[2] == 'Laranite (Raw)'])
        self.assertEqual(doc['left_out']['illegal'], 1)
        self.assertEqual(doc['left_out']['no_stock'], 4)
        self.assertEqual(doc['left_out']['misreads'], 3)
        text = run(['routes', '--ship', 'ox', '--unconfirmed'])[1]
        self.assertIn('Left out: 1 illegal, 0 of unknown legality (--illegal), 4 with no stock or a full buyer '
                      '(--any-stock), 3 misreads.', text)

    def test_R_R1_illegal_present_and_flagged_with_the_flag(self):
        doc = run_json(['routes', '--ship', 'ox', '--illegal', '--sort', 'profit', '--legs', '1'])[1]
        top = doc['rows'][0]
        self.assertEqual(top['legs'][0]['commodity'], 'Widow')
        self.assertIn('illegal', top['flags'])
        self.assertIn('illegal and unknown legality included', run(['routes', '--ship', 'ox', '--illegal'])[1])

    def test_R_R1_no_stock_and_full_buyer_present_and_flagged_with_the_flag(self):
        doc = run_json(['routes', '--ship', 'ox', '--any-stock', '--sort', 'profit', '--legs', '1', '--top', '100',
                        '--unconfirmed'])[1]
        top = doc['rows'][0]
        self.assertEqual((top['legs'][0]['buy']['terminal'], top['legs'][0]['commodity']), ('Lorville', 'Gold'))
        self.assertEqual(top['flags'][:3], ['unconfirmed', 'stock 0?', 'stock empty'])   # SCTT's figure alone
        full = find_leg(doc, 'Port Tressler', 'Everus Harbor', 'Laranite (Raw)')
        self.assertIn('buyer full', full['flags'])
        text = run(['routes', '--ship', 'ox', '--any-stock'])[1]
        self.assertNotIn('--any-stock)', text)
        self.assertIn(' - any stock - ', text)


class Unknowns(Temp):
    """R-O3 and R-N6: unknown is `?` / null, never a number or a default."""

    def test_R_N6_no_speed_minutes_unknown(self):
        code, doc = run_json(['routes', '--ship', 'ox', '--from', 'area18'], store=self.tmp / 'no_store.json')
        self.assertEqual(code, 0)
        self.assertIsNone(doc['ship']['qt_speed'])
        for r in doc['rows']:
            self.assertIsNone(r['minutes'])
            self.assertIsNone(r['profit_per_hour'])
            for leg in r['legs']:
                self.assertIsNone(leg['minutes'])
        text = run(['routes', '--ship', 'ox', '--from', 'area18', '--legs', '1'], store=self.tmp / 'no_store.json')[1]
        self.assertIn('quantum ? (no fitted drive known: --qt-speed MM_S)', text)
        row1 = text.splitlines()[5].split()             # ship, from, data, title, header, row 1
        self.assertEqual(row1[row1.index('Gm') - 3:row1.index('Gm') - 1], ['?', '?'])

    def test_R_N6_qt_speed_override(self):
        doc = run_json(['routes', '--ship', 'ox', '--from', 'area18', '--qt-speed', '240'],
                       store=self.tmp / 'no_store.json')[1]
        self.assertEqual(doc['ship']['qt_how'], '--qt-speed')
        self.assertTrue(all(r['minutes'] is not None for r in doc['rows']))

    def test_R_N7_no_store_needs_from(self):
        code, out = run(['routes', '--ship', 'ox'], store=self.tmp / 'no_store.json')
        self.assertEqual(code, 2)
        self.assertIn('--from', out)

    def test_R_N6_no_cargo_size_needs_scu(self):
        self.edit(self.game / 'ships.json', lambda d: [d['ships'].pop(k) for k in list(d['ships']) if 'OX' in k])
        code, out = run(['routes', '--ship', 'ox'], game_dir=self.game, store=self.game / 'state.json')
        self.assertEqual(code, 2)
        self.assertIn('--scu', out)
        code, out = run(['routes', '--ship', 'ox', '--scu', '32', '--from', 'area18'], game_dir=self.game,
                        store=self.game / 'state.json')
        self.assertEqual(code, 0)
        self.assertIn('32 SCU (--scu)', out.splitlines()[0])

    def test_R_O3_no_position_distance_and_minutes_unknown(self):
        def drop(d):
            d['locations']['RR_MIC_LEO'].pop('pos')
            d['locations']['Stanton4'].pop('pos')
        self.edit(self.game / 'locations.json', drop)
        code, doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--top', '100'], game_dir=self.game,
                             store=self.game / 'state.json')
        self.assertEqual(code, 0)
        r = find_leg(doc, 'Port Tressler', 'Area18 / TDD', 'Laranite (Raw)')
        leg = r['legs'][0]
        self.assertIsNone(leg['distance_m'])
        self.assertIsNone(leg['minutes'])
        self.assertIsNone(r['profit_per_hour'])
        self.assertEqual(r['profit'], 51200)
        rows = [r for r in leg_rows(doc)]
        self.assertIs(rows[-1], rows[-1])
        known = [r['profit_per_hour'] is None for r in rows]
        self.assertEqual(known, sorted(known))           # R-R7: unknown minutes go last
        text = run(['routes', '--ship', 'ox', '--legs', '1', '--top', '100'], game_dir=self.game,
                   store=self.game / 'state.json')[1]
        line = next(x for x in text.splitlines() if 'Port Tressler -> Area18 / TDD' in x)
        self.assertIn(' ?  ', line)
        self.assertNotIn('Gm', line)

    def test_R_R1_unknown_legality_left_out_then_flagged(self):
        row = {'location': 'stanton > microtech > port tressler', 'transaction': 'SELLS',
               'commodity': 'party favors', 'price': 500, 'quantity': 50, 'saturation': 0.5,
               'boxSizesInScu': None, 'batchId': 'f0000000-0000-4000-8000-0000000000b1',
               'timestamp': '2026-12-16T00:00:00.000+00:00'}
        self.edit(self.cache / 'sctt_listings.json', lambda d: d['data'].append(row))
        doc = run_json(['routes', '--ship', 'ox', '--top', '1000', '--unconfirmed'], cache_dir=self.cache)[1]
        self.assertEqual(doc['left_out']['unknown_legality'], 1)
        self.assertFalse([r for r in doc['rows'] for leg in r['legs'] if leg['commodity'] == 'Party Favors'])
        doc = run_json(['routes', '--ship', 'ox', '--illegal', '--legs', '1', '--top', '1000', '--unconfirmed'],
                       cache_dir=self.cache)[1]
        r = find_leg(doc, 'Port Tressler', 'Everus Harbor', 'Party Favors')
        self.assertIsNotNone(r)
        self.assertIn('legality ?', r['flags'])
        self.assertIn('box ?', r['flags'])
        self.assertIn('unchecked', r['flags'])
        self.assertEqual(r['legs'][0]['load'], 50)       # R-R2: the stock caps the load


class Demand(Temp):
    """R-R2a (amendments T935): a demand of 0 is unknown, `room ?`; `load > demand` only from 1 to the load."""

    def test_R_R2a_demand_0_is_room_unknown(self):
        doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--top', '100', '--unconfirmed'])[1]
        r = find_leg(doc, 'Seraphim Station', 'Area18 / IO Tower', 'Medical Supplies')   # UEX scu_sell 0
        self.assertIn('room ?', r['flags'])
        self.assertNotIn('load > demand', r['flags'])

    def test_R_R2a_demand_below_the_load(self):
        def low(d):
            for row in d['data']:
                if row['id_terminal'] == 101 and row['commodity_name'] == 'Medical Supplies':
                    row['scu_sell'] = 30
        self.edit(self.cache / 'uex_prices.json', low)
        doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--top', '100', '--unconfirmed'], cache_dir=self.cache)[1]
        r = find_leg(doc, 'Seraphim Station', 'Everus Harbor', 'Medical Supplies')
        self.assertIn('load > demand', r['flags'])
        self.assertNotIn('room ?', r['flags'])


class Options(unittest.TestCase):
    """R-R2 and R-R7."""

    def test_R_R2_budget_caps_each_leg(self):
        doc = run_json(['routes', '--ship', 'ox', '--budget', '100000', '--legs', '1', '--top', '100'])[1]
        r = find_leg(doc, 'Port Tressler', 'Area18 / TDD', 'Laranite (Raw)')
        self.assertEqual(r['legs'][0]['load'], 41)        # floor(100,000 / 2,400)
        self.assertEqual(r['profit'], 41 * 800)
        doc = run_json(['routes', '--ship', 'ox', '--budget', '100', '--legs', '1'])[1]
        self.assertEqual(leg_rows(doc), [])
        self.assertGreater(doc['left_out']['budget'], 0)
        text = run(['routes', '--ship', 'ox', '--budget', '100', '--legs', '1'])[1]
        self.assertIn('One leg: none.', text)

    def test_R_R7_legs_top_and_sort(self):
        doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--top', '3'])[1]
        self.assertEqual([r['kind'] for r in doc['rows']], ['leg'] * 3)
        self.assertIsNone(doc['totals']['circuits'])
        doc = run_json(['routes', '--ship', 'ox', '--legs', '2'])[1]
        self.assertTrue(doc['rows'])
        self.assertEqual({r['kind'] for r in doc['rows']}, {'circuit'})
        doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--sort', 'profit', '--top', '100'])[1]
        p = [r['profit'] for r in doc['rows']]
        self.assertEqual(p, sorted(p, reverse=True))
        doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--top', '100'])[1]
        h = [r['profit_per_hour'] for r in doc['rows']]
        self.assertEqual(h, sorted(h, reverse=True))

    def test_R_R7_systems_bound_every_terminal(self):
        doc = run_json(['routes', '--ship', 'ox', '--top', '1000'])[1]
        self.assertEqual({leg[s]['system'] for r in doc['rows'] for leg in r['legs'] for s in ('buy', 'sell')},
                         {'Stanton'})
        doc = run_json(['routes', '--ship', 'ox', '--systems', 'all', '--top', '1000'])[1]
        self.assertIn('Pyro', {leg[s]['system'] for r in doc['rows'] for leg in r['legs'] for s in ('buy', 'sell')})

    def test_R_O6_no_route_says_why(self):
        code, out = run(['routes', '--ship', 'ox', '--from', 'checkmate'])
        self.assertEqual(code, 0)
        self.assertIn('One leg: none.', out)
        self.assertIn('Two-leg circuits: none.', out)
        self.assertNotIn('#  buy at', out)
        doc = run_json(['routes', '--ship', 'ox', '--from', 'checkmate'])[1]
        self.assertEqual(doc['left_out']['misreads'], 0)     # the fixture's three misreads are in Stanton

    def test_R_O6_expired_cache_warns_first(self):
        code, out = run(['routes', '--ship', 'ox'], now='2026-12-16T09:00:00Z')
        self.assertEqual(code, 4)
        self.assertTrue(out.startswith('WARNING: '))


class Pieces(unittest.TestCase):
    """The parts of R-R3 and R-R4 the fixture does not reach."""

    def place(self, kind, system='Stanton', body=None, pos=None, how=None):
        return {'kind': kind, 'system': system, 'body': body, 'pos': pos, 'pos_how': how}

    def geo(self, places, game_places=(), speed=SPEED):
        g = types.SimpleNamespace(places={i: p for i, p in enumerate(game_places)})
        return routes.Geo(types.SimpleNamespace(places=places, game=g), speed)

    def test_R_R3_two_places_on_one_body_same_body_minutes(self):
        geo = self.geo({'a': self.place('outpost', body='Wala', pos=[1, 2, 3], how='body'),
                        'b': self.place('outpost', body='wala', pos=[1, 2, 3], how='body')})
        t = geo.trip('a', 'b')
        self.assertEqual((t['distance_m'], t['how']), (None, 'same body'))
        self.assertEqual(t['minutes'], 4 + 6 + 4)           # SURFACE_MIN, SAME_BODY_MIN, SURFACE_MIN

    def test_R_R3_unknown_kind_or_position_is_unknown(self):
        geo = self.geo({'a': self.place('station', pos=[0, 0, 0], how='pos'),
                        'b': self.place('comm array', pos=[1e9, 0, 0], how='pos'),
                        'c': self.place('station')})
        self.assertIsNone(geo.trip('a', 'b')['minutes'])
        self.assertEqual(geo.trip('a', 'b')['distance_m'], 1e9)
        self.assertEqual(geo.trip('a', 'c'), {'distance_m': None, 'how': None, 'jumps': 0, 'minutes': None})

    def test_R_R3_fewest_jumps_through_gateways(self):
        gw = [{'name': 'Pyro Gateway', 'kind': 'gateway', 'system': 'Stanton', 'pos': [1, 0, 0]},
              {'name': 'Stanton Gateway', 'kind': 'gateway', 'system': 'Pyro', 'pos': [2, 0, 0]},
              {'name': 'Nyx Gateway', 'kind': 'gateway', 'system': 'Pyro', 'pos': [3, 0, 0]},
              {'name': 'Pyro Gateway', 'kind': 'gateway', 'system': 'Nyx', 'pos': [4, 0, 0]}]
        self.assertEqual(routes.system_path(routes.gateways(types.SimpleNamespace(places=dict(enumerate(gw)))),
                                            'stanton', 'nyx'), ['stanton', 'pyro', 'nyx'])
        geo = self.geo({'a': self.place('station', 'Stanton', pos=[0, 0, 0], how='pos'),
                        'b': self.place('station', 'Nyx', pos=[10, 0, 0], how='pos')}, gw, speed=1 / 60)
        t = geo.trip('a', 'b')
        self.assertEqual(t['jumps'], 2)
        self.assertEqual(t['distance_m'], 1 + 1 + 6)        # a to (1), (2) to (3), (4) to b
        # 3 quantum legs of 1, 1 and 6 minutes at 1 m a minute, each + 1.5; 2 jumps of 5 + 2 + 2; 2 + 2
        self.assertAlmostEqual(t['minutes'], (1 + 1 + 6) + 3 * 1.5 + 2 * 9 + 4)
        geo = self.geo({'a': self.place('station', 'Stanton', pos=[0, 0, 0], how='pos'),
                        'b': self.place('station', 'Terra', pos=[10, 0, 0], how='pos')}, gw)
        self.assertIsNone(geo.trip('a', 'b')['distance_m'])

    def test_R_R4_handling_minutes(self):
        self.assertEqual(routes.handle_min({'auto_load': True, 'max_box': 8}, 64, [1, 2], 32), 4)
        self.assertAlmostEqual(routes.handle_min({'auto_load': False, 'max_box': 8}, 64, [1, 2, 4, 8, 16, 32], 32),
                               3 + 0.2 * 8)               # boxes of 8: the terminal's largest
        self.assertAlmostEqual(routes.handle_min({'auto_load': None, 'max_box': None}, 64, [1, 2, 4, 8, 16, 32], 16),
                               3 + 0.2 * 4)               # boxes of 16: the ship's largest
        self.assertAlmostEqual(routes.handle_min({'auto_load': False, 'max_box': None}, 64, None, None),
                               3 + 0.2 * 8)               # UNKNOWN_BOXES

    def legs(self, ds, **opts):
        ship = ds.ship('ox')
        return routes.build(ds, ship, {'place': ship['at'], 'name': 'Area18', 'how': 'store'},
                            dict({'systems': ['Stanton'], 'legs': '1', 'top': 100}, **opts))

    def test_R_R1_no_leg_within_one_place(self):
        ds = dataset()
        key = ('stanton/area18/tdd', 'laraniteore', 'buy')
        ds.figures[key] = dict(ds.figures[('stanton/porttressler', 'laraniteore', 'buy')], price=3000.0)
        rows = self.legs(ds, systems=['Pyro', 'Stanton'])['rows']
        self.assertTrue([r for r in rows if r['legs'][0]['buy']['terminal'] == 'Area18 / TDD'
                         and r['legs'][0]['sell']['terminal'] == 'Checkmate'])  # sold elsewhere: a leg
        self.assertFalse([r for r in rows if r['legs'][0]['buy']['terminal'] == 'Area18 / TDD'
                          and r['legs'][0]['sell']['terminal'] == 'Area18'])     # same place: none

    def test_R_R2_stale_figure_flags_the_leg(self):
        ds = dataset()
        key = ('stanton/porttressler', 'laraniteore', 'buy')
        ds.figures[key] = dict(ds.figures[key], age_mark='stale')
        rows = [r for r in self.legs(ds)['rows'] if r['legs'][0]['buy']['terminal'] == 'Port Tressler']
        self.assertTrue(rows)
        self.assertTrue(all('stale' in r['flags'] for r in rows))
        rows = [r for r in self.legs(dataset())['rows'] if r['legs'][0]['buy']['terminal'] == 'Port Tressler']
        self.assertFalse([r for r in rows if 'stale' in r['flags']])

    def test_R_R2_box_larger_than_the_ship_takes_is_dropped(self):
        ds = dataset()
        key = ('stanton/porttressler', 'laraniteore', 'buy')
        ds.figures[key] = dict(ds.figures[key], boxes=[16, 32])
        ship = ds.ship('ox', max_box=8)
        out = routes.build(ds, ship, {'place': ship['at'], 'name': 'Area18', 'how': 'store'},
                           {'systems': ['Stanton'], 'legs': '1', 'top': 100})
        self.assertFalse([r for r in out['rows'] if r['legs'][0]['buy']['terminal'] == 'Port Tressler'
                          and r['legs'][0]['commodity'] == 'Laranite (Raw)'])
        self.assertEqual(out['left_out']['box_too_big'], 1)   # Area18 / TDD only: SCTT's Area18 report joined it (R-N1a)


ALL = ['routes', '--ship', 'ox', '--systems', 'all', '--top', '1000', '--unconfirmed', '--any-stock', '--illegal']
STATION_KINDS = {'station', 'landing zone', 'city', 'gateway', 'asteroid base'}


def terminals_of(doc):
    return [(leg[side]['terminal'], leg['auto_load'][i]) for r in doc['rows'] for leg in r['legs']
            for i, side in enumerate(('buy', 'sell'))]


class Filters(Temp):
    """Plan T938 R-A1 to R-A5 (the user's no-manual-loading runs) and R-X3 in `routes`."""

    def setUp(self):
        super().setUp()
        ds = dataset()
        self.auto = {t['name']: t['auto_load'] for t in ds.terminals.values()}
        self.kind = {t['name']: ds.places[t['place']]['kind'] for t in ds.terminals.values()}

    def test_R_A1_auto_load_only_auto_load_terminals_counted_in_the_footer(self):
        base = run_json(ALL + ['--legs', '1'])[1]
        got = run_json(ALL + ['--legs', '1', '--auto-load'])[1]
        n = got['left_out']['manual_load']
        self.assertGreater(n, 0)
        self.assertTrue(leg_rows(got))
        self.assertEqual(base['totals']['one_leg'] - got['totals']['one_leg'], n)
        self.assertEqual(n, sum(1 for r in leg_rows(base) if r['legs'][0]['auto_load'] != [True, True]))
        self.assertEqual(base['left_out']['manual_load'], 0)
        for name, flag in terminals_of(got):
            self.assertIs(self.auto[name], True, name)
            self.assertIs(flag, True, name)
        t = int(dt.datetime(2026, 12, 16, 1, 0, tzinfo=dt.timezone.utc).timestamp())
        self.edit(self.cache / 'uex_prices.json', lambda o: o['data'].append(   # an all-auto-load lap: Everus <-> Port Tressler
            {'id_commodity': 0, 'id_terminal': 104, 'price_buy': 0, 'price_sell': 380, 'scu_buy': 0,
             'scu_sell_stock': 10, 'scu_sell': 100, 'status_buy': 0, 'status_sell': 3,
             'container_sizes': '1,2,4,8,16,32', 'date_modified': t, 'commodity_name': 'Aluminum', 'terminal_name': ''}))
        circ = run_json(ALL + ['--auto-load'], cache_dir=self.cache)[1]
        laps = [r for r in circ['rows'] if r['kind'] == 'circuit']
        self.assertTrue(laps)
        for name, flag in terminals_of(circ):
            self.assertIs(self.auto[name], True, name)
            self.assertIs(flag, True, name)
        off = run_json(ALL, cache_dir=self.cache)[1]
        self.assertTrue([r for r in off['rows'] if r['kind'] == 'circuit' and
                         any(x is not True for leg in r['legs'] for x in leg['auto_load'])])
        text = run(ALL + ['--auto-load'])[1]
        self.assertIn(f'{n} need manual loading or have no auto-load record (--auto-load)', text)
        self.assertIn(' - auto-load at both ends - ', text.splitlines()[1])
        self.assertFalse([x for x in text.splitlines() if x[:1].isdigit() and ('manual load' in x or 'auto-load ?' in x)])
        self.assertNotIn('(--auto-load)', run(ALL)[1])

    def test_R_A2_stations_only_no_outpost_counted_in_the_footer(self):
        base = run_json(ALL + ['--legs', '1'])[1]
        got = run_json(ALL + ['--legs', '1', '--stations-only'])[1]
        n = got['left_out']['not_station']
        self.assertGreater(n, 0)
        self.assertEqual(base['totals']['one_leg'] - got['totals']['one_leg'], n)
        self.assertTrue([t for t, _ in terminals_of(base) if self.kind[t] == 'outpost'])
        for name, _ in terminals_of(got):
            self.assertIn(self.kind[name], STATION_KINDS, name)
        text = run(ALL + ['--stations-only'])[1]
        self.assertIn(f'{n} at outposts (--stations-only)', text)
        self.assertIn(' - stations only - ', text.splitlines()[1])
        self.assertNotIn('(--stations-only)', run(ALL)[1])
        both = run_json(ALL + ['--legs', '1', '--auto-load', '--stations-only'])[1]   # each leg counted once
        self.assertEqual(base['totals']['one_leg'] - both['totals']['one_leg'],
                         both['left_out']['manual_load'] + both['left_out']['not_station'])
        for name, _ in terminals_of(both):
            self.assertIs(self.auto[name], True, name)
            self.assertIn(self.kind[name], STATION_KINDS, name)

    def test_R_A2_unknown_kind_is_not_a_station(self):
        self.assertFalse(routes.is_station({'kind': None}))
        self.assertFalse(routes.is_station({'kind': 'outpost'}))
        self.assertFalse(routes.is_station(None))
        self.assertTrue(all(routes.is_station({'kind': k}) for k in STATION_KINDS))

    def test_R_A3_flags_when_the_filter_is_off(self):
        doc = run_json(ALL + ['--legs', '1'])[1]
        seen = set()
        for r in leg_rows(doc):
            ends = r['legs'][0]['auto_load']
            want = 'manual load' if False in ends else ('auto-load ?' if None in ends else None)
            for f in ('manual load', 'auto-load ?'):
                self.assertEqual(f in r['flags'], f == want, (r['legs'][0]['buy']['terminal'], ends))
            seen.add(want)
        self.assertEqual(seen, {'manual load', 'auto-load ?', None})
        fo = routes.FLAG_ORDER
        self.assertEqual(fo[fo.index('box ?') + 1:fo.index('box ?') + 3], ('manual load', 'auto-load ?'))

    def test_R_A4_json_options_and_leg_ends(self):
        doc = run_json(ALL + ['--auto-load', '--stations-only'])[1]
        self.assertEqual((doc['options']['auto_load'], doc['options']['stations_only']), (True, True))
        self.assertEqual((doc['args']['auto_load'], doc['args']['stations_only']), (True, True))
        doc = run_json(ALL + ['--legs', '1'])[1]
        r = find_leg(doc, 'ArcCorp Mining Area 045', 'Checkmate', 'Laranite (Raw)')
        self.assertEqual(r['legs'][0]['auto_load'], [False, True])

    def test_R_A5_footer_says_the_fee_is_an_estimate_apart_and_no_fuel(self):      # T1079: the fee stands beside the profit
        for argv in (['routes', '--ship', 'ox'], ALL + ['--auto-load']):
            out = run(argv)[1]
            self.assertIn("\nLoading fee, est.: what the kiosks ask for both ends, from the game's own figures", out)
            self.assertIn("Not taken off the profit,\nand no fuel is counted (CargoDeck's net counts its own fees and fuel).\n", out)

    def test_the_loading_fee_stands_beside_the_profit_and_never_in_it(self):       # T1079
        r = find_leg(run_json(['routes', '--ship', 'ox'])[1], 'Port Tressler', 'Area18 / TDD', 'Laranite (Raw)')
        leg = r['legs'][0]
        self.assertEqual(leg['loading_fee'], {'buy': 1590, 'sell': 0, 'total': 1590, 'box': 16})       # Area18 loads by hand there
        self.assertEqual((r['loading_fee'], r['profit']), (1590, 64 * (3200 - 2400)))

    def test_R_X3_a_leg_on_one_scan_is_listed_by_default_flagged(self):
        t = dt.datetime(2026, 12, 16, 2, 30, tzinfo=dt.timezone.utc)
        self.edit(self.cache / 'cd_reports.json', lambda o: o['data'].append(
            {'time': int(t.timestamp() * 1000), 'shop': 'Stanton > microTech > Port Tressler > Port Tressler',
             'item': 'Laranite (Ore)', 'action': 'SELLS', 'price': 2700, 'qty': None, 'status': 'MEDIUM'}))
        code, doc = run_json(['routes', '--ship', 'ox', '--legs', '1', '--top', '100'], cache_dir=self.cache)
        r = find_leg(doc, 'Port Tressler', 'Area18 / TDD', 'Laranite (Raw)')
        self.assertIsNotNone(r)
        self.assertEqual((r['legs'][0]['buy']['src'], r['legs'][0]['buy']['price']), ('CD', 2700.0))
        self.assertIn('one scan', r['flags'])
        self.assertEqual(r['legs'][0]['buy']['flags'], ['one scan'])
        self.assertFalse([x for x in leg_rows(doc) if x['legs'][0]['sell']['terminal'] == 'Lorville'
                          and x['legs'][0]['commodity'] == 'Laranite (Raw)'])     # the lone SCTT figure stays out
        self.assertGreater(doc['left_out']['unconfirmed'], 0)
        self.assertRegex(run(['routes', '--ship', 'ox', '--legs', '1'], cache_dir=self.cache)[1],
                         r'Port Tressler -> Area18 / TDD .*one scan')


class NoStart(Temp):
    """Plan T943 R-T4: `routes --no-start` ranks with no known start. Without the flag nothing moves:
    the pinned tables (`Pinned`) and every other test here run without it."""
    CHECK = FIXTURE / 'cd_mcp' / 'routes_check.json'

    def test_R_T4_not_with_from(self):
        code, out = run(['routes', '--ship', 'ox', '--no-start', '--from', 'area18'],
                        cache_dir=self.tmp / 'no_cache')     # refused before the cache is read
        self.assertEqual(code, 2)
        self.assertIn('--no-start cannot be given with --from', out)

    def test_R_T4_start_null_and_the_store_place_not_read(self):
        code, with_store = run_json(['routes', '--ship', 'ox'])
        self.assertEqual((code, with_store['start']['how'], with_store['ship']['at_how']), (0, 'store', 'store'))
        code, doc = run_json(['routes', '--ship', 'ox', '--no-start'])          # the same store, which has a place
        self.assertEqual(code, 0)
        self.assertIsNone(doc['start'])
        self.assertEqual((doc['ship']['at'], doc['ship']['at_how']), (None, None))
        self.assertEqual(doc['options']['systems'], ['Pyro', 'Stanton'])         # no start: every system
        self.assertTrue(doc['rows'])
        self.assertTrue(all(r['start_minutes'] is None for r in doc['rows']))
        self.assertEqual(run(['routes', '--ship', 'ox'], store=self.tmp / 'no_store.json')[0], 2)
        self.assertEqual(run(['routes', '--ship', 'ox', '--no-start'], store=self.tmp / 'no_store.json')[0], 0)

    def test_R_T4_minutes_count_no_trip_to_the_first_terminal(self):
        argv = ['routes', '--ship', 'ox', '--systems', 'all', '--top', '50']
        with_start = run_json(argv)[1]
        no_start = run_json(argv + ['--no-start'])[1]
        legs = {}
        for r in leg_rows(with_start):
            leg = r['legs'][0]
            legs[(leg['buy']['terminal'], leg['sell']['terminal'], leg['commodity'])] = r
        self.assertTrue(leg_rows(no_start))
        for r in leg_rows(no_start):
            leg = r['legs'][0]
            w = legs[(leg['buy']['terminal'], leg['sell']['terminal'], leg['commodity'])]
            self.assertAlmostEqual(r['minutes'], w['minutes'] - w['start_minutes'], delta=0.011)
            self.assertGreater(w['start_minutes'] + 0.011, 0)
            pph = r['profit'] / r['minutes'] * 60          # `minutes` is rounded to 0.01: a 0.2 % slack
            self.assertAlmostEqual(r['profit_per_hour'], pph, delta=pph * 0.002)
        laps = {tuple(l['buy']['terminal'] for l in r['legs']): r['minutes']
                for r in with_start['rows'] if r['kind'] == 'circuit'}
        circs = [r for r in no_start['rows'] if r['kind'] == 'circuit']
        self.assertTrue(circs)
        for r in circs:                    # a lap never counted the start trip: the same minutes
            key = tuple(l['buy']['terminal'] for l in r['legs'])
            if key in laps:
                self.assertEqual(r['minutes'], laps[key])

    def test_R_T4_text_says_no_start_and_prints_question_marks(self):
        code, out = run(['routes', '--ship', 'ox', '--no-start'])
        self.assertEqual(code, 0)
        self.assertIn('\nFrom: ? (--no-start) - systems: Pyro, Stanton - ', out)
        head = next(l for l in out.splitlines() if l.startswith('#  lap'))
        rows = [l for l in out.splitlines()[out.splitlines().index(head) + 1:] if re.match(r'\d+ ', l)]
        col = head.index('to start')
        self.assertTrue(rows)
        self.assertTrue(all(l[col:col + len('to start')].strip() == '?' for l in rows))
        code, out = run(['routes', '--ship', 'ox', '--no-start', '--cd-file', str(self.CHECK), '--systems', 'all'])
        self.assertEqual(code, 0)
        lines = out.splitlines()
        head = lines[1]
        col = head.index('+start')
        rows = [l for l in lines[2:] if re.match(r'\d+ ', l)][:6]
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(l[col:col + len('+start')].strip() == '?' for l in rows))
        code, doc = run_json(['routes', '--ship', 'ox', '--no-start', '--cd-file', str(self.CHECK), '--systems', 'all'])
        self.assertTrue(all(r['start_minutes'] is None for r in doc['cargodeck']['rows']))


if __name__ == '__main__':
    unittest.main()
