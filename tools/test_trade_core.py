"""Stage A of plan T931: `tools/trade.py`'s data core, `prices`, `find`, `list`, `status`.

Run: python -B -m unittest discover -s tools -p "test_trade_core.py"

Everything runs on the invented fixture `tools/trade_fixture/` (R-T1) with the fixed clock
2026-12-16T03:00:00Z and local times in a fixed UTC-8 zone (R-T3): no socket, nothing read from
`guide/data/` or `dashboard/`, no dependence on the PC's clock or zone. Each test names the
requirement it proves (R-T2). `expected/*.txt` were written by the tool and read by eye
(`.claude/scbot/notes/T932/make_expected.py`); `PINNED` says which command made each.
"""
import copy
import datetime as dt
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import trade  # noqa: E402
from sctrade import cache, game, model, names, render, sources  # noqa: E402

FIXTURE = TOOLS / 'trade_fixture'
CACHE = FIXTURE / 'cache'
GAME = FIXTURE / 'game'
EXPECTED = FIXTURE / 'expected'
NOW = '2026-12-16T03:00:00Z'
TZ = dt.timezone(dt.timedelta(hours=-8))
FIX = ['--offline', '--cache', 'tools/trade_fixture/cache', '--now', NOW, '--game-dir', 'tools/trade_fixture/game',
       '--store', 'tools/trade_fixture/game/state.json']
PINNED = {
    'prices_everus-harbor.txt': ['prices', 'everus harbor', '--show-left-out'],
    'prices_area18.txt': ['prices', 'area18'],
    'find_laranite_sell.txt': ['find', 'laranite', '--sell', '--near', 'port tressler'],
    'find_laranite_buy.txt': ['find', 'laranite', '--buy', '--system', 'stanton', '--near', 'area18'],
    'list_places.txt': ['list', 'places'],
    'status.txt': ['status'],
}
PLAYER_NAMES = ('Fixture Pilot One', 'fixture_user_one')


def absolute(argv):
    """FIX's paths made absolute, so the tests run from any folder."""
    out = list(argv)
    for i, a in enumerate(out):
        if a.startswith('tools/trade_fixture'):
            out[i] = str(TOOLS.parent / a)
    return out


def run(argv, fixture=True):
    """Run trade.py in process on the fixture; an option in `argv` wins over FIX's."""
    fix = absolute(FIX) if fixture else []
    for flag in ('--cache', '--now'):
        if flag in argv and flag in fix:
            i = fix.index(flag)
            del fix[i:i + 2]
    buf = io.StringIO()
    code = trade.main(list(argv) + fix, tz=TZ, out=buf)
    return code, buf.getvalue()


def dataset(cache_dir=CACHE, now=NOW, max_age=30, store=GAME / 'state.json', game_dir=GAME):
    t = game.load_paths(game.paths(game_dir, store))
    return model.load(cache_dir, cache.parse_utc(now), max_age, game=t)


class TempCache:
    """A copy of the fixture's cache in a temporary folder; `edit(name, fn)` changes one file."""

    def __enter__(self):
        self.dir = Path(tempfile.mkdtemp(prefix='t932-'))
        shutil.copytree(CACHE, self.dir / 'cache')
        shutil.copytree(GAME, self.dir / 'game')
        self.cache = self.dir / 'cache'
        return self

    def edit(self, name, fn):
        p = self.cache / name
        obj = json.loads(p.read_text(encoding='utf-8'))
        fn(obj)
        p.write_text(json.dumps(obj), encoding='utf-8')

    def __exit__(self, *a):
        shutil.rmtree(self.dir, ignore_errors=True)


class Expected(unittest.TestCase):
    def test_R_O1_R_O2_pinned_outputs_byte_for_byte(self):
        for name, argv in PINNED.items():
            with self.subTest(name=name):
                code, text = run(argv)
                self.assertEqual(code, 0)
                self.assertEqual(text.encode('utf-8'), (EXPECTED / name).read_bytes())

    def test_R_R8_same_inputs_same_bytes(self):
        for argv in PINNED.values():
            self.assertEqual(run(argv), run(argv))
            self.assertEqual(run(argv + ['--json']), run(argv + ['--json']))

    def test_R_O7_tables_are_ascii(self):
        for name in PINNED:
            (EXPECTED / name).read_bytes().decode('ascii')

    def test_R_O4_json_shape(self):
        for argv in PINNED.values():
            code, text = run(argv + ['--json'])
            doc = json.loads(text)
            for k in ('command', 'args', 'generated_utc', 'sources', 'warnings', 'rows', 'left_out', 'time_model'):
                self.assertIn(k, doc)
            self.assertEqual(doc['generated_utc'], NOW)
            self.assertEqual(sorted(doc['sources']), ['CD', 'SCTT', 'UEX'])
            for s in doc['sources'].values():
                self.assertEqual(sorted(s), ['error', 'fetched_utc', 'newest_utc', 'reports', 'state'])
                self.assertEqual(s['state'], 'cached')
            self.assertEqual(sorted(doc['left_out']), ['illegal', 'misreads', 'no_stock', 'unconfirmed',
                                                       'unknown_legality'])
            self.assertEqual(doc['time_model'], model.TIME_MODEL)
        doc = json.loads(run(['prices', 'everus harbor', '--json'])[1])
        fig_keys = {'price', 'qty', 'level', 'level_name', 'boxes', 'ts_utc', 'age_h', 'age_mark', 'src', 'flags',
                    'others'}
        for r in doc['rows']:
            self.assertTrue(fig_keys <= set(r))
        alu = next(r for r in doc['rows'] if r['commodity'] == 'Aluminum')
        self.assertIsNone(alu['qty'])            # R-O3: unknown is null, never 0
        self.assertEqual(doc['left_out']['misreads'], 2)

    def test_R_O4_find_json_distances(self):
        doc = json.loads(run(['find', 'laranite', '--buy', '--system', 'stanton', '--near', 'area18', '--json'])[1])
        out = {r['terminal']: (r['distance_m'], r['distance_how']) for r in doc['rows']}
        self.assertEqual(out['ArcCorp Mining Area 045'], (500000090, 'body'))   # the moon's position, 300 km up
        self.assertEqual(out['Port Tressler'][1], 'pos')


