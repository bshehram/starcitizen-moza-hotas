"""Tests of `trade.py sell` (plan T964 SW1 and SW1b: H-T1 to H-T9, P15, P18's first half in `Stock`):
`sctrade/sell.py`, `render_sell.py`, the second
CargoDeck tool in `cargodeck.py` and `fetch.ask_prices`.

    python -B -m unittest discover -s tools -p "test_trade_sell.py"

No test opens a socket (the fetch tests reuse `test_trade_cd.Case`'s guards and its invented MCP server).
`trade_fixture/cd_mcp/prices_laranite.json` is an invented `get_commodity_prices` answer: real names of
places and a commodity, invented prices, demands, times and links. `expected/sell.json` and `sell.txt` are
the command's output on the fixture, byte for byte; to write them again after a deliberate change, run this
file with `--write` and read the diff.
"""
import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import trade  # noqa: E402
from sctrade import cargodeck, fetch, game, model, render_sell, sell  # noqa: E402
from sctrade.cache import parse_utc  # noqa: E402
from test_trade_cd import JSON, Case, envelope_bytes  # noqa: E402
from test_trade_fetch import NOW  # noqa: E402

FIXTURE = TOOLS / 'trade_fixture'
GAME = FIXTURE / 'game'
PRICES = FIXTURE / 'cd_mcp' / 'prices_laranite.json'
EXPECTED = FIXTURE / 'expected'
FIX_NOW = '2026-12-16T03:00:00Z'
import datetime as dt  # noqa: E402
TZ = dt.timezone(dt.timedelta(hours=-8))
PINNED = ['--hold', 'laranite=62', '--hold', 'gold=20', '--ship', 'ox', '--from', 'everus harbor',
          '--stations-only', '--cd-file', str(PRICES)]
PRICE_ARGS = {'commodity': 'Laranite (Raw)', 'auto_load_only': True, 'limit': 20}


def run(argv, offline=True, now=FIX_NOW, cache_dir=FIXTURE / 'cache'):
    out = io.StringIO()
    argv = ['sell', *argv, '--cache', str(cache_dir), '--game-dir', str(GAME), '--store', str(GAME / 'state.json'),
            '--now', now] + (['--offline'] if offline else [])
    code = trade.main(argv, tz=TZ, out=out)
    return code, out.getvalue()


def run_json(argv, **kw):
    code, text = run(argv + ['--json'], **kw)
    return code, json.loads(text)


def dataset():
    tables = game.load_paths(game.paths(str(GAME), str(GAME / 'state.json')))
    return model.load(FIXTURE / 'cache', parse_utc(FIX_NOW), 30, game=tables)


def inner():
    return json.loads(PRICES.read_text(encoding='utf-8'))


def answer(rows=None, state='file'):
    obj = inner()
    if rows is not None:
        obj['highestSellTerminals'] = rows
    return cargodeck.prices_result(state, parsed=cargodeck.parse_prices_inner(obj))


def built(ds, rows=None, holds=(('laraniteore', 62.0),), start='stanton/everusharbor', **opts):
    options = {'systems': [], 'auto_load': False, 'stations_only': False, 'illegal': False,
               'unconfirmed': False, 'top': 6, **opts}
    st = None if start is None else {'place': start, 'name': ds.places[start]['name'], 'how': '--from'}
    ship = ds.ship('ox')
    return sell.build(ds, list(holds), ship, st, options, {'laraniteore': answer(rows)})


class Pinned(unittest.TestCase):
    """Done-when 2: the fixture's `sell --json` and text, byte for byte."""

    def test_json(self):
        code, text = run(PINNED + ['--json'])
        self.assertEqual(code, 0)
        self.assertEqual(text, (EXPECTED / 'sell.json').read_text(encoding='utf-8'))

    def test_text(self):
        code, text = run(PINNED)
        self.assertEqual(code, 0)
        self.assertEqual(text, (EXPECTED / 'sell.txt').read_text(encoding='utf-8'))


