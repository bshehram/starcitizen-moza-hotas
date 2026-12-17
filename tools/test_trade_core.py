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
            self.assertEqual(sorted(doc['left_out']), ['illegal', 'misreads', 'no_stock', 'unknown_legality'])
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
        self.assertEqual(cm['srcs'], ['SCTT', 'UEX'])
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
        got = {(x['src'], self.ds.commodities[x['commodity']]['name'], x['reason']) for x in self.ds.left_out}
        self.assertEqual(got, {('SCTT', 'Aluminum', 'band'), ('SCTT', 'Souvenirs', 'not_traded'),
                               ('CD', 'Agricium', 'box_price')})
        box = next(x for x in self.ds.left_out if x['reason'] == 'box_price')
        self.assertEqual(box['why'], "8 x UEX's 2,750")
        code, text = run(['prices', 'port tressler', '--show-left-out'])
        self.assertIn("CD sell Agricium 22,000 at Port Tressler (1h): a whole box's price, 8 x UEX's 2,750", text)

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
        text = run(['find', 'laranite', '--sell'])[1]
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
            cache.write_atomic(Path(d) / 'cd_reports.json', {'_meta': {'fetched_utc': '2026-12-16T02:50:00Z'},
                                                             'data': []})
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ['cd_reports.json'])
            st = cache.file_states(d, cache.parse_utc(NOW))
            self.assertEqual((st['cd_reports.json']['age_s'], st['cd_reports.json']['expired']), (600.0, False))
            self.assertEqual((st['uex_prices.json']['found'], st['uex_prices.json']['problem']), (False, 'missing'))
            (Path(d) / 'uex_prices.json').write_text('{not json', encoding='utf-8')
            self.assertTrue(cache.read(d, 'uex_prices.json')[1].startswith('unreadable'))

    def test_R_C1_cache_and_now_flags(self):
        doc = json.loads(run(['status', '--json'])[1])
        self.assertEqual(doc['files']['cd_reports.json']['age_s'], 600.0)


if __name__ == '__main__':
    unittest.main()