class Policy(unittest.TestCase):
    def test_R_P5_cargodeck_names_dropped_at_parse(self):
        rows = json.loads((CACHE / 'cd_reports.json').read_text(encoding='utf-8'))['data']
        self.assertTrue(any('by' in r for r in rows))     # the trap is in the fixture
        for r in rows:
            self.assertFalse({'id', 'by', 'user'} & set(sources.strip_cd(r)))
        for rep in sources.cd_reports(rows):
            self.assertFalse(set(json.dumps(rep).split('"')) & set(PLAYER_NAMES))

    def test_R_P5_names_in_no_output(self):
        for argv in list(PINNED.values()) + [['list', 'commodities'], ['list', 'ships'],
                                              ['prices', 'port tressler', '--show-left-out', '--all']]:
            for extra in ([], ['--json']):
                text = run(argv + extra)[1]
                for n in PLAYER_NAMES:
                    self.assertNotIn(n, text)

    def test_R_P1_only_fetch_may_import_a_network_module(self):
        files = [TOOLS / 'trade.py'] + sorted((TOOLS / 'sctrade').glob('*.py'))
        pat = re.compile(r'^\s*(import|from)\s+(urllib|http|socket|requests|ssl)\b', re.M)
        for f in files:
            if f.name == 'fetch.py':
                continue
            self.assertIsNone(pat.search(f.read_text(encoding='utf-8')), f.name)

    def test_R_P2_no_token_words_in_code(self):
        for f in [TOOLS / 'trade.py'] + sorted((TOOLS / 'sctrade').glob('*.py')):
            code = '\n'.join(line for line in f.read_text(encoding='utf-8').splitlines()
                             if not line.lstrip().startswith('#'))
            for word in ('Authorization', 'Cookie', '/api/system/epoch', '/api/tools/'):
                self.assertNotIn(word, code, f.name)

    def test_R_P3_fixture_is_marked_invented(self):
        meta = json.loads((GAME / 'locations.json').read_text(encoding='utf-8'))['_meta']
        self.assertIn('invented', meta['note'])
        sha = json.loads((CACHE / 'uex_prices.json').read_text(encoding='utf-8'))['_meta']['sha256']
        self.assertEqual(sha, '0' * 64)


class Sources(unittest.TestCase):
    def test_R_F7_shape_checks(self):
        self.assertIsNone(sources.check('sctt_listings_page', {'content': [], 'page': {'totalPages': 1}}))
        self.assertEqual(sources.check('sctt_listings_page', {'page': {'totalPages': 1}}), 'content')
        self.assertEqual(sources.check('sctt_listings_page', {'content': [{'location': 'x'}],
                                                              'page': {'totalPages': 1}}), 'transaction')
        self.assertEqual(sources.check('uex_prices.json', {'status': 'error'}), 'status')
        self.assertIsNone(sources.check('cd_reports.json', []))
        self.assertEqual(sources.check('cd_reports.json', [{'time': 1}]), 'shop')
        self.assertEqual(sources.check('sctt_items.json', []), '[non-empty list]')
        self.assertIsNone(sources.check('uex_terminals.json', {'status': 'ok', 'data': [{'name': 'x'}]}))

    def test_5_1_sides_levels_and_qty(self):
        rows = json.loads((CACHE / 'sctt_listings.json').read_text(encoding='utf-8'))['data']
        reps, dups = sources.sctt_reports(rows)
        self.assertEqual(dups, 1)                       # R-T1: the duplicate row
        alu = [r for r in reps if r['commodity_raw'] == 'aluminum' and r['price'] == 310][0]
        self.assertEqual((alu['side'], alu['qty'], alu['level']), ('buy', None, 5))   # qty 250,000 -> null
        lar = [r for r in reps if r['commodity_raw'] == 'laranite (raw)' and r['price'] == 3100][0]
        self.assertEqual((lar['side'], lar['level']), ('sell', 7))
        cd = sources.cd_reports([{'time': 0.5e12, 'shop': 'a', 'item': 'b', 'action': 'SELLS', 'price': 5,
                                  'qty': None, 'inv': 7, 'status': 'VERY HIGH'}])[0]
        self.assertEqual((cd['side'], cd['qty'], cd['level']), ('buy', 7, 6))
        uex = sources.uex_reports([{'id_terminal': 1, 'commodity_name': 'x', 'price_buy': 10, 'price_sell': 12,
                                    'scu_buy': 3, 'scu_sell_stock': 4, 'scu_sell': 50, 'status_buy': 0,
                                    'status_sell': 2, 'date_modified': 1.8e9}])
        self.assertEqual([(r['side'], r['level'], r['demand']) for r in uex], [('buy', None, None), ('sell', 2, 50)])


class Names(unittest.TestCase):
    def setUp(self):
        self.ds = dataset()

    def test_R_N1_aliases_merge_one_place(self):
        cm = self.ds.places['pyro/checkmate']        # UEX "Checkmate Station" + SCTT "pyro > checkmate"
        self.assertEqual(cm['srcs'], ['SCTT', 'CD', 'UEX'])  # and CD's "Pyro > Checkmate" (the leading scan, T938)
        gw = self.ds.places['stanton/pyrogateway']   # UEX "Pyro Gateway (Stanton)" + SCTT "pyro gateway"
        self.assertEqual(gw['srcs'], ['SCTT', 'UEX'])
        self.assertEqual(names.norm('Pyro Gateway (Stanton)'), 'pyrogateway')
        self.assertIn('stanton/seraphimstation', self.ds.places)   # CD's doubled last segment

    def test_R_N1_shop_only_where_several(self):
        shops = sorted(self.ds.terminals[t]['shop'] or '-' for t in self.ds.terminals_of('stanton/area18'))
        self.assertEqual(shops, ['-', 'IO Tower', 'TDD'])
        self.assertEqual(self.ds.terminals_of('stanton/lorville'), ['stanton/lorville'])   # one UEX terminal: no shop

    def test_R_N2_names_one_source_gives_alone(self):
        self.assertEqual(self.ds.alone['places'], {'SCTT': {'Gaslight (not in the game table)': 1},
                                                   'CD': {'Seraphim Station': 1}})
        self.assertIsNone(self.ds.places['pyro/gaslight']['pos'])

    def test_R_N3_positions(self):
        self.assertEqual(self.ds.places['stanton/everusharbor']['pos_how'], 'pos')
        out = self.ds.places['stanton/arccorpminingarea045']
        self.assertEqual((out['pos_how'], out['pos']), ('body', [18500000000, -24000000000, 0]))

    def test_R_N4_ore_and_raw_are_one(self):
        self.assertEqual(names.norm_commodity('Laranite (Raw)'), names.norm_commodity('Laranite (Ore)'))
        self.assertNotEqual(names.norm_commodity('Laranite'), names.norm_commodity('Laranite (Ore)'))
        lar = self.ds.commodities[names.norm_commodity('laranite (raw)')]
        self.assertEqual((lar['name'], lar['srcs']), ('Laranite (Raw)', ['SCTT', 'UEX']))

    def test_R_N5_resolving(self):
        for t in ('ox', 'golem ox', 'Golem OX', 'GOLEM-OX'):
            self.assertEqual(self.ds.ship(t)['name'], 'Drake Golem OX')
        self.assertEqual(self.ds.ship('golem')['name'], 'Drake Golem')     # exact before prefix
        self.assertEqual(len(self.ds.resolve_place('area18')), 3)           # a city means all its shops
        self.assertEqual(self.ds.resolve_place('a18'), self.ds.resolve_place('Area18'))
        self.assertEqual(self.ds.resolve_place('tdd'), ['stanton/area18/tdd'])
        self.assertEqual(self.ds.resolve_place('tress'), ['stanton/porttressler'])   # unique prefix
        with self.assertRaises(names.Unresolved) as e:
            self.ds.resolve_place('ar')
        self.assertTrue(e.exception.candidates)
        code, text = run(['prices', 'ar'])
        self.assertEqual(code, 2)
        self.assertIn('Area18', text)
        self.assertIn('ArcCorp Mining Area 045', text)
        code, text = run(['prices', 'nowhere at all'])
        self.assertEqual((code, text.strip()), (2, 'no place matches "nowhere at all"'))
        self.assertEqual(run(['find', 'zz', '--sell'])[0], 2)

    def test_R_N6_ship_values(self):
        ox = self.ds.ship('ox')
        self.assertEqual((ox['cargo_scu'], ox['cargo_how'], ox['max_box'], ox['max_box_how']), (64, 'game', 32, 'SCTT'))
        self.assertEqual((ox['qt_speed'], ox['qt_drive']), (240000000.0, 'Colossus'))
        lib = self.ds.ship('lib')
        self.assertEqual((lib['cargo_scu'], lib['qt_speed']), (400, None))     # no drive in the store: unknown
        self.assertIsNone(self.ds.ship('golem')['cargo_scu'])                  # 0 SCU in the game: unknown
        o = self.ds.ship('ox', scu=48, max_box=16, qt_mm=200)
        self.assertEqual((o['cargo_scu'], o['max_box'], o['qt_speed'], o['qt_how']), (48, 16, 200e6, '--qt-speed'))
        with tempfile.TemporaryDirectory() as d:                               # every optional input missing
            bare = dataset(store=Path(d) / 'none.json', game_dir=Path(d))
            s = bare.ship('ox')
            self.assertEqual((s['cargo_scu'], s['qt_speed'], s['at'], s['max_box']), (None, None, None, 32))
            self.assertEqual(bare.game.found, {'ships': False, 'locations': False, 'components': False,
                                               'store': False})
            self.assertIsNone(bare.places['stanton/everusharbor']['pos'])

    def test_R_N7_start_from_the_store(self):
        self.assertEqual(self.ds.ship('ox')['at'], 'stanton/area18')
        self.assertEqual(self.ds.ship('lib')['at'], 'stanton/porttressler')   # place:port_tressler: _ and - alike