class Usage(unittest.TestCase):
    """H-T1: each exit-2 case, one line of reason on stdout."""

    def bad(self, argv, words):
        code, text = run(argv)
        self.assertEqual(code, 2, text)
        self.assertIn(words, text)
        self.assertEqual(text.count('\n'), 1, text)

    def test_cases(self):
        f = ['--from', 'everus harbor', '--no-cd']
        self.bad(['--hold', 'laranite=0'] + f, 'above 0')
        self.bad(['--hold', 'laranite=100000.01'] + f, 'at most 100,000')
        self.bad(['--hold', 'laranite=1.234'] + f, 'at most two decimals')
        self.bad(['--hold', 'laranite=-3'] + f, 'at most two decimals')
        self.bad(['--hold', 'laranite=ten'] + f, 'at most two decimals')
        self.bad(['--hold', 'laranite'] + f, 'NAME=SCU')
        self.bad(['--hold', '=5'] + f, 'NAME=SCU')
        self.bad(['--hold', 'gold=1', '--hold', 'laranite=1', '--hold', 'medical=1', '--hold', 'stims=1'] + f,
                 'At most 3 --hold')
        self.bad(['--hold', 'gold=1', '--hold', 'Gold=2'] + f, 'given twice')
        self.bad(['--hold', 'nosuchgood=5'] + f, 'nosuchgood')
        self.bad(['--hold', 'gold=5', '--from', 'everus harbor', '--no-start', '--no-cd'], '--no-start cannot')
        self.bad(['--hold', 'gold=5', '--top', '0'] + f, '--top must be')
        self.bad(['--hold', 'gold=5', '--no-cd'], '--from PLACE, or --no-start')

    def test_good_amounts(self):
        for text, v in (('5', 5.0), ('62.5', 62.5), ('0.01', 0.01), ('100000', 100000.0), ('1,000', 1000.0)):
            self.assertEqual(sell.parse_hold(f'beryl={text}'), ('beryl', v))

    def test_three_holds(self):
        code, doc = run_json(['--hold', 'gold=20', '--hold', 'laranite=62', '--hold', 'medical supplies=10',
                              '--from', 'everus harbor', '--no-cd'])
        self.assertEqual(code, 0)
        self.assertEqual([h['commodity'] for h in doc['holds']], ['Gold', 'Laranite (Raw)', 'Medical Supplies'])
        self.assertEqual([h['scu'] for h in doc['holds']], [20.0, 62.0, 10.0])