class Figures(unittest.TestCase):
    def setUp(self):
        self.ds = dataset()
        self.k = lambda place, com, side: (place, names.norm_commodity(com), side)

    def test_R_M1_each_misread_with_its_reason(self):
        # R-T1: the fixture's planted misreads each leave with a reason (R-M1 rewritten: 3,300 beside
        # 310 is a digit in front, (d)(i); 22,000 is 8 x 2,750 but first a digit in front of 2,000, (d)(ii))
        got = {(x['src'], self.ds.commodities[x['commodity']]['name'], x['reason']) for x in self.ds.left_out}
        self.assertEqual(got, {('SCTT', 'Aluminum', 'digit'), ('SCTT', 'Souvenirs', 'not_traded'),
                               ('CD', 'Agricium', 'digit')})
        code, text = run(['prices', 'port tressler', '--show-left-out'])
        self.assertIn("CD sell Agricium 22,000 at Port Tressler (1h): a digit too many, a digit in front of 2,000", text)
        with TempCache() as tc:      # (c) still catches a box price whose rest is no price: 11,000 = 4 x 2,750
            tc.edit('cd_reports.json', lambda o: o['data'][0].update(price=11000))
            box = [x for x in dataset(tc.cache).left_out if x['reason'] == 'box_price']
            self.assertEqual([(x['price'], x['why']) for x in box], [(11000.0, "4 x UEX's 2,750")])

    def test_R_M1_median_rule_without_UEX(self):
        with TempCache() as tc:
            tc.edit('uex_commodities.json', lambda o: o.update(data=[c for c in o['data'] if c['name'] != 'Stims']))

            def more(o):
                base = o['data'][0]
                for i, (loc, price) in enumerate([('pyro > checkmate', 410), ('stanton > hurston > everus harbor', 390),
                                                  ('stanton > hurston > lorville', 4000),
                                                  ('stanton > arccorp > area18', 405)]):
                    r = copy.deepcopy(base)
                    r.update(location=loc, transaction='BUYS', commodity='stims', price=price,
                             batchId=f'f0000000-0000-4000-8000-00000000010{i}')
                    o['data'].append(r)
            tc.edit('sctt_listings.json', more)
            ds = dataset(tc.cache)
            why = [x for x in ds.left_out if ds.commodities[x['commodity']]['name'] == 'Stims']
            self.assertEqual([(x['price'], x['reason']) for x in why], [(4000.0, 'band')])   # 4000 / median 400

    def test_R_M1_unchecked_with_few_reports(self):
        f = self.ds.figures[self.k('stanton/everusharbor', 'Party Favors', 'sell')]
        self.assertIn('unchecked', f['flags'])
        self.assertIsNone(self.ds.commodities[names.norm_commodity('Party Favors')]['illegal'])   # R-M4

    def test_R_M2_ages(self):
        f = self.ds.figures[self.k('stanton/everusharbor', 'Medical Supplies', 'sell')]
        self.assertEqual((f['src'], f['age_mark']), ('UEX', 'fresh'))
        self.assertEqual(render.age_text(12 * 24 + 1, 'stale'), '12d stale')
        self.assertEqual([render.age_text(h, None) for h in (0.75, 3.5, 30)], ['45m', '3h', '1d'])
        self.assertEqual((model.age_mark(24), model.age_mark(24.1), model.age_mark(7 * 24 + 0.1)),
                         ('fresh', None, 'stale'))
        gold = self.k('stanton/everusharbor', 'Gold', 'sell')
        self.assertEqual(self.ds.figures[gold]['src'], 'UEX')            # the 40-day SCTT report is not used
        short = dataset(max_age=1)
        self.assertNotIn(self.k('stanton/everusharbor', 'Hydrogen', 'buy')[:2] + ('x',), short.figures)
        self.assertEqual(short.figures[self.k('stanton/arccorpminingarea045', 'Laranite (Raw)', 'buy')]['src'], 'UEX')
        self.assertNotIn(self.k('stanton/area18/iotower', 'Medical Supplies', 'sell'), short.figures)
        self.assertIn(self.k('stanton/area18/iotower', 'Medical Supplies', 'sell'), short.old)

    def test_R_M3_newest_wins_others_ride_along(self):
        f = self.ds.figures[self.k('stanton/everusharbor', 'Hydrogen', 'buy')]
        self.assertEqual((f['src'], f['price']), ('CD', 110.0))
        self.assertEqual([(o['src'], o['price']) for o in f['others']], [('SCTT', 105.0), ('UEX', 90.0)])
        self.assertEqual(f['flags'], ['sources differ'])                 # UEX 90 is 18 % off
        m = self.ds.figures[self.k('stanton/everusharbor', 'Medical Supplies', 'sell')]
        self.assertEqual(m['flags'], [])                                 # SCTT 1,950 is 2.5 % off

    def test_R_M4_legality(self):
        self.assertTrue(self.ds.commodities['widow']['illegal'])
        self.assertFalse(self.ds.commodities['gold']['illegal'])
        code, text = run(['find', 'widow', '--sell'])
        self.assertIn('ILLEGAL [ref UEX]', text.splitlines()[0])

    def test_R_O3_unknown_is_a_question_mark(self):
        text = run(['prices', 'everus harbor'])[1]
        alu = next(line for line in text.splitlines() if 'Aluminum' in line)
        self.assertRegex(alu, r'310\s+\?\s+high')
        text = run(['find', 'laranite', '--sell', '--unconfirmed'])[1]      # Everus Harbor's is SCTT's alone
        self.assertRegex(next(line for line in text.splitlines() if 'Everus' in line), r'full\s+\?\s+1h')

    def test_prices_all_shows_old_reports(self):
        with TempCache() as tc:
            tc.edit('uex_prices.json', lambda o: o.update(data=[r for r in o['data'] if r['id_terminal'] != 101]))
            text = run(['prices', 'everus harbor', '--all', '--cache', str(tc.cache)])[1]
            self.assertRegex(text, r'sell\s+Gold\s+6,600.*40d old')
            self.assertNotIn('6,600', run(['prices', 'everus harbor', '--cache', str(tc.cache)])[1])

    def test_no_rows_says_why(self):
        code, text = run(['prices', 'seraphim', '--commodity', 'gold'])
        self.assertEqual(code, 0)
        self.assertIn('No reports for Gold at Seraphim Station in the last 30 days', text)
        code, text = run(['find', 'souvenirs', '--buy'])
        self.assertIn('No reports of Souvenirs being sold in any system in the last 30 days.', text)


class ExitCodes(unittest.TestCase):
    def test_R_O6_empty_cache_is_exit_3(self):
        with tempfile.TemporaryDirectory() as d:
            for argv in (['prices', 'everus harbor'], ['find', 'gold', '--sell'], ['list', 'places']):
                code, text = run(argv + ['--cache', d])
                self.assertEqual(code, 3)
                self.assertIn('No usable data: SCTT has no cache', text)
                self.assertIn('trade.py refresh', text)

    def test_R_O6_expired_cache_is_exit_4_with_the_warning_first(self):
        code, text = run(['prices', 'everus harbor', '--now', '2026-12-16T04:00:00Z'])
        self.assertEqual(code, 4)
        first = text.splitlines()[0]
        self.assertEqual(first, 'WARNING: SCTT could not be refreshed (--offline); its data is 1h old')
        self.assertIn('WARNING: CD could not be refreshed (--offline); its data is 1h old', text)
        doc = json.loads(run(['prices', 'everus harbor', '--now', '2026-12-16T04:00:00Z', '--json'])[1])
        self.assertEqual(len(doc['warnings']), 3)
        self.assertEqual(doc['sources']['CD']['state'], 'expired')

    def test_R_O6_one_source_missing_still_answers(self):
        with TempCache() as tc:
            (tc.cache / 'cd_reports.json').unlink()
            code, text = run(['prices', 'everus harbor', '--cache', str(tc.cache)])
            self.assertEqual(code, 0)
            self.assertIn('CD no data', text)

    @unittest.skipIf((TOOLS / 'sctrade' / 'routes.py').exists(), 'stage B is built')
    def test_R_C3_routes_not_built_yet(self):
        self.assertEqual(run(['routes', '--ship', 'ox']), (3, 'routes: not built yet (stage B)\n'))

    @unittest.skipIf((TOOLS / 'sctrade' / 'fetch.py').exists(), 'stage C is built')
    def test_R_C3_refresh_not_built_yet(self):
        self.assertEqual(run(['refresh']), (3, 'refresh: not built yet (stage C)\n'))

    def test_R_C3_seams(self):
        import inspect
        self.assertEqual(list(inspect.signature(model.load).parameters)[:3], ['cache_dir', 'now', 'max_age_days'])
        self.assertIn('terminals', model.Dataset.__doc__)

    def test_bad_arguments_are_exit_2(self):
        self.assertEqual(run(['find', 'gold'])[0], 2)          # neither --buy nor --sell
        self.assertEqual(run(['prices', 'x', '--now', 'yesterday'])[0], 2)


class Cache(unittest.TestCase):
    def test_atomic_write_and_states(self):
        with tempfile.TemporaryDirectory() as d:
            cache.write_atomic(Path(d) / 'cd_reports.json', {'_meta': {'fetched_utc': '2026-12-16T02:56:00Z'},
                                                             'data': []})
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ['cd_reports.json'])
            st = cache.file_states(d, cache.parse_utc(NOW))
            self.assertEqual((st['cd_reports.json']['age_s'], st['cd_reports.json']['expired']), (240.0, False))
            self.assertEqual((st['uex_prices.json']['found'], st['uex_prices.json']['problem']), (False, 'missing'))
            (Path(d) / 'uex_prices.json').write_text('{not json', encoding='utf-8')
            self.assertTrue(cache.read(d, 'uex_prices.json')[1].startswith('unreadable'))

    def test_R_C1_cache_and_now_flags(self):
        doc = json.loads(run(['status', '--json'])[1])
        self.assertEqual(doc['files']['cd_reports.json']['age_s'], 180.0)


# ---------------------------------------------------------------- the fix round (review T935)
# Every row below is invented (R-T1); real names of places and commodities only.
PT = 'stanton > microtech > port tressler'
PT_CD = 'Stanton > microTech > Port Tressler > Port Tressler'


def listing(loc, tx, com, price, ts, n):
    """One sc-trade.tools listing row (`tx` BUYS = the player's sell side)."""
    return {'location': loc, 'transaction': tx, 'commodity': com, 'price': price, 'quantity': 10,
            'saturation': 0.5, 'boxSizesInScu': None, 'batchId': f'f0000000-0000-4000-8000-0000000009{n:02d}',
            'timestamp': ts}


def cd_row(shop, action, item, price, ts, n):
    t = dt.datetime.fromisoformat(ts.replace('Z', '+00:00'))
    return {'time': int(t.timestamp() * 1000), 'shop': shop, 'item': item, 'action': action, 'price': price,
            'qty': None, 'status': 'MEDIUM', 'inv': 40, 'crowd': 'normal', 'conf': True, 'id': 9900 + n}


def uex_row(terminal, com, buy, sell, ts, scu_sell=100):
    t = dt.datetime.fromisoformat(ts.replace('Z', '+00:00'))
    return {'id_commodity': 0, 'id_terminal': terminal, 'price_buy': buy, 'price_sell': sell, 'scu_buy': 100 if buy else 0,
            'scu_sell_stock': 10, 'scu_sell': scu_sell, 'status_buy': 4 if buy else 0, 'status_sell': 3 if sell else 0,
            'container_sizes': '1,2,4,8,16,32', 'date_modified': int(t.timestamp()), 'commodity_name': com,
            'terminal_name': ''}