class Requests(Case):
    """H-T2: both request bodies pinned; the 5-minute rule; nothing of the user in the request."""

    def ask(self, args=None, now=NOW, **kw):
        return fetch.ask_prices(self.dir, now, PRICE_ARGS if args is None else args, opener=self.mcp,
                                sleep=self.time.sleep, clock=self.time.clock, log=self.logged.append, **kw)

    def test_bodies_pinned(self):
        self.assertEqual(cargodeck.prices_body(PRICE_ARGS),
                         b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_commodity_prices",'
                         b'"arguments":{"commodity":"Laranite (Raw)","auto_load_only":true,"limit":20}}}')
        routes_args = {'ship': 'Golem OX', 'budget': 2000000, 'system': 'All', 'auto_load_only': True,
                       'stations_only': False, 'include_illegal': False, 'sort_by': 'profit_per_hour', 'limit': 20}
        self.assertEqual(cargodeck.request_body(routes_args),
                         b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"find_trade_routes",'
                         b'"arguments":{"ship":"Golem OX","budget":2000000,"system":"All","auto_load_only":true,'
                         b'"stations_only":false,"include_illegal":false,"sort_by":"profit_per_hour","limit":20}}}')
        self.assertEqual(cargodeck.TOOLS, ('find_trade_routes', 'get_commodity_prices'))

    def test_no_other_tool_or_argument(self):
        for tool in ('search', 'fetch', 'find_trade_routes '):
            with self.assertRaises(ValueError):
                cargodeck.body_for(PRICE_ARGS, tool)
        for extra in ({'scu': 62}, {'ship': 'Golem OX'}, {'system': 'All'}, {'budget': 1000}, {'price': 100}):
            with self.assertRaises(ValueError):
                cargodeck.prices_body({**PRICE_ARGS, **extra})
        for bad in ({**PRICE_ARGS, 'limit': 8}, {**PRICE_ARGS, 'auto_load_only': 1}, {**PRICE_ARGS, 'commodity': ''},
                    {**PRICE_ARGS, 'commodity': 'x' * 61}, {'commodity': 'Gold', 'limit': 20}):
            with self.assertRaises(ValueError):
                cargodeck.check_price_args(bad)
        self.assertEqual(cargodeck.price_args('Gold', False), {'commodity': 'Gold', 'auto_load_only': False, 'limit': 20})

    def test_is_request_body_both(self):
        self.assertTrue(cargodeck.is_request_body(cargodeck.prices_body(PRICE_ARGS)))
        body = json.loads(cargodeck.prices_body(PRICE_ARGS))
        body['params']['name'] = 'search'
        self.assertFalse(cargodeck.is_request_body(json.dumps(body, separators=(',', ':')).encode()))

    def test_one_post_then_cached_for_five_minutes(self):
        self.mcp.answers = [(200, dict(JSON), envelope_bytes(inner()))] * 3
        a = self.ask()
        self.assertEqual(a['state'], 'ok')
        self.assertEqual(len(self.mcp.calls), 1)
        call = self.mcp.calls[0]
        self.assertEqual(call['url'], 'https://sccargodeck.com/mcp')
        self.assertEqual(call['body']['params'], {'name': 'get_commodity_prices', 'arguments': PRICE_ARGS})
        self.assertEqual([r['station'] for r in a['rows']][:2], ['Lorville', 'Checkmate'])
        b = self.ask(now=NOW + dt.timedelta(minutes=4, seconds=50))
        self.assertEqual((b['state'], len(self.mcp.calls)), ('cached', 1))
        self.assertEqual(b['rows'], a['rows'])                       # read back through the same parse
        c = self.ask(now=NOW + dt.timedelta(minutes=5, seconds=10))
        self.assertEqual((c['state'], len(self.mcp.calls)), ('ok', 2))
        saved = json.loads((self.dir / fetch.CD_PRICES).read_text(encoding='utf-8'))
        self.assertEqual(len(saved['data']), 1)
        self.assertNotIn('stationUrl', json.dumps(saved))
        self.assertNotIn('location', json.dumps(saved['data'][0]['rows'][0]))

    def test_offline_sends_nothing(self):
        a = self.ask(offline=True)
        self.assertEqual((a['state'], a['reason'], len(self.mcp.calls)), ('skipped', 'offline, nothing cached', 0))
        self.mcp.answers = [(200, dict(JSON), envelope_bytes(inner()))]
        self.ask()
        b = self.ask(offline=True, now=NOW + dt.timedelta(hours=5))
        self.assertEqual((b['state'], len(self.mcp.calls)), ('cached', 1))

    def test_hostile_answers(self):
        long_station = copy.deepcopy(inner())
        long_station['highestSellTerminals'][0]['station'] = 'S' * 5000 + '\u202e\n'
        many = copy.deepcopy(inner())
        many['highestSellTerminals'] = many['highestSellTerminals'][:1] * 400
        nan = json.dumps(inner()).replace('3900', 'NaN', 1)
        big = copy.deepcopy(inner())
        big['highestSellTerminals'][1]['priceAuec'] = 10 ** 400
        cases = [((200, dict(JSON), b'not json at all'), 'failed', 'shape changed: [json]'),
                 ((200, dict(JSON), json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': {'content': [
                     {'type': 'text', 'text': nan}]}}).encode()), 'failed',
                  'shape changed: result.content[0].text'),
                 ((200, dict(JSON), envelope_bytes(big)), 'failed', 'shape changed: highestSellTerminals[1].priceAuec'),
                 ((200, dict(JSON), envelope_bytes({'nope': 1})), 'failed', 'shape changed: highestSellTerminals'),
                 ((200, dict(JSON), envelope_bytes({'error': 'boom'}, err=True)), 'failed', 'tool error: boom'),
                 ((503, {}, b''), 'failed', 'HTTP 503'),
                 ((403, {}, b''), 'failed', 'closed (R-P4)')]
        for i, (a, state, reason) in enumerate(cases):
            self.mcp.answers = [a, a]
            got = self.ask(now=NOW + dt.timedelta(hours=i))
            self.assertEqual((got['state'], got['reason']), (state, reason), i)
            self.assertFalse((self.dir / fetch.CD_PRICES).exists(), i)
        self.mcp.answers = [(200, dict(JSON), envelope_bytes(long_station))]
        got = self.ask(now=NOW + dt.timedelta(hours=20))
        self.assertEqual(got['rows'][0]['station'], 'S' * 60)
        self.mcp.answers = [(200, dict(JSON), envelope_bytes(many))]
        got = self.ask(args={**PRICE_ARGS, 'auto_load_only': False}, now=NOW + dt.timedelta(hours=21))
        self.assertEqual(len(got['rows']), 20)

    def test_a_bad_saved_entry_is_no_answer(self):
        self.mcp.answers = [(200, dict(JSON), envelope_bytes(inner()))] * 2
        self.ask()
        p = self.dir / fetch.CD_PRICES
        obj = json.loads(p.read_text(encoding='utf-8'))
        obj['data'][0]['rows'][0]['price'] = float('inf')
        p.write_text(json.dumps(obj), encoding='utf-8')
        got = self.ask(now=NOW + dt.timedelta(minutes=1))
        self.assertEqual(got['state'], 'ok')                         # asked again: the saved one failed its check
        self.assertIn('was not used', got['note'])
        self.assertIn(fetch.CD_PRICES, got['note'])