def misread_case(rows, avg=20000):
    """{(src, price, ts): (reason, off_average)} for invented Dymantium reports at Port Tressler, with
    UEX's average `avg` on the sell side. `rows`: (src, price, ts) with src SCTT or CD, all sell side."""
    with TempCache() as tc:
        tc.edit('uex_commodities.json', lambda o: o['data'].append({
            'id': 99, 'name': 'Dymantium', 'price_buy': 0, 'price_sell': avg, 'is_buyable': 1, 'is_sellable': 1,
            'is_illegal': 0, 'is_volatile_qt': 0, 'is_volatile_time': 0}))
        tc.edit('sctt_listings.json', lambda o: o['data'].extend(
            listing(PT, 'BUYS', 'dymantium', p, ts, i) for i, (s, p, ts) in enumerate(rows) if s == 'SCTT'))
        tc.edit('cd_reports.json', lambda o: o['data'].extend(
            cd_row(PT_CD, 'BUYS', 'Dymantium', p, ts, i) for i, (s, p, ts) in enumerate(rows) if s == 'CD'))
        ds = dataset(tc.cache)
        return {(r['src'], r['price'], cache.parse_utc(r['ts'])): (r['reason'], r['off_average']) for r in ds.reports
                if r['commodity'] == 'dymantium'}


def ts_h(hours_ago):
    """A listing timestamp `hours_ago` before the fixture's clock (NOW)."""
    t = cache.parse_utc(NOW) - dt.timedelta(hours=hours_ago)
    return t.strftime('%Y-%m-%dT%H:%M:%S.000+00:00')


class MisreadFilter(unittest.TestCase):
    """R-M1 rewritten (amendments T935): (b), (d) digit, (c) box, (a) band unless (e) agreement."""

    def reasons(self, rows):
        got = misread_case(rows)
        return [got[(s, float(p), cache.parse_utc(ts))] for s, p, ts in rows]

    def test_R_M1_constants(self):
        self.assertEqual((model.PRICE_BAND, model.DIGIT_TOL, model.AGREE, model.INDEPENDENT_H),
                         ((0.5, 1.5), 0.05, 0.10, 24))
        self.assertEqual(model.REASONS['band'], "outside 0.5 to 1.5 x the commodity's average")
        self.assertEqual([model.digit_rest(p) for p in (45600, 10500, 7, 121000, 1782)], [5600, None, None, 21000, 782])

    def test_R_M1_band_edges(self):
        for price, want in ((9800, ('band', False)), (10200, (None, False)), (29800, (None, False)),
                            (30200, ('band', False))):
            with self.subTest(price=price):
                self.assertEqual(self.reasons([('SCTT', price, ts_h(5))]), [want])

    def test_R_M1_d_i_digit_in_front_beside_the_true_price(self):
        self.assertEqual(self.reasons([('SCTT', 44300, ts_h(5)), ('SCTT', 4300, ts_h(30))])[0], ('digit', False))
        got = misread_case([('SCTT', 44300, ts_h(5)), ('CD', 4300, ts_h(30))])
        self.assertEqual(got[('SCTT', 44300.0, cache.parse_utc(ts_h(5)))], ('digit', False))

    def test_R_M1_d_ii_lone_price_above_the_band_whose_rest_is_in_it(self):
        self.assertEqual(self.reasons([('SCTT', 121000, ts_h(5))]), [('digit', False)])
        self.assertEqual(self.reasons([('SCTT', 37500, ts_h(5))]), [('band', False)])   # rest 7,500 under the band
        self.assertEqual(self.reasons([('SCTT', 27500, ts_h(5))]), [(None, False)])     # 1.4 x passes

    def test_R_M1_d_a_repeated_digit_misread_is_still_a_digit(self):
        week = [('SCTT', 44300, ts_h(5)), ('SCTT', 44300, ts_h(5 + 7 * 24)), ('SCTT', 4300, ts_h(30))]
        self.assertEqual([r[0] for r in self.reasons(week)], ['digit', 'digit', 'band'])
        lone = [('SCTT', 121000, ts_h(5)), ('SCTT', 121000, ts_h(5 + 7 * 24))]
        self.assertEqual(self.reasons(lone), [('digit', False), ('digit', False)])

    def test_R_M1_e_agreement_at_the_terminal(self):
        days3 = [('SCTT', 4300, ts_h(5)), ('SCTT', 4400, ts_h(5 + 72))]
        self.assertEqual(self.reasons(days3), [(None, True), (None, True)])
        hour = [('SCTT', 4300, ts_h(5)), ('SCTT', 4300.5, ts_h(5.5))]
        self.assertEqual(self.reasons(hour), [('band', False), ('band', False)])
        h25 = [('SCTT', 4300, ts_h(5)), ('SCTT', 4400, ts_h(30))]
        self.assertEqual(self.reasons(h25), [(None, True), (None, True)])
        h23 = [('SCTT', 4300, ts_h(5)), ('SCTT', 4400, ts_h(28))]
        self.assertEqual(self.reasons(h23), [('band', False), ('band', False)])
        two = [('SCTT', 4300, ts_h(5)), ('CD', 4400, ts_h(6))]
        self.assertEqual(self.reasons(two), [(None, True), (None, True)])
        apart = [('SCTT', 4300, ts_h(5)), ('SCTT', 4900, ts_h(5 + 72))]   # 12 % apart: no agreement
        self.assertEqual(self.reasons(apart), [('band', False), ('band', False)])

    def test_R_M1_e_flag_on_the_figure_and_in_prices(self):
        with TempCache() as tc:
            tc.edit('uex_commodities.json', lambda o: o['data'].append({
                'id': 99, 'name': 'Dymantium', 'price_buy': 0, 'price_sell': 20000, 'is_buyable': 1, 'is_sellable': 1,
                'is_illegal': 0, 'is_volatile_qt': 0, 'is_volatile_time': 0}))
            tc.edit('sctt_listings.json', lambda o: o['data'].extend([
                listing(PT, 'BUYS', 'dymantium', 4300, ts_h(5), 1), listing(PT, 'BUYS', 'dymantium', 44300, ts_h(6), 2),
                listing(PT, 'BUYS', 'dymantium', 4400, ts_h(80), 3)]))
            f = dataset(tc.cache).figures[('stanton/porttressler', 'dymantium', 'sell')]
            self.assertEqual(f['price'], 4300.0)
            self.assertIn('off average', f['flags'])
            code, text = run(['prices', 'port tressler', '--commodity', 'dymantium', '--show-left-out',
                              '--cache', str(tc.cache)])
            self.assertIn('[off average]', text)
            self.assertIn('SCTT sell Dymantium 44,300 at Port Tressler (6h): a digit too many, a digit in front of '
                          '4,300', text)
            st = run(['status', '--cache', str(tc.cache)])[1]
            self.assertRegex(st, r'not traded\s+digit\s+box price\s+band')
            self.assertEqual(dataset(tc.cache).sources['SCTT']['counts']['digit'], 2)   # 3,300 Aluminum and 44,300


class Backed(unittest.TestCase):
    """R-M5, R-M3 changed, R-R1 and R-O8: a figure no other source backs is `unconfirmed`, hidden from
    `routes` and `find` unless `--unconfirmed`, shown flagged by `prices` (the user's choice, Dec 16)."""
    LOR = ('stanton/lorville', 'laraniteore', 'sell')

    def test_R_M5_uex_alone_is_never_unconfirmed(self):
        ds = dataset()
        uex = [k for k, f in ds.figures.items() if f['src'] == 'UEX']
        self.assertTrue(uex)
        self.assertFalse([k for k in uex if 'unconfirmed' in ds.figures[k]['flags']])
        self.assertIn('unconfirmed', ds.figures[self.LOR]['flags'])          # the planted lone SCTT 3,700

    def test_R_M5_another_source_backs_the_same_source_does_not(self):
        got = misread_case([('SCTT', 20000, ts_h(5)), ('CD', 21000, ts_h(4))])     # 4.8 % apart: back each other
        with TempCache() as tc:
            tc.edit('uex_commodities.json', lambda o: o['data'].append({
                'id': 99, 'name': 'Dymantium', 'price_buy': 0, 'price_sell': 20000, 'is_buyable': 1, 'is_sellable': 1,
                'is_illegal': 0, 'is_volatile_qt': 0, 'is_volatile_time': 0}))
            tc.edit('sctt_listings.json', lambda o: o['data'].extend([
                listing(PT, 'BUYS', 'dymantium', 20000, ts_h(5), 1), listing(PT, 'BUYS', 'dymantium', 20500, ts_h(40), 2)]))
            f = dataset(tc.cache).figures[('stanton/porttressler', 'dymantium', 'sell')]
            self.assertEqual((f['price'], f['flags']), (20000.0, ['unconfirmed']))   # two SCTT reports that agree
            tc.edit('cd_reports.json', lambda o: o['data'].append(
                cd_row(PT_CD, 'BUYS', 'Dymantium', 21000, ts_h(4), 1)))
            f = dataset(tc.cache).figures[('stanton/porttressler', 'dymantium', 'sell')]
            self.assertEqual((f['src'], f['price'], f['flags']), ('CD', 21000.0, []))
            self.assertEqual([(o['src'], o['price'], o['unconfirmed']) for o in f['others']], [('SCTT', 20000.0, False)])
        self.assertEqual(len(got), 2)

    def test_R_M3_older_backed_report_is_the_figure_newer_one_beside_it(self):
        ds = dataset()
        f = ds.figures[('stanton/area18/tdd', 'gold', 'sell')]
        self.assertEqual((f['src'], f['price']), ('UEX', 7000))
        self.assertEqual([(o['src'], o['price'], o['unconfirmed']) for o in f['others']], [('SCTT', 8200.0, True)])
        self.assertNotIn('unconfirmed', f['flags'])
        self.assertIn('SCTT 8,200? 30m', run(['prices', 'area18', '--commodity', 'gold'])[1])

    def test_R_O8_find_leaves_it_out_counts_it_and_shows_it_with_the_flag(self):
        text = run(['find', 'laranite', '--sell'])[1]
        self.assertNotIn('Lorville', text)
        self.assertIn('2 unconfirmed prices left out (--unconfirmed).', text)
        text = run(['find', 'laranite', '--sell', '--unconfirmed'])[1]
        self.assertRegex(text, r'\n1\s+Lorville\s+3,700 .*\[unconfirmed\]')
        self.assertNotIn('left out (--unconfirmed)', text)
        doc = json.loads(run(['find', 'laranite', '--sell', '--json'])[1])
        self.assertEqual(doc['left_out']['unconfirmed'], 2)
        doc = json.loads(run(['find', 'laranite', '--sell', '--json', '--unconfirmed'])[1])
        self.assertIn('unconfirmed', doc['rows'][0]['flags'])
        for line in ('prices', 'lorville'), ('prices', 'lorville', '--commodity', 'laranite'):
            self.assertRegex(run(list(line))[1], r'sell\s+Laranite \(Raw\)\s+3,700 .*\[unconfirmed\]')
        doc = json.loads(run(['prices', 'area18', '--json'])[1])
        gold = next(r for r in doc['rows'] if r['commodity'] == 'Gold')
        self.assertEqual(gold['others'], [{'src': 'SCTT', 'price': 8200.0, 'ts_utc': '2026-12-16T02:30:00Z',
                                           'unconfirmed': True}])

    def test_R_R1_routes_leave_it_out_count_it_and_list_it_flagged(self):
        argv = ['routes', '--ship', 'ox', '--legs', '1', '--top', '100', '--json']
        doc = json.loads(run(argv)[1])
        self.assertFalse([r for r in doc['rows'] if 'unconfirmed' in r['flags']])
        self.assertFalse([r for r in doc['rows'] if r['legs'][0]['sell']['terminal'] == 'Lorville'
                          and r['legs'][0]['commodity'] == 'Laranite (Raw)'])
        n = doc['left_out']['unconfirmed']
        self.assertGreater(n, 0)
        self.assertIn(f'{n} on unconfirmed prices (--unconfirmed)', run(argv[:-1])[1])
        doc = json.loads(run(argv + ['--unconfirmed'])[1])
        top = doc['rows'][0]
        self.assertEqual((top['legs'][0]['sell']['terminal'], top['legs'][0]['commodity']), ('Lorville', 'Laranite (Raw)'))
        self.assertIn('unconfirmed', top['flags'])
        self.assertIn('unconfirmed', top['legs'][0]['sell']['flags'])
        self.assertEqual(doc['left_out']['unconfirmed'], 0)
        self.assertNotIn('(--unconfirmed)', run(argv[:-1] + ['--unconfirmed'])[1])


class ShipNames(unittest.TestCase):
    """R-N5 (review T935 S5: an ambiguous ship name) and R-N5a (a leading "the")."""

    def test_R_N5_ambiguous_ship_is_exit_2_with_both_candidates(self):
        ds = dataset()
        with self.assertRaises(names.Unresolved) as cm:
            ds.ship('gol')                                  # a prefix of Golem and of Golem OX
        self.assertEqual(cm.exception.candidates, ['Golem', 'Golem OX'])
        self.assertEqual(run(['routes', '--ship', 'gol']), (2, '"gol" matches more than one ship: Golem, Golem OX\n'))

    def test_R_N5a_a_leading_the_is_dropped(self):
        ds = dataset()
        for a, b in (('the OX', 'ox'), ('The Golem OX', 'golem ox')):
            self.assertEqual(ds.ship(a), ds.ship(b))
        self.assertEqual(ds.resolve_place('the area18'), ds.resolve_place('area18'))
        self.assertEqual(ds.resolve_commodity('the laranite'), ds.resolve_commodity('laranite'))
        self.assertEqual(run(['routes', '--ship', 'the'])[0], 2)
        self.assertEqual(run(['prices', 'The'])[0], 2)