class Rows(unittest.TestCase):
    """H-T3 to H-T5, H-T8, P15 on the fixture and the invented answer."""

    @classmethod
    def setUpClass(cls):
        cls.ds = dataset()

    def hold(self, **kw):
        return built(self.ds, **kw)['holds'][0]

    def test_order_kept_with_a_differs_row_first(self):
        cd = self.hold()['cargodeck']
        self.assertEqual([r['rank'] for r in cd['rows']], [1, 2, 3, 4, 6])
        self.assertEqual([r['verdict'] for r in cd['rows']], ['differs', 'ok', 'ok', 'unconfirmed', 'unknown'])
        self.assertEqual(cd['rows'][0]['detail'], 'ours 3,700 SCTT 1h')

    def test_p15_a_cd_row_from_uex_is_no_second_origin(self):
        cd = self.hold()['cargodeck']
        checkmate = cd['rows'][1]
        self.assertEqual((checkmate['place'], checkmate['source'], checkmate['origins']), ('Checkmate', 'UEX', ['UEX']))
        self.assertIn('one source', checkmate['notes'])
        area18 = cd['rows'][2]
        self.assertEqual(area18['origins'], ['UEX', 'SCTT'])
        self.assertNotIn('one source', area18['notes'])
        self.assertEqual((cd['best_confirmed'], cd['best_single']), (3, 2))

    def test_best_none(self):
        rows = [r for r in inner()['highestSellTerminals'] if r['station'] != 'Area18']
        cd = self.hold(rows=rows)['cargodeck']
        self.assertEqual((cd['best_confirmed'], cd['best_single']), (None, 2))
        cd = self.hold(rows=rows[:1])['cargodeck']
        self.assertEqual((cd['best_confirmed'], cd['best_single']), (None, None))

    def test_origins_and_ages(self):
        cd = self.hold()['cargodeck']
        everus = cd['rows'][3]
        self.assertEqual(everus['origins'], ['SCTT', 'scan'])
        self.assertEqual(everus['age_h'], 1.0)          # the newest of the CD row (1 h) and the SCTT report
        scan_only = copy.deepcopy(inner()['highestSellTerminals'][0])
        scan_only['priceAuec'] = 5000                   # no report of ours within 10 %
        row = self.hold(rows=[scan_only])['cargodeck']['rows'][0]
        self.assertEqual((row['origins'], row['notes'][:2]), (['scan'], ['one source', 'one scan']))
        self.assertEqual(row['age_h'], 0.5)
        lorville = copy.deepcopy(inner()['highestSellTerminals'][0])
        lorville['source'] = 'UEX'                      # CargoDeck repeating UEX where ours has only SCTT's report
        row = self.hold(rows=[lorville])['cargodeck']['rows'][0]
        self.assertEqual(row['origins'], ['UEX', 'SCTT'])
        lorville['source'] = 'Player Scan'
        self.assertEqual(self.hold(rows=[lorville])['cargodeck']['rows'][0]['origins'], ['SCTT', 'scan'])

    def test_filters_and_counts(self):
        cd = self.hold()['cargodeck']
        self.assertEqual(cd['left_out'], {'outside_systems': 0, 'unknown_place': 1, 'illegal': 0,
                                          'unknown_legality': 0, 'manual_load': 0, 'not_station': 0})
        h = self.hold(stations_only=True)
        self.assertEqual((h['cargodeck']['left_out']['not_station'], h['cargodeck']['left_out']['unknown_place']),
                         (1, 1))
        self.assertNotIn('Gaslight', [r['place'] for r in h['cargodeck']['rows']])
        h = self.hold(auto_load=True)
        self.assertEqual(h['cargodeck']['left_out']['manual_load'], 3)   # Lorville, Area18 / TDD, Gaslight (no record)
        self.assertEqual(h['left_out']['manual_load'], 1)                    # ours: Area18 / TDD
        self.assertEqual([r['place'] for r in h['rows']], ['Checkmate'])
        h = self.hold(systems=['Pyro'])
        self.assertEqual(h['cargodeck']['left_out']['outside_systems'], 4)
        self.assertEqual([r['place'] for r in h['cargodeck']['rows']], ['Checkmate', 'Gaslight'])
        self.assertEqual(self.hold()['left_out']['unconfirmed'], 2)
        self.assertEqual(len(self.hold(unconfirmed=True)['rows']), 4)
        with mock.patch.dict(self.ds.commodities['laraniteore'], {'illegal': True}):
            h = self.hold()
            self.assertEqual((h['cargodeck']['left_out']['illegal'], h['cargodeck']['rows'], h['rows']), (5, [], []))
            self.assertEqual(h['left_out']['illegal'], 4)   # before the unconfirmed filter
            self.assertEqual(len(self.hold(illegal=True)['cargodeck']['rows']), 5)

    def test_takes_and_fetch(self):
        cd = self.hold()['cargodeck']
        unknown, above, below = cd['rows'][1], cd['rows'][2], cd['rows'][3]
        self.assertEqual((unknown['demand'], unknown['takes'], unknown['fetch']), (None, 62.0, 223200.0))
        self.assertEqual((above['demand'], above['takes'], above['fetch']), (500, 62.0, 198400.0))
        self.assertEqual((below['demand'], below['takes'], below['fetch']), (40, 40, 126000.0))
        self.assertIn('load > demand', below['notes'])

    def test_no_start_and_no_ship(self):
        h = self.hold(start=None)
        for r in h['cargodeck']['rows'] + h['rows']:
            self.assertEqual((r['minutes'], r['jumps']), (None, None))
        ds = self.ds
        res = sell.build(ds, [('laraniteore', 62.0)], None,
                         {'place': 'stanton/everusharbor', 'name': 'Everus Harbor', 'how': '--from'},
                         {'systems': [], 'top': 6}, {'laraniteore': answer()})
        rows = res['holds'][0]['cargodeck']['rows']
        self.assertEqual([r['minutes'] for r in rows], [None, None, None, 4.0, None])   # 0 flight + unloading
        self.assertEqual(rows[1]['jumps'], 1)
        self.assertIsNone(res['ship'])

    def test_own_rows_order(self):
        rows = self.hold(unconfirmed=True)['rows']
        prices = [r['price'] for r in rows]
        self.assertEqual(prices, sorted(prices, reverse=True))
        self.assertEqual(self.hold(top=1)['rows'][0]['place'], 'Checkmate')
        self.assertEqual(len(self.hold(top=1)['rows']), 1)
        cd = self.hold(top=2)['cargodeck']
        self.assertEqual(([r['rank'] for r in cd['rows']], cd['passed']), ([1, 2], 5))
        self.assertEqual(self.hold(top=1)['passed'], 2)