class ShopsAndSystems(unittest.TestCase):
    """R-N1a (a report that names no shop joins its place's shop) and R-N1b (one-segment paths)."""

    def test_R_N1a_one_shop_has_it(self):
        ds = dataset()
        rep = next(r for r in ds.reports if r['src'] == 'SCTT' and r['commodity'] == 'laraniteore'
                   and r['side'] == 'sell' and r['price'] == 3150)
        self.assertEqual(rep['terminal'], 'stanton/area18/tdd')
        f = ds.figures[('stanton/area18/tdd', 'laraniteore', 'sell')]   # UEX newer: UEX's figure, SCTT beside it
        self.assertEqual((f['src'], f['price'], [(o['src'], o['price']) for o in f['others']]),
                         ('UEX', 3200, [('SCTT', 3150.0)]))
        agri = next(r for r in ds.reports if r['commodity'] == 'agricium' and r['src'] == 'SCTT')
        self.assertEqual(agri['terminal'], 'stanton/area18')      # no Area18 shop has Agricium: stays
        code, text = run(['find', 'laranite', '--sell'])
        self.assertNotRegex(text, r'\n\s*\d+\s+Area18\s{2,}')      # no bare city beside `Area18 / TDD`
        self.assertIn('Area18 / TDD', text)

    def test_R_N1a_several_shops_nearest_UEX_price_then_the_name(self):
        with TempCache() as tc:
            tc.edit('uex_prices.json', lambda o: o['data'].append(uex_row(103, 'Gold', 0, 9000, '2026-12-15T20:00:00Z')))
            tc.edit('sctt_listings.json', lambda o: o['data'].extend([
                listing('stanton > arccorp > area18', 'BUYS', 'gold', 8800, ts_h(10), 1),
                listing('stanton > arccorp > area18', 'BUYS', 'gold', 7100, ts_h(11), 2),
                listing('stanton > arccorp > area18', 'BUYS', 'gold', 8000, ts_h(12), 3)]))
            ds = dataset(tc.cache)
            got = {r['price']: r['terminal'] for r in ds.reports if r['commodity'] == 'gold' and r['src'] == 'SCTT'
                   and r['price'] in (8800, 7100, 8000)}
            self.assertEqual(got, {8800.0: 'stanton/area18/iotower', 7100.0: 'stanton/area18/tdd',
                                   8000.0: 'stanton/area18/iotower'})   # 8,000: 1,000 from both, "IO Tower" first

    def test_R_N1a_newer_report_within_10_percent_is_the_figure(self):
        with TempCache() as tc:
            tc.edit('sctt_listings.json', lambda o: o['data'].append(
                listing('stanton > arccorp > area18', 'SELLS', 'stims', 280, ts_h(0.5), 1)))
            f = dataset(tc.cache).figures[('stanton/area18/tdd', 'stims', 'buy')]
            self.assertEqual((f['src'], f['price'], [(o['src'], o['price']) for o in f['others']]),
                             ('SCTT', 280.0, [('UEX', 270)]))

    def test_R_N1a_empty_shopless_terminal_leaves_the_index(self):
        self.assertIn('stanton/area18', dataset().terminals)       # the Agricium report stays on it
        with TempCache() as tc:
            tc.edit('sctt_listings.json', lambda o: o.update(data=[r for r in o['data'] if r['commodity'] != 'agricium']))
            ds = dataset(tc.cache)
            self.assertNotIn('stanton/area18', ds.terminals)
            self.assertEqual(ds.places['stanton/area18']['srcs'], ['SCTT', 'UEX'])
            text = run(['prices', 'area18', '--cache', str(tc.cache)])[1]
            self.assertNotRegex(text, r'\n(buy|sell)\s+-\s')

    def test_R_N1b_one_segment_path_takes_the_sites_system(self):
        with TempCache() as tc:
            def twin(o):      # a second Pyro Gateway in the game table: the game alone cannot say which
                o['locations']['RR_JP_FixtureTwin'] = dict(o['locations']['RR_JP_StantonPyro'], system='Pyro',
                                                            place='pyro-gateway-pyro', pos=[1, 2, 0])
            p = tc.dir / 'game' / 'locations.json'
            obj = json.loads(p.read_text(encoding='utf-8'))
            twin(obj)
            p.write_text(json.dumps(obj), encoding='utf-8')
            ds = dataset(tc.cache, game_dir=tc.dir / 'game', store=tc.dir / 'game' / 'state.json')
            self.assertNotIn('?/pyrogateway', ds.places)
            f = ds.figures[('stanton/pyrogateway', 'hydrogen', 'buy')]
            self.assertEqual(sorted([f['src']] + [o['src'] for o in f['others']]), ['SCTT', 'UEX'])
            tc.edit('sctt_locations.json', lambda o: o['data'].append({'name': 'Pyro > Pyro Gateway',
                                                                        'type': 'Space station'}))
            ds = dataset(tc.cache, game_dir=tc.dir / 'game', store=tc.dir / 'game' / 'state.json')
            self.assertIn('?/pyrogateway', ds.places)                # two entries: the game decides, and cannot


DYM = ('stanton/porttressler', 'dymantium', 'sell')


def lead_case(rows):
    """The figure for invented Dymantium sell reports at Port Tressler (UEX's average 20,000):
    `rows` are (src, price, hours old) with src UEX, SCTT or CD."""
    with TempCache() as tc:
        tc.edit('uex_commodities.json', lambda o: o['data'].append({
            'id': 99, 'name': 'Dymantium', 'price_buy': 0, 'price_sell': 20000, 'is_buyable': 1, 'is_sellable': 1,
            'is_illegal': 0, 'is_volatile_qt': 0, 'is_volatile_time': 0}))
        tc.edit('uex_prices.json', lambda o: o['data'].extend(
            uex_row(104, 'Dymantium', 0, p, ts_h(h)) for s, p, h in rows if s == 'UEX'))
        tc.edit('sctt_listings.json', lambda o: o['data'].extend(
            listing(PT, 'BUYS', 'dymantium', p, ts_h(h), i) for i, (s, p, h) in enumerate(rows) if s == 'SCTT'))
        tc.edit('cd_reports.json', lambda o: o['data'].extend(
            cd_row(PT_CD, 'BUYS', 'Dymantium', p, ts_h(h), i) for i, (s, p, h) in enumerate(rows) if s == 'CD'))
        ds = dataset(tc.cache)
        return ds.figures.get(DYM) or ds.old.get(DYM)


def beside(f):
    return [(o['src'], o['price'], o['unconfirmed']) for o in f['others']]