def stock_of(level, src, age_h):
    return {'level': level, 'name': {1: 'empty', 2: 'very low', 3: 'low', 4: 'medium', 5: 'high', 6: 'very high',
                                     7: 'full'}[level], 'src': src, 'age_h': age_h}


def without_stock(obj):
    if isinstance(obj, dict):
        return {k: without_stock(v) for k, v in obj.items() if k != 'stock'}
    if isinstance(obj, list):
        return [without_stock(x) for x in obj]
    return obj


class Stock(unittest.TestCase):
    """H-T9 and P18's first half (SW1b): a row's `stock` is the level of the newest report `origins` counted
    for it that states one, else null; it moves nothing else. The fixture's sell reports (invented): laranite at
    Area18 / TDD UEX 3,200 (2 h, low) and SCTT 3,150 (5 h, low); at Checkmate UEX 3,600 (3 h, very low); at
    Lorville SCTT 3,700 (1.5 h, low); at Everus Harbor SCTT 3,100 (1 h, full); gold at Area18 / TDD UEX 7,000
    (3 h, very low) and SCTT 8,200 (0.5 h, low: not within 10 %), at Everus Harbor UEX 6,500 (4 h, low)."""

    @classmethod
    def setUpClass(cls):
        cls.ds = dataset()

    def rep(self, commodity, terminal, src):
        found = [r for r in self.ds.reports if (r['commodity'], r['terminal'], r['src'], r['side']) ==
                 (commodity, terminal, src, 'sell')]
        self.assertEqual(len(found), 1, (commodity, terminal, src))
        return found[0]

    def patched(self, stack, commodity, terminal, src, **values):
        stack.enter_context(mock.patch.dict(self.rep(commodity, terminal, src), values))

    def added(self, stack, like, **values):
        """An invented report, a copy of `like` (commodity, terminal, src) with `values`, for one test."""
        new = dict(self.rep(*like), **values)
        stack.enter_context(mock.patch.object(self.ds, 'reports', self.ds.reports + [new]))

    def holds(self, holds=(('laraniteore', 62.0),), **opts):
        return built(self.ds, holds=holds, **opts)['holds']

    def cd_row(self, place):
        return next(r for r in self.holds()[0]['cargodeck']['rows'] if r['place'] == place)

    def own_row(self, place, commodity='laraniteore'):
        return next(r for r in self.holds(holds=((commodity, 20.0),), unconfirmed=True)[0]['rows']
                    if r['place'] == place)

    def test_a_the_newest_counted_reports_level(self):
        a18 = self.cd_row('Area18 / TDD')
        self.assertEqual((a18['origins'], a18['stock']), (['UEX', 'SCTT'], stock_of(3, 'UEX', 2.0)))
        self.assertEqual(self.cd_row('Checkmate')['stock'], stock_of(2, 'UEX', 3.0))
        self.assertEqual(self.cd_row('Everus Harbor')['stock'], stock_of(7, 'SCTT', 1.0))
        with contextlib.ExitStack() as s:              # SCTT's report made the newer one, at another level
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'SCTT', level=5, age_h=1.25)
            self.assertEqual(self.cd_row('Area18 / TDD')['stock'], stock_of(5, 'SCTT', 1.25))
        with contextlib.ExitStack() as s:              # a CargoDeck scan in the reader's own copy: origin `scan`
            self.added(s, ('laraniteore', 'stanton/area18/tdd', 'SCTT'), src='CD', price=3180.0, age_h=0.75, level=1)
            row = self.cd_row('Area18 / TDD')
            self.assertEqual((row['origins'], row['stock']), (['UEX', 'SCTT', 'scan'], stock_of(1, 'scan', 0.75)))
        with contextlib.ExitStack() as s:              # a tie in age: the origin order, UEX first
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'SCTT', level=5, age_h=2.0)
            self.assertEqual(self.cd_row('Area18 / TDD')['stock'], stock_of(3, 'UEX', 2.0))
        with contextlib.ExitStack() as s:              # the age rounded as the row's is (the own row: no CD age)
            self.patched(s, 'laraniteore', 'pyro/checkmate', 'UEX', age_h=3.14159)
            row = self.own_row('Checkmate')
            self.assertEqual((row['age_h'], row['stock']['age_h']), (3.14, 3.14))
            self.assertEqual(self.cd_row('Checkmate')['stock']['age_h'], 3.14)   # the CD row's own age is 3.0

    def test_b_a_newer_report_with_no_level_hides_no_older_one(self):
        lorville = self.cd_row('Lorville')             # CargoDeck's scan (30 min, no level) is the newer origin
        self.assertEqual((lorville['origins'], lorville['age_h'], lorville['stock']),
                         (['SCTT', 'scan'], 0.5, stock_of(3, 'SCTT', 1.5)))
        with contextlib.ExitStack() as s:
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'UEX', level=None)
            a18 = self.cd_row('Area18 / TDD')
            self.assertEqual((a18['age_h'], a18['stock']), (2.0, stock_of(3, 'SCTT', 5.0)))
        with contextlib.ExitStack() as s:
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'UEX', level=None)
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'SCTT', level=1)
            self.assertEqual(self.cd_row('Area18 / TDD')['stock'], stock_of(1, 'SCTT', 5.0))

    def test_c_a_level_only_at_another_price_or_terminal_is_not_used(self):
        gold = self.own_row('Area18 / TDD', 'gold')    # SCTT's 8,200 (0.5 h, low) is no origin of the 7,000 row
        self.assertEqual((gold['origins'], gold['stock']), (['UEX'], stock_of(2, 'UEX', 3.0)))
        with contextlib.ExitStack() as s:
            self.patched(s, 'gold', 'stanton/area18/tdd', 'UEX', level=None)
            self.assertIsNone(self.own_row('Area18 / TDD', 'gold')['stock'])
        with contextlib.ExitStack() as s:              # newer reports with a level: one 20 % off, one elsewhere
            self.added(s, ('laraniteore', 'pyro/checkmate', 'UEX'), src='SCTT', price=4320.0, age_h=0.2, level=1)
            self.added(s, ('laraniteore', 'stanton/lorville', 'SCTT'), price=3600.0, age_h=0.1, level=6)
            row = self.cd_row('Checkmate')
            self.assertEqual((row['origins'], row['stock']), (['UEX'], stock_of(2, 'UEX', 3.0)))
            self.patched(s, 'laraniteore', 'pyro/checkmate', 'UEX', level=None)
            self.assertIsNone(self.cd_row('Checkmate')['stock'])
            self.assertIsNone(self.own_row('Checkmate')['stock'])

    def test_d_no_report_with_a_level_is_null(self):
        scan_only = copy.deepcopy(inner()['highestSellTerminals'][0])
        scan_only['priceAuec'] = 5000                  # no report of ours within 10 %: CargoDeck's row alone
        row = built(self.ds, rows=[scan_only])['holds'][0]['cargodeck']['rows'][0]
        self.assertEqual((row['origins'], row['stock']), (['scan'], None))
        with contextlib.ExitStack() as s:
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'UEX', level=None)
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'SCTT', level=None)
            row = self.cd_row('Area18 / TDD')
            self.assertEqual((row['origins'], row['stock']), (['UEX', 'SCTT'], None))
            self.assertIn('stock', row)

    def test_e_the_same_for_an_own_row(self):
        self.assertEqual(self.own_row('Area18 / TDD')['stock'], stock_of(3, 'UEX', 2.0))
        self.assertEqual(self.own_row('Everus Harbor')['stock'], stock_of(7, 'SCTT', 1.0))
        with contextlib.ExitStack() as s:
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'UEX', level=None)
            self.assertEqual(self.own_row('Area18 / TDD')['stock'], stock_of(3, 'SCTT', 5.0))
            self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'SCTT', level=None)
            self.assertIsNone(self.own_row('Area18 / TDD')['stock'])
        with contextlib.ExitStack() as s:
            self.added(s, ('laraniteore', 'pyro/checkmate', 'UEX'), src='SCTT', price=2880.0, age_h=0.2, level=1)
            self.assertEqual(self.own_row('Checkmate')['stock'], stock_of(2, 'UEX', 3.0))

    def test_f_only_a_whole_number_1_to_7_is_a_level(self):
        for bad in (0, 8, -1, 2.0, 3.5, '2', True, None, [2]):
            with self.subTest(level=bad), contextlib.ExitStack() as s:
                self.assertFalse(sell.is_level(bad))
                self.patched(s, 'laraniteore', 'pyro/checkmate', 'UEX', level=bad)
                self.assertIsNone(self.cd_row('Checkmate')['stock'])
                self.assertIsNone(self.own_row('Checkmate')['stock'])
                self.patched(s, 'laraniteore', 'stanton/area18/tdd', 'UEX', level=bad)
                self.assertEqual(self.cd_row('Area18 / TDD')['stock'], stock_of(3, 'SCTT', 5.0))
        self.assertTrue(all(sell.is_level(v) for v in range(1, 8)))

    def test_every_row_has_it_after_origins(self):
        for h in self.holds(holds=(('laraniteore', 62.0), ('gold', 20.0)), unconfirmed=True):
            for r in h['cargodeck']['rows'] + h['rows']:
                keys = list(r)
                self.assertEqual(keys[keys.index('origins') + 1], 'stock')

    def test_p18_stock_moves_nothing_else(self):
        """The same answer, `stock` taken out, whatever the reports' levels: ranks, verdicts, notes, origins,
        ages, `best_*`, `passed`, `left_out` and the order of the rows."""
        holds = (('laraniteore', 62.0), ('gold', 20.0))
        sells = [r for r in self.ds.reports if r['side'] == 'sell' and r['commodity'] in ('laraniteore', 'gold')]
        for opts in ({}, {'unconfirmed': True}, {'stations_only': True}):
            base = without_stock(self.holds(holds=holds, **opts))
            for level in (None, 1, 4, 6, 7):
                with self.subTest(opts=opts, level=level), contextlib.ExitStack() as s:
                    for r in sells:
                        s.enter_context(mock.patch.dict(r, {'level': level}))
                    got = self.holds(holds=holds, **opts)
                    self.assertEqual(without_stock(got), base)
                    levels = {(r['stock'] or {}).get('level') for h in got for r in h['cargodeck']['rows'] + h['rows']}
                    self.assertIn(level, levels)            # Gaslight has no report of ours: null throughout
                    self.assertLessEqual(levels, {level, None})

    def test_the_check_column(self):
        row = {'verdict': 'ok', 'detail': None, 'origins': ['UEX', 'scan'], 'age_h': 11.2, 'notes': [],
               'stock': stock_of(1, 'scan', 12.4)}
        self.assertEqual(render_sell.check_text(row), 'ok, UEX + scan, 11h, empty 12h')
        row['stock'] = None
        self.assertEqual(render_sell.check_text(row), 'ok, UEX + scan, 11h')
        row.update(notes=['one source', 'load > demand'], origins=['UEX'], stock=stock_of(6, 'UEX', 0.5))
        self.assertEqual(render_sell.check_text(row), 'ok, UEX alone, 11h, very high 30m; load > demand')


class Wiring(unittest.TestCase):
    """H-T6: --no-cd, a failed CargoDeck (exit 4, the reader's rows still there), --ship optional."""

    def test_no_cd(self):
        code, doc = run_json(['--hold', 'laranite=62', '--from', 'everus harbor', '--no-cd'])
        self.assertEqual(code, 0)
        self.assertEqual(doc['holds'][0]['cargodeck']['state'], 'off')
        self.assertEqual(doc['holds'][0]['cargodeck']['rows'], [])
        self.assertEqual(len(doc['holds'][0]['rows']), 2)

    def test_failed_cargodeck(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'bad.json'
            bad.write_text('{"highestSellTerminals": 5, "commodity": "Gold"}', encoding='utf-8')
            code, text = run(['--hold', 'laranite=62', '--from', 'everus harbor', '--cd-file', str(bad)])
        self.assertEqual(code, 4)
        self.assertTrue(text.startswith('WARNING: CargoDeck did not answer for Laranite (Raw) '
                                        '(shape changed: highestSellTerminals)'), text)
        self.assertIn("The reader's own figures:\n#", text)
        fail = cargodeck.prices_result('failed', 'network', args=PRICE_ARGS)
        with mock.patch.object(fetch, 'ask_prices', return_value=fail) as asked:
            code, doc = run_json(['--hold', 'laranite=62', '--from', 'everus harbor'])
        self.assertEqual(code, 4)
        self.assertEqual(asked.call_args.args[2], {'commodity': 'Laranite (Raw)', 'auto_load_only': False, 'limit': 20})
        self.assertTrue(asked.call_args.kwargs['offline'])
        self.assertEqual(len(doc['holds'][0]['rows']), 2)
        self.assertTrue(doc['warnings'][0].startswith('WARNING: CargoDeck did not answer'))

    def test_offline_nothing_cached_is_no_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / 'cache'
            for f in (FIXTURE / 'cache').iterdir():
                (cache_dir / f.name).parent.mkdir(parents=True, exist_ok=True)
                (cache_dir / f.name).write_bytes(f.read_bytes())
            code, text = run(['--hold', 'laranite=62', '--from', 'everus harbor'], cache_dir=cache_dir)
        self.assertEqual(code, 0, text)
        self.assertIn('CargoDeck: not asked (offline, nothing cached).', text)


def write_expected():
    for name, extra in (('sell.json', ['--json']), ('sell.txt', [])):
        code, text = run(PINNED + extra)
        assert code == 0, text
        (EXPECTED / name).write_bytes(text.encode('utf-8'))
        print('wrote', name)


if __name__ == '__main__':
    if sys.argv[1:] == ['--write']:
        write_expected()
    else:
        unittest.main()