class LeadingScan(unittest.TestCase):
    """Plan T938 R-X1 to R-X4 (the user's answer (a) to Q1, Dec 17): a fresh CargoDeck scan leads,
    bounded. The six rows of PLAN 4.3's table, UEX's row 21 h old in each but the fourth."""

    def test_R_X1_constants(self):
        self.assertEqual((model.CD_LEAD_H, model.CD_MOVE), (72, 0.25))

    def test_R_X1_row1_fresh_scan_within_25_percent_leads(self):
        f = lead_case([('UEX', 20000, 21), ('CD', 23000, 0.1)])
        self.assertEqual((f['src'], f['price'], f['flags']), ('CD', 23000.0, ['one scan']))
        self.assertEqual(beside(f), [('UEX', 20000, False)])

    def test_R_X1_row2_scan_past_25_percent_does_not_lead(self):
        f = lead_case([('UEX', 20000, 21), ('CD', 27500, 0.1)])          # 27 % of the larger
        self.assertEqual((f['src'], f['price'], f['flags']), ('UEX', 20000, ['sources differ']))
        self.assertEqual(beside(f), [('CD', 27500.0, True)])

    def test_R_X1_row3_scan_within_10_percent_is_backed_as_before_no_flag(self):
        f = lead_case([('UEX', 20000, 21), ('CD', 20500, 0.1)])          # R-M5 first, unchanged
        self.assertEqual((f['src'], f['price'], f['flags']), ('CD', 20500.0, []))
        self.assertEqual(beside(f), [('UEX', 20000, False)])

    def test_R_X1_row4_scan_older_than_72_hours_does_not_lead(self):
        f = lead_case([('UEX', 20000, 6 * 24), ('CD', 23000, 80)])
        self.assertEqual((f['src'], f['price'], f['flags']), ('UEX', 20000, []))
        self.assertEqual(beside(f), [('CD', 23000.0, True)])

    def test_R_X1_row5_scan_not_the_newest_does_not_lead(self):
        f = lead_case([('UEX', 20000, 21), ('CD', 23000, 0.1), ('SCTT', 26000, 2 / 60)])
        self.assertEqual((f['src'], f['price']), ('UEX', 20000))
        self.assertNotIn('one scan', f['flags'])
        self.assertEqual(beside(f), [('SCTT', 26000.0, True), ('CD', 23000.0, True)])

    def test_R_X1_b_a_scan_as_new_as_the_newest_other_report_does_not_lead(self):
        # Review T942 N1: (b) is "newer than", strictly; a tie does not lead (the mutation `>=` fails this).
        for rows in ([('UEX', 20000, 21), ('CD', 23000, 0.1), ('SCTT', 26000, 0.1)],    # row 5, tied
                     [('UEX', 20000, 0.1), ('CD', 23000, 0.1)]):                       # UEX's own, tied
            with self.subTest(rows=rows):
                f = lead_case(rows)
                self.assertEqual((f['src'], f['price']), ('UEX', 20000))
                self.assertNotIn('one scan', f['flags'])

    def test_R_X1_row6_scan_alone_stays_unconfirmed(self):
        f = lead_case([('CD', 23000, 0.1)])
        self.assertEqual((f['src'], f['price'], f['flags']), ('CD', 23000.0, ['unconfirmed']))

    def test_R_X1_a_exactly_72_hours_leads_a_minute_older_does_not(self):
        f = lead_case([('UEX', 20000, 100), ('CD', 23000, 72)])
        self.assertEqual((f['src'], f['flags']), ('CD', ['one scan']))
        f = lead_case([('UEX', 20000, 100), ('CD', 23000, 72 + 1 / 60)])
        self.assertEqual((f['src'], f['flags']), ('UEX', []))

    def test_R_X1_c_exactly_25_percent_leads_just_past_does_not(self):
        f = lead_case([('UEX', 15000, 21), ('CD', 20000, 0.1)])          # 5,000 = 25 % of 20,000
        self.assertEqual((f['src'], f['flags']), ('CD', ['sources differ', 'one scan']))
        f = lead_case([('UEX', 15000, 21), ('CD', 20001, 0.1)])
        self.assertEqual((f['src'], f['flags']), ('UEX', ['sources differ']))

    def test_R_X1_c_measured_against_the_newest_other_source(self):
        f = lead_case([('UEX', 15000, 21), ('SCTT', 20000, 5), ('CD', 23000, 0.1)])   # 13 % of SCTT, 35 % of UEX
        self.assertEqual((f['src'], f['flags']), ('CD', ['sources differ', 'one scan']))
        f = lead_case([('UEX', 15000, 5), ('SCTT', 20000, 21), ('CD', 23000, 0.1)])   # 35 % of the newest, UEX
        self.assertEqual(f['src'], 'UEX')

    def test_R_X1_two_scans_of_one_key_both_leading_the_newer_is_the_figure(self):
        f = lead_case([('UEX', 20000, 21), ('CD', 23000, 3), ('CD', 22500, 0.5)])
        self.assertEqual((f['src'], f['price'], f['flags']), ('CD', 22500.0, ['one scan']))
        f = lead_case([('UEX', 20000, 21), ('CD', 22500, 3), ('CD', 23000, 0.5)])
        self.assertEqual((f['src'], f['price'], f['flags']), ('CD', 23000.0, ['one scan']))

    def test_R_X1_a_sctt_report_never_leads(self):
        f = lead_case([('UEX', 20000, 21), ('SCTT', 23000, 0.1)])
        self.assertEqual((f['src'], f['flags']), ('UEX', []))
        self.assertEqual(beside(f), [('SCTT', 23000.0, True)])

    def test_R_X2_one_scan_and_unconfirmed_never_on_one_figure(self):
        ds = dataset()
        both = [k for k, f in ds.figures.items() if {'one scan', 'unconfirmed'} <= set(f['flags'])]
        self.assertEqual(both, [])
        f = ds.figures[('pyro/checkmate', 'hydrogen', 'buy')]          # the fixture's planted leading scan
        self.assertEqual((f['src'], f['price'], f['flags']), ('CD', 106.0, ['one scan']))
        self.assertEqual(beside(f), [('UEX', 95.0, False)])

    def test_R_X3_find_lists_it_flagged_prices_and_json_carry_it(self):
        text = run(['find', 'hydrogen', '--buy'])[1]
        self.assertRegex(text, r'\n\d+\s+Checkmate\s+106\s.*\[one scan\]')
        self.assertNotIn('left out (--unconfirmed)', text)
        doc = json.loads(run(['find', 'hydrogen', '--buy', '--json'])[1])
        cm = next(r for r in doc['rows'] if r['terminal'] == 'Checkmate')
        self.assertEqual(cm['flags'], ['one scan'])
        self.assertRegex(run(['prices', 'checkmate', '--commodity', 'hydrogen'])[1],
                         r'buy\s+Hydrogen\s+106 .*UEX 95 5h  \[one scan\]')
        text = run(['find', 'laranite', '--sell'])[1]                 # the lone SCTT figures stay out
        self.assertNotIn('Lorville', text)
        self.assertIn('2 unconfirmed prices left out (--unconfirmed).', text)

    def test_R_X4_status_counts_figures_on_one_scan(self):
        text = run(['status'])[1]
        self.assertIn('\nFigures on one scan: 1\n', text)
        with TempCache() as tc:
            tc.edit('cd_reports.json', lambda o: o['data'].pop())    # the planted scan out: none left
            self.assertIn('\nFigures on one scan: 0\n', run(['status', '--cache', str(tc.cache)])[1])


if __name__ == '__main__':
    unittest.main()
