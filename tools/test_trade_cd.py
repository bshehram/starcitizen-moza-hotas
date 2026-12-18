"""Tests of the reader's one POST, to SC CargoDeck's MCP route finder (plan T938 stage 2, R-K1 to R-K8):
`tools/sctrade/cargodeck.py` and `fetch.ask_cargodeck`.

    python -B -m unittest discover -s tools -p "test_trade_cd.py"

No test opens a socket: every call gets a fake opener that records each request (URL, headers, body,
keyword arguments, clock time) and answers from invented answers, with a fake sleep and clock;
`socket.socket`, `socket.create_connection` and the real opener fail the test if reached (the real
opener is called only where it must refuse before any socket). The answers in `trade_fixture/cd_mcp/`
are invented: real names of places, commodities and ships, invented prices, stocks, minutes, profits
and links (plan T938 R-P3).
"""
import datetime as dt
import inspect
import json
import shutil
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

from sctrade import cache, cargodeck, fetch  # noqa: E402
from test_trade_fetch import NOW, Clock, Server  # noqa: E402

REAL_OPENER = fetch.default_opener
CD = TOOLS / 'trade_fixture' / 'cd_mcp'
MCP = 'https://sccargodeck.com/mcp'
NINE = sorted(fetch.URLS.values())
SCHEMA_BUDGET_MAX = 500_000_000   # find_trade_routes' schema (plan T938, probe/02_tools_list.json)
JSON = {'content-type': 'application/json; charset=utf-8'}
PLAN_ARGS = {'ship': 'Golem OX', 'budget': 2000000, 'system': 'All', 'auto_load_only': True,
             'stations_only': False, 'include_illegal': False, 'sort_by': 'profit_per_hour', 'limit': 20}
PLAN_BODY = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
             'params': {'name': 'find_trade_routes', 'arguments': PLAN_ARGS}}   # PLAN R-K2, word for word
ROW_KEYS = {'commodity', 'illegal', 'from', 'to', 'scu', 'max_box', 'jump', 'distance_gm', 'minutes', 'fees',
            'fuel', 'net_profit', 'profit_per_hour'}
RESULT_KEYS = {'state', 'reason', 'asked_utc', 'age_min', 'patch', 'updated_utc', 'args', 'routes', 'note'}
OX = {'name': 'Drake Golem OX', 'cargo_scu': 64, 'cargo_how': 'game'}


def inner():
    return json.loads((CD / 'routes_inner.json').read_text(encoding='utf-8'))


def envelope_bytes(obj, err=False):
    r = {'content': [{'type': 'text', 'text': json.dumps(obj)}]}
    if err:
        r['isError'] = True
    return json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': r}).encode()


def ok(obj=None):
    return 200, dict(JSON), (CD / 'routes_ok.json').read_bytes() if obj is None else envelope_bytes(obj)


class Mcp:
    """An invented MCP server: records every call; answers from `answers` in turn, else the fixture's."""

    def __init__(self, clock, answers=()):
        self.clock, self.answers, self.calls = clock, list(answers), []

    def __call__(self, url, headers, **kw):
        self.calls.append({'url': url, 'headers': dict(headers), 'kw': kw, 't': self.clock.t,
                           'body': json.loads(kw['body'])})
        self.clock.t += 0.05
        a = self.answers.pop(0) if self.answers else ok()
        if isinstance(a, BaseException):
            raise a
        return a


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='trade_cd_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = self.tmp / 'cache'
        self.time = Clock()
        self.mcp = Mcp(self.time)
        self.logged = []

        def no_socket(*a, **k):
            raise AssertionError('a test opened a socket')

        def no_real_opener(*a, **k):
            raise AssertionError('a test reached the real opener')

        for target, name, value in ((socket, 'socket', no_socket), (socket, 'create_connection', no_socket),
                                    (fetch, 'default_opener', no_real_opener)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def ask(self, args=None, now=NOW, **kw):
        return fetch.ask_cargodeck(self.dir, now, PLAN_ARGS if args is None else args, opener=self.mcp,
                                   sleep=self.time.sleep, clock=self.time.clock, log=self.logged.append, **kw)

    def file_bytes(self):
        p = self.dir / fetch.CD_ROUTES
        return p.read_bytes() if p.exists() else None

    def entries(self):
        return json.loads(self.file_bytes())['data']


class Fence(Case):
    """R-K1: ten entries, each with its one method, refused before any socket."""

    def test_R_K1_check_url(self):
        self.assertEqual(fetch.check_url(MCP, 'POST'), MCP)
        bad = [(MCP, 'GET'), (MCP + '?x=1', 'POST'), (MCP + '?', 'POST'), ('http://sccargodeck.com/mcp', 'POST'),
               ('https://evil.example/mcp', 'POST'), ('https://sccargodeck.com/mcp/', 'POST'),
               ('https://sccargodeck.com/MCP', 'POST'), (MCP + '#x', 'POST'), (MCP, 'PUT'), (MCP, 'post')]
        bad += [(u, 'POST') for u in NINE]
        for url, method in bad:
            with self.subTest(url=url, method=method):
                with self.assertRaises(ValueError):
                    fetch.check_url(url, method)
        with self.assertRaises(ValueError):
            fetch.check_url(MCP)            # the default method is GET

    def test_R_K1_fetcher_refuses_before_the_opener(self):
        f = fetch.Fetcher(NOW, self.mcp, self.time.sleep, self.time.clock, self.logged.append)
        with self.assertRaises(ValueError):
            f.get(MCP)
        for url in NINE + ['https://evil.example/mcp']:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    f.post(url, PLAN_ARGS)
        self.assertEqual(self.mcp.calls, [])

    def test_R_K1_R_K2_real_opener_refuses_before_any_socket(self):
        good = cargodeck.request_body(PLAN_ARGS)
        other = json.loads(good)
        other['params']['name'] = 'search'
        cases = [(MCP, None, 'POST'), (MCP, good, 'GET'), (NINE[0], good, 'POST'), (NINE[0], good, 'GET'),
                 (MCP, json.dumps(other).encode(), 'POST'), (MCP, good + b' ', 'POST'),
                 (MCP, good.replace(b'"id":1', b'"id":2'), 'POST'), (MCP, good.decode(), 'POST')]
        for url, body, method in cases:
            with self.subTest(url=url, method=method, body=body if body is None else body[:40]):
                with self.assertRaises(ValueError):     # a socket would raise AssertionError instead
                    REAL_OPENER(url, dict(fetch.POST_HEADERS), body=body, method=method)

    def test_R_K1_one_place_builds_a_request(self):
        """P1: only fetch.py makes a request, only cargodeck.py writes the tool call, only fetch.py posts."""
        for p in sorted((TOOLS / 'sctrade').glob('*.py')) + [TOOLS / 'trade.py']:
            text = p.read_text(encoding='utf-8')
            with self.subTest(file=p.name):
                self.assertEqual('Request(' in text, p.name == 'fetch.py')
                self.assertEqual("'tools/call'" in text, p.name == 'cargodeck.py')
                if p.name != 'fetch.py':
                    self.assertNotIn("'POST'", text)
        self.assertEqual(sorted(fetch.ALLOW), sorted(fetch.METHOD))
        self.assertEqual(len(fetch.ALLOW), 10)
        self.assertEqual([k for k, m in fetch.METHOD.items() if m != 'GET'], [('sccargodeck.com', '/mcp')])


class Body(Case):
    """R-K2: the one body, its eight type-checked arguments."""

    def test_R_K2_the_exact_body(self):
        body = cargodeck.request_body(dict(PLAN_ARGS))
        self.assertEqual(json.loads(body), PLAN_BODY)
        self.assertEqual(list(json.loads(body)['params']['arguments']), list(PLAN_ARGS))
        self.assertTrue(cargodeck.is_request_body(body))
        self.assertEqual(list(inspect.signature(cargodeck.request_body).parameters), ['args'])
        self.assertEqual(cargodeck.TOOL, 'find_trade_routes')
        for word in (b'initialize', b'session', b'clientInfo', b'token', b'Authorization'):
            self.assertNotIn(word.lower(), body.lower())
        scu = {k: v for k, v in PLAN_ARGS.items() if k != 'ship'}
        scu['scu'] = 64
        self.assertEqual(list(json.loads(cargodeck.request_body(scu))['params']['arguments'])[0], 'scu')

    def test_R_K2_refused(self):
        def w(**change):
            a = dict(PLAN_ARGS)
            for k, v in change.items():
                if v is KeyError:
                    a.pop(k)
                else:
                    a[k] = v
            return a
        bad = {'a ninth key': w(name='search'), 'another tool key': w(tool='x'), 'both ship and scu': w(scu=64),
               'neither': w(ship=KeyError), 'a missing key': w(limit=KeyError),
               '61 characters': w(ship='G' * 61), 'empty ship': w(ship=''), 'non-ASCII': w(ship='Golem \u00d6X'),
               'a line break': w(ship='Golem\nOX'), 'ship not text': w(ship=5),
               'limit 19': w(limit=19), 'limit 20.0': w(limit=20.0), 'limit True': w(limit=True),
               'system all': w(system='all'), 'system Castra': w(system='Castra'),
               'budget 0': w(budget=0), 'budget -1': w(budget=-1), 'budget text': w(budget='2000000'),
               'budget True': w(budget=True), 'budget NaN': w(budget=float('nan')),
               'budget inf': w(budget=float('inf')), 'flag 1': w(auto_load_only=1),
               'flag text': w(stations_only='false'), 'sort roi': w(sort_by='roi'), 'not a dict': [PLAN_ARGS]}
        bad['scu 0'] = {**w(ship=KeyError), 'scu': 0}
        for why, args in bad.items():
            with self.subTest(why=why):
                with self.assertRaises(ValueError):
                    cargodeck.request_body(args)
                with self.assertRaises(ValueError):
                    self.ask(args)
        self.assertEqual(self.mcp.calls, [])

    def test_R_K3_no_budget_is_the_schema_maximum(self):
        """The lead's call (7:20 AM Dec 17) over PLAN R-K3's 1,000,000,000: the schema's own maximum."""
        self.assertEqual(cargodeck.NO_BUDGET, 500_000_000)
        self.assertLessEqual(cargodeck.NO_BUDGET, SCHEMA_BUDGET_MAX)


class Arguments(Case):
    """R-K3: the arguments from what `routes` knows, and the retry by cargo size."""

    def test_R_K3_args_for(self):
        a = cargodeck.args_for(OX, {'budget': 2000000, 'systems': ['Pyro', 'Stanton'], 'auto_load': True})
        self.assertEqual(a, PLAN_ARGS)
        b = cargodeck.args_for({**OX, 'cargo_how': '--scu', 'cargo_scu': 96},
                               {'systems': ['pyro'], 'sort': 'profit', 'illegal': True, 'stations_only': True})
        self.assertEqual(b, {'scu': 96, 'budget': cargodeck.NO_BUDGET, 'system': 'Pyro', 'auto_load_only': False,
                             'stations_only': True, 'include_illegal': True, 'sort_by': 'profit_per_trip',
                             'limit': 20})
        self.assertEqual(cargodeck.args_for(OX, {'systems': []})['system'], 'All')
        self.assertEqual(cargodeck.args_for(OX, {'systems': ['Nyx']})['system'], 'Nyx')
        self.assertEqual(cargodeck.args_for({'name': 'Hull'}, {})['ship'], 'Hull')
        self.assertNotIn('from', json.dumps(a))
        with self.assertRaises(ValueError):
            cargodeck.args_for(OX, {'systems': ['Castra']})

    def test_R_K3_unknown_ship_one_more_post_by_cargo_size(self):
        self.mcp.answers = [(200, dict(JSON), (CD / 'ship_not_found.json').read_bytes())]
        r = self.ask(scu=64)
        self.assertEqual(r['state'], 'ok')
        self.assertEqual(len(self.mcp.calls), 2)
        first, second = (c['body']['params']['arguments'] for c in self.mcp.calls)
        self.assertEqual(first, PLAN_ARGS)
        self.assertEqual(second, cargodeck.by_cargo(PLAN_ARGS, 64))
        self.assertNotIn('ship', second)
        self.assertIn('asked by cargo size, 64 SCU', r['note'])
        self.assertEqual(r['args'], second)
        self.assertEqual(self.entries()[0]['asked_as'], PLAN_ARGS)
        again = self.ask(scu=64, now=NOW + dt.timedelta(minutes=2))
        self.assertEqual((again['state'], len(self.mcp.calls)), ('cached', 2))
        self.assertIn('did not know the ship', again['note'])

    def test_R_K3_unknown_ship_without_a_cargo_size_fails(self):
        before = self.file_bytes()
        self.mcp.answers = [(200, dict(JSON), (CD / 'ship_not_found.json').read_bytes())]
        r = self.ask()
        self.assertEqual((r['state'], r['reason']), ('failed', "tool error: Ship 'Zeta Invented' not found."))
        self.assertEqual(len(self.mcp.calls), 1)
        self.assertEqual(self.file_bytes(), before)

    def test_R_K3_a_second_not_found_is_not_asked_a_third_time(self):
        nf = (200, dict(JSON), (CD / 'ship_not_found.json').read_bytes())
        self.mcp.answers = [nf, nf]
        r = self.ask(scu=64)
        self.assertEqual((r['state'], len(self.mcp.calls)), ('failed', 2))
        self.assertTrue(r['reason'].startswith('tool error:'))


class Politeness(Case):
    """R-K4: one POST a call, none again within 5 minutes, the retries, the timeout, the gap."""

    def test_R_K4_one_post_then_cached_for_five_minutes(self):
        self.assertEqual(self.ask()['state'], 'ok')
        self.assertEqual(len(self.mcp.calls), 1)
        self.assertNotIn('refresh', inspect.signature(fetch.ask_cargodeck).parameters)
        server = Server(self.time)          # a run of `--refresh` between: the price files fetched again
        fetch.ensure_fresh(self.dir, NOW, prices=True, opener=server, sleep=self.time.sleep,
                           clock=self.time.clock, log=self.logged.append)
        r = self.ask(now=NOW + dt.timedelta(minutes=4, seconds=59))
        self.assertEqual((r['state'], r['age_min'], len(self.mcp.calls)), ('cached', 4, 1))
        self.assertEqual(self.ask(now=NOW + dt.timedelta(minutes=5))['state'], 'ok')
        self.assertEqual(len(self.mcp.calls), 2)

    def test_R_K4_retries(self):
        cases = [([OSError('invented')], 'ok', 2, True), ([(503, {}, b'')], 'ok', 2, True),
                 ([(502, {}, b''), (503, {}, b'')], 'failed', 2, True),
                 ([OSError('a'), OSError('b')], 'failed', 2, True),
                 ([(429, {'retry-after': '1'}, b'')], 'failed', 1, False), ([(404, {}, b'')], 'failed', 1, False)]
        for answers, state, calls, slept in cases:
            with self.subTest(answers=answers):
                self.setUp()
                self.mcp.answers = list(answers)
                r = self.ask()
                self.assertEqual((r['state'], len(self.mcp.calls)), (state, calls))
                self.assertEqual(fetch.POST_RETRY_S in self.time.sleeps, slept)
                self.assertTrue(all(s <= fetch.GAP_S or s == 5 for s in self.time.sleeps))
                if state == 'failed':
                    self.assertIn(r['reason'], ('network', 'HTTP 502', 'HTTP 503', 'HTTP 429', 'HTTP 404'))
                    self.assertIsNone(self.file_bytes())

    def test_R_K4_timeout_method_and_cap_given_to_the_opener(self):
        self.ask()
        kw = self.mcp.calls[0]['kw']
        self.assertEqual((kw['timeout'], kw['method'], kw['max_bytes']), (20, 'POST', 1_000_000))
        self.assertEqual(kw['body'], cargodeck.request_body(PLAN_ARGS))
        self.assertEqual(self.logged[0]['method'], 'POST')
        self.assertEqual(self.logged[0]['url'], MCP)

    def test_R_K4_the_gap_after_ensure_fresh(self):
        server = Server(self.time)
        fetch.ensure_fresh(self.dir, NOW, full=True, opener=server, sleep=self.time.sleep, clock=self.time.clock,
                           log=self.logged.append)
        self.ask()
        self.assertGreaterEqual(self.mcp.calls[0]['t'] - server.requests[-1]['t'], fetch.GAP_S - 1e-9)

    def test_R_K4_log_line(self):
        rec = {'t_utc': '2026-12-16T03:00:00.000Z', 'method': 'POST', 'url': MCP, 'status': 200, 'bytes': 9}
        with mock.patch('sys.stderr') as err:
            fetch.default_log(rec)
        text = ''.join(c.args[0] for c in err.write.call_args_list)
        self.assertIn(f'POST {MCP} 200 9 bytes', text)


class Headers(Case):
    """R-K5: exactly three headers; 400, 401 and 403 close the source."""

    def test_R_K5_three_headers(self):
        self.ask()
        self.assertEqual(self.mcp.calls[0]['headers'], {
            'User-Agent': 'Mozilla/5.0 (compatible; sc-trade-reader/1.0)',
            'Accept': 'application/json, text/event-stream', 'Content-Type': 'application/json'})

    def test_R_K5_closed_without_retry(self):
        for status in (400, 401, 403):
            with self.subTest(status=status):
                self.setUp()
                self.mcp.answers = [(status, {}, b'{"error": "invented"}')]
                r = self.ask()
                self.assertEqual((r['state'], r['reason'], len(self.mcp.calls)), ('failed', 'closed (R-P4)', 1))
                self.assertIn('never be changed to send a key', r['note'])
                self.assertNotIn(fetch.POST_RETRY_S, self.time.sleeps)


class Answer(Case):
    """R-K6: the answer is checked before anything is used."""

    REQUIRED = ['routes[0].commodity', 'routes[0].from.station', 'routes[0].from.system', 'routes[0].to.station',
                'routes[0].to.system', 'routes[0].from.buyPriceAuec', 'routes[0].to.sellPriceAuec', 'routes[0].scu',
                'routes[0].netProfitAuec', 'routes[1].to.sellPriceAuec', 'routes', 'patch', 'updatedUtc',
                'routes[2].from']

    def test_R_K6_each_required_key(self):
        for key in self.REQUIRED:
            with self.subTest(key=key):
                obj = inner()
                *path, last = key.replace('[', '.').replace(']', '').split('.')
                o = obj
                for step in path:
                    o = o[int(step)] if step.isdigit() else o[step]
                del o[last]
                with self.assertRaises(cargodeck.Shape) as c:
                    cargodeck.parse_answer(envelope_bytes(obj), 'application/json')
                self.assertEqual(c.exception.key, key)
                self.setUp()
                self.mcp.answers = [ok(obj)]
                r = self.ask()
                self.assertEqual((r['state'], r['reason']), ('failed', f'shape changed: {key}'))
                self.assertIsNone(self.file_bytes())

    def test_R_K6_envelope_shapes(self):
        cases = {'result': b'{"jsonrpc":"2.0","id":1}', 'result.content': b'{"result":{"content":[]}}',
                 'result.content[0].type': b'{"result":{"content":[{"type":"image","text":"x"}]}}',
                 'result.content[0].text': b'{"result":{"content":[{"type":"text","text":"not json"}]}}',
                 '[json]': b'<html>invented</html>', '[utf-8]': b'\xff\xfe', '[inner]': envelope_bytes([1, 2])}
        cases['[json]'] = b'{"result": NaN}'
        for key, body in cases.items():
            with self.subTest(key=key):
                with self.assertRaises(cargodeck.Shape) as c:
                    cargodeck.parse_answer(body, 'application/json')
                self.assertEqual(c.exception.key, key)

    def test_R_K6_tool_errors(self):
        text = 'Ship\n"' + 'x' * 300 + '" not found.\x07'
        with self.assertRaises(cargodeck.ToolError) as c:
            cargodeck.parse_answer(envelope_bytes({'error': text, 'suggestions': []}, err=True), 'application/json')
        self.assertEqual(len(c.exception.text), 120)
        self.assertNotIn('\n', c.exception.text)
        self.mcp.answers = [(200, dict(JSON), (CD / 'rpc_error.json').read_bytes())]
        r = self.ask()
        self.assertEqual(r['reason'], 'tool error: -32602 Unknown tool: invented_tool')

    def test_R_K6_event_stream(self):
        env = json.loads((CD / 'routes_ok.json').read_bytes())
        other = dict(env, id=2)
        body = (f'event: message\r\ndata: {json.dumps(other)}\r\n\r\nevent: message\ndata: '
                f'{json.dumps(env)}\n\n').encode()
        self.mcp.answers = [(200, {'Content-Type': 'text/event-stream'}, body)]
        r = self.ask()
        self.assertEqual((r['state'], len(r['routes'])), ('ok', 3))
        with self.assertRaises(cargodeck.Shape) as c:
            cargodeck.parse_answer(f'data: {json.dumps(other)}\n\n'.encode(), 'text/event-stream')
        self.assertEqual(c.exception.key, '[event-stream]')

    def test_R_K6_hostile_answers(self):
        obj = inner()
        obj['routes'][0]['from']['station'] = 'S' * 5000
        obj['routes'][0]['commodity'] = 'Ti\nn\x1b[31m\u2028'
        obj['routes'][0]['from']['source'] = '\u202eUEX'
        obj['routes'] = (obj['routes'] * 14)[:40]
        p = cargodeck.parse_answer(envelope_bytes(obj), 'application/json')
        self.assertEqual(len(p['routes']), 20)
        row = p['routes'][0]
        self.assertEqual(row['from']['station'], 'S' * 60)
        self.assertEqual(row['commodity'], 'Tin[31m')
        self.assertEqual(row['from']['source'], 'UEX')
        self.assertEqual(set(row), ROW_KEYS)
        text = json.dumps(p)
        for word in ('url', 'planner', 'location', 'investment', 'roi', 'query', 'margin'):
            self.assertNotIn(word, text.lower())
        price = inner()
        price['routes'][0]['from']['buyPriceAuec'] = '1111'
        with self.assertRaises(cargodeck.Shape) as c:
            cargodeck.parse_answer(envelope_bytes(price), 'application/json')
        self.assertEqual(c.exception.key, 'routes[0].from.buyPriceAuec')
        opt = inner()
        opt['routes'][1]['feesAuec'] = 'many'
        with self.assertRaises(cargodeck.Shape) as c:
            cargodeck.parse_answer(envelope_bytes(opt), 'application/json')
        self.assertEqual(c.exception.key, 'routes[1].feesAuec')
        absent = inner()
        for k in ('maxBoxScu', 'estMinutes', 'illegal'):
            del absent['routes'][0][k]
        absent['routes'][0]['to']['demandScu'] = None
        row = cargodeck.parse_answer(envelope_bytes(absent), 'application/json')['routes'][0]
        self.assertEqual((row['max_box'], row['minutes'], row['illegal'], row['to']['demand']), (None,) * 4)
        big = (CD / 'routes_ok.json').read_bytes()
        big = big[:-2] + b' ' * (1_000_001 - len(big)) + big[-2:]
        self.mcp.answers = [(200, dict(JSON), big)]
        r = self.ask()
        self.assertEqual((r['state'], r['reason']), ('failed', 'shape changed: [size]'))
        self.mcp.answers = [(200, {**JSON, 'content-encoding': 'gzip'}, b'\x1f\x8b')]
        self.assertEqual(self.ask()['reason'], 'shape changed: [content-encoding gzip]')
        self.assertIsNone(self.file_bytes())


class CacheFile(Case):
    """R-K7: `cd_routes.json`, parsed rows only."""

    def test_R_K7_the_file(self):
        self.ask()
        obj = json.loads(self.file_bytes())
        self.assertEqual(obj['_meta'], {'endpoint': MCP, 'user_agent': fetch.USER_AGENT})
        e = obj['data'][0]
        self.assertEqual(set(e), {'args', 'asked_utc', 'patch', 'updated_utc', 'routes'})
        self.assertEqual((e['args'], e['asked_utc'], e['patch']), (PLAN_ARGS, '2026-12-16T03:00:00Z', '4.10.3'))
        self.assertEqual(set(e['routes'][0]), ROW_KEYS)
        self.assertEqual(set(e['routes'][0]['from']), {'station', 'system', 'price', 'stock', 'auto_load', 'source'})
        self.assertEqual(set(e['routes'][0]['to']), {'station', 'system', 'price', 'demand', 'auto_load', 'source'})
        text = self.file_bytes().decode('utf-8')
        self.assertNotIn('"url"', text)
        self.assertNotIn('planner', text)
        self.assertNotIn(fetch.CD_ROUTES, cache.FILES)

    def test_R_K7_twenty_entries_newest_first_and_replaced(self):
        for i in range(21):
            self.ask(dict(PLAN_ARGS, budget=1000 + i), now=NOW + dt.timedelta(minutes=i))
        data = self.entries()
        self.assertEqual(len(data), 20)
        self.assertEqual([e['args']['budget'] for e in data], [1020 - i for i in range(20)])
        self.ask(dict(PLAN_ARGS, budget=1010), now=NOW + dt.timedelta(minutes=40))
        data = self.entries()
        self.assertEqual((len(data), data[0]['args']['budget']), (20, 1010))
        self.assertEqual([e['args']['budget'] for e in data].count(1010), 1)

    def test_R_K7_a_day_old_entry_is_dropped_at_the_next_write(self):
        self.ask()
        self.ask(dict(PLAN_ARGS, budget=5000), now=NOW + dt.timedelta(hours=23))
        self.assertEqual(len(self.entries()), 2)
        self.ask(dict(PLAN_ARGS, budget=6000), now=NOW + dt.timedelta(hours=25))
        self.assertEqual([e['args']['budget'] for e in self.entries()], [6000, 5000])


class Seam(Case):
    """R-K8: the returned dict, offline, the file, and failures that never raise or touch the cache."""

    def test_R_K8_states(self):
        r = self.ask()
        self.assertEqual(set(r), RESULT_KEYS)
        self.assertEqual((r['state'], r['reason'], r['age_min'], r['patch'], r['updated_utc']),
                         ('ok', None, 0, '4.10.3', '2026-12-16T02:50:00.123Z'))
        self.assertEqual(len(r['routes']), 3)
        c = self.ask(now=NOW + dt.timedelta(minutes=3))
        self.assertEqual({k: c[k] for k in RESULT_KEYS - {'state', 'age_min'}},
                         {k: r[k] for k in RESULT_KEYS - {'state', 'age_min'}})
        self.assertEqual((c['state'], c['age_min']), ('cached', 3))
        old = self.ask(now=NOW + dt.timedelta(days=3), offline=True)
        self.assertEqual((old['state'], old['age_min']), ('cached', 3 * 24 * 60))
        self.assertEqual(len(self.mcp.calls), 1)

    def test_R_K8_offline_sends_nothing(self):
        r = self.ask(offline=True)
        self.assertEqual(set(r), RESULT_KEYS)
        self.assertEqual((r['state'], r['reason'], r['routes']), ('skipped', 'offline, nothing cached', []))
        self.assertEqual((self.mcp.calls, self.file_bytes()), ([], None))

    def test_R_K8_failures_never_raise_or_change_the_file(self):
        self.ask()
        before = self.file_bytes()
        later = NOW + dt.timedelta(minutes=6)
        for answers, reason in (([OSError('x')] * 2, 'network'), ([(500, {}, b'')] * 2, 'HTTP 500'),
                                ([(401, {}, b'')], 'closed (R-P4)'), ([(200, dict(JSON), b'[]')], 'shape changed: '),
                                ([(200, dict(JSON), (CD / 'rpc_error.json').read_bytes())], 'tool error: ')):
            with self.subTest(reason=reason):
                self.mcp.answers = list(answers)
                r = self.ask(now=later)
                self.assertEqual(set(r), RESULT_KEYS)
                self.assertEqual(r['state'], 'failed')
                self.assertTrue(r['reason'].startswith(reason), r['reason'])
                self.assertEqual(r['routes'], [])
                self.assertEqual(self.file_bytes(), before)

    def test_R_K8_load_file(self):
        env = cargodeck.load_file(CD / 'routes_ok.json')
        inn = cargodeck.load_file(CD / 'routes_inner.json')
        self.assertEqual(set(env), RESULT_KEYS)
        self.assertEqual((env['state'], inn['state']), ('file', 'file'))
        self.assertEqual(env['routes'], inn['routes'])
        self.assertEqual(len(env['routes']), 3)
        self.assertEqual(cargodeck.load_file(CD / 'ship_not_found.json')['reason'],
                         "tool error: Ship 'Zeta Invented' not found.")
        self.assertEqual(cargodeck.load_file(self.tmp / 'none.json')['reason'], 'file: FileNotFoundError')


# ---------------------------------------------------------------- stage 3: the checked table (R-V, R-H1)
# On the reader's invented fixture (`trade_fixture/cache`, its game folder and store, the clock FIX_NOW) and
# the invented answer `cd_mcp/routes_check.json` (written by the T941 notes' make_cd_fixture.py).

import io  # noqa: E402

import test_trade_core as core  # noqa: E402
import test_trade_fetch as tf  # noqa: E402
import trade  # noqa: E402
from sctrade import cdcheck, render_cd  # noqa: E402

FIXTURE = TOOLS / 'trade_fixture'
GAME = FIXTURE / 'game'
EXPECTED = FIXTURE / 'expected'
CHECK = CD / 'routes_check.json'
FIX_NOW = '2026-12-16T03:00:00Z'
TZ = dt.timezone(dt.timedelta(hours=-8))
LAST = '2026-12-16T02:50:00Z'
CD_PINNED = {   # R-V5, R-V6: name -> (routes arguments, the part compared)
    'routes_cd_file.txt': (['--cd-file', str(CHECK), '--systems', 'all'], 'text'),
    'routes_cd_file.cargodeck.json': (['--cd-file', str(CHECK), '--systems', 'all', '--json'], 'cargodeck'),
}


def fix_run(argv, cache_dir=FIXTURE / 'cache', offline=True, now=FIX_NOW):
    """`trade.py routes --ship ox` in process on the fixture: (exit code, stdout)."""
    buf = io.StringIO()
    code = trade.main(['routes', '--ship', 'ox'] + list(argv) + (['--offline'] if offline else []) +
                      ['--cache', str(cache_dir), '--now', now, '--game-dir', str(GAME),
                       '--store', str(GAME / 'state.json')], tz=TZ, out=buf)
    return code, buf.getvalue()


def pinned_output(argv, part):
    code, out = fix_run(argv)
    if part == 'cargodeck':
        out = json.dumps(json.loads(out)['cargodeck'], ensure_ascii=False, indent=1) + '\n'
    return code, out


def end(station, price, side, system='Stanton', source='UEX', auto_load=None):
    return {'station': station, 'system': system, 'price': price, 'stock' if side == 'buy' else 'demand': None,
            'auto_load': auto_load, 'source': source}


def cd_row(commodity='Laranite (Ore)', a='Port Tressler', b='Area18', buy=2400, sell=3200, scu=64, **kw):
    """One parsed CargoDeck row (R-K7's shape); the default is one the fixture confirms (`ok`)."""
    return {'commodity': commodity, 'illegal': False,
            'from': end(a, buy, 'buy', kw.get('a_sys', 'Stanton'), kw.get('a_src', 'UEX'), kw.get('a_al')),
            'to': end(b, sell, 'sell', kw.get('b_sys', 'Stanton'), kw.get('b_src', 'UEX'), kw.get('b_al')),
            'scu': scu, 'max_box': None, 'jump': None, 'distance_gm': None, 'minutes': 5.0, 'fees': None,
            'fuel': None, 'net_profit': 1000, 'profit_per_hour': 2000}


def answer(*rows, state='file', **kw):
    return cargodeck.result(state, parsed={'patch': '4.10.3', 'updated_utc': LAST, 'routes': list(rows)}, **kw)


def checked(rows, ds=None, **opts):
    ds = ds or core.dataset()
    options = {'systems': ['Pyro', 'Stanton'], 'top': 10, 'illegal': False, **opts}
    start = {'place': 'stanton/area18', 'name': 'Area18', 'how': 'store'}
    return cdcheck.check(ds, rows if isinstance(rows, dict) else answer(*rows), ds.ship('ox'), start, options)


def refig(ds, key, **change):
    ds.figures[key] = dict(ds.figures[key], **change)


LAR_BUY, LAR_SELL = ('stanton/porttressler', 'laraniteore', 'buy'), ('stanton/area18/tdd', 'laraniteore', 'sell')


class Matching(unittest.TestCase):
    """R-V1."""

    def test_R_V1_a_city_with_two_shops_lands_at_the_shop_with_the_commodity(self):
        r = checked([cd_row()])['rows'][0]
        self.assertEqual((r['buy']['terminal'], r['sell']['terminal']), ('stanton/porttressler', 'stanton/area18/tdd'))
        self.assertEqual(r['sell']['_name'], 'Area18 / TDD')
        r = checked([cd_row('Medical Supplies', 'Seraphim Station', 'Area18', 1550, 2200)])['rows'][0]
        self.assertEqual(r['sell']['terminal'], 'stanton/area18/iotower')

    def test_R_V1_an_alias_matches(self):
        r = checked([cd_row(b='Checkmate Station', b_sys='Pyro', sell=3600)])['rows'][0]
        self.assertEqual(r['sell']['terminal'], 'pyro/checkmate')
        self.assertEqual(r['check']['verdict'], 'ok')

    def test_R_V1_never_a_prefix_or_the_nearest_name(self):
        for station in ('Ar', 'Port', 'Port Tressle', 'Port Tressler Station Two'):
            r = checked([cd_row(a=station)])['rows'][0]
            self.assertIsNone(r['buy']['terminal'], station)
            self.assertEqual(r['buy']['_name'], f'{station} (CD)')
            self.assertEqual((r['check']['verdict'], r['check']['detail']), ('unknown', 'buy end not in our data'))
        r = checked([cd_row(a_sys='Pyro')])['rows'][0]        # the right name in another system
        self.assertEqual(r['check']['detail'], 'buy end not in our data')
        r = checked([cd_row('Laranite')])['rows'][0]          # not the ore: no such commodity in our data
        self.assertEqual(r['check']['detail'], 'commodity not in our data')


class Verdicts(unittest.TestCase):
    """R-V2, R-V3: one row per verdict, first that applies; each note alone, then all in order."""

    def verdict(self, row=None, ds=None, **opts):
        c = checked([row or cd_row()], ds, **opts)['rows'][0]['check']
        return c['verdict'], c['detail'], c['notes']

    def test_R_V3_each_verdict(self):
        self.assertEqual(self.verdict(), ('ok', None, []))
        self.assertEqual(self.verdict(cd_row(buy=2448))[0], 'ok')                       # within 2 %
        self.assertEqual(self.verdict(cd_row(buy=2449))[0], 'differs')                  # 2.0004 %
        self.assertEqual(self.verdict(cd_row(buy=2500)), ('differs', 'buy ours 2,400 UEX 2h', []))
        self.assertEqual(self.verdict(cd_row(buy=2500, sell=3000))[1], 'buy ours 2,400 UEX 2h, sell ours 3,200 UEX 2h')
        self.assertEqual(self.verdict(cd_row('Stims')), ('unknown', 'no figure of ours at the buy end', []))
        self.assertEqual(self.verdict(cd_row('Tin'))[:2], ('unknown', 'commodity not in our data'))
        ds = core.dataset()
        refig(ds, LAR_SELL, flags=['unconfirmed'])
        self.assertEqual(self.verdict(ds=ds)[0], 'unconfirmed')
        for key, change in ((LAR_BUY, {'qty': 0}), (LAR_BUY, {'level': 1}), (LAR_SELL, {'level': 7})):
            ds = core.dataset()
            refig(ds, key, **change)
            self.assertEqual(self.verdict(ds=ds)[0], 'no stock', change)

    def test_R_V3_differs_before_unconfirmed_and_no_stock(self):
        ds = core.dataset()
        refig(ds, LAR_BUY, qty=0, flags=['unconfirmed'])
        self.assertEqual(self.verdict(cd_row(buy=2500), ds)[0], 'differs')
        self.assertEqual(self.verdict(cd_row(buy=2400), ds)[0], 'unconfirmed')
        self.assertEqual(self.verdict(cd_row('Stims'), ds)[0], 'unknown')

    def test_R_V3_each_note_alone_and_their_order(self):
        for flag in ('one scan', 'stale', 'sources differ'):
            ds = core.dataset()
            refig(ds, LAR_BUY, flags=[flag])
            self.assertEqual(self.verdict(ds=ds), ('ok', None, [flag]))
        self.assertEqual(self.verdict(cd_row(b_al=True))[2], ['auto-load ? (UEX: no)'])     # TDD: UEX says no
        self.assertEqual(self.verdict(cd_row(a_al=True, b_al=False))[2], [])
        ds = core.dataset()
        ds.commodities['laraniteore']['illegal'] = None
        self.assertEqual(self.verdict(ds=ds)[2], ['legality ?'])
        self.assertEqual(self.verdict(ds=ds, illegal=True)[2], [])
        self.assertEqual(self.verdict(cd_row('Widow', sell=6000, buy=2800))[2], ['legality ?'])
        self.assertEqual(self.verdict(cd_row(scu=401))[2], ['load > demand'])                # demand 400
        self.assertEqual(self.verdict(cd_row(scu=400))[2], [])
        ds = core.dataset()
        refig(ds, LAR_BUY, flags=['stale', 'one scan'])
        refig(ds, LAR_SELL, flags=['sources differ'])
        ds.commodities['laraniteore']['illegal'] = True
        self.assertEqual(self.verdict(cd_row(scu=500, b_al=True), ds)[2], list(cdcheck.NOTES))

    def test_R_V2_the_age_comes_from_the_matching_report_stated_source_first(self):
        ds = core.dataset()
        key = ('stanton/everusharbor', 'gold', 'sell')
        uex = next(r for r in ds.reports if (r['terminal'], r['commodity'], r['side'], r['src']) == key + ('UEX',))
        newer = dict(uex, src='SCTT', price=6550.0, ts='2026-12-16T02:59:00Z', age_h=1 / 60)
        ds.reports.append(newer)
        row = cd_row('Gold', 'Lorville', 'Everus Harbor', 4800, 6500, b_src='UEX')
        self.assertEqual(checked([row], ds)['rows'][0]['sell']['match'], {'src': 'UEX', 'age_h': round(uex['age_h'], 2)})
        row = cd_row('Gold', 'Lorville', 'Everus Harbor', 4800, 6500, b_src='Player Scan')    # no CD report: any
        self.assertEqual(checked([row], ds)['rows'][0]['sell']['match'], {'src': 'SCTT', 'age_h': 0.02})
        row = cd_row('Gold', 'Lorville', 'Everus Harbor', 4800, 9000)
        r = checked([row], ds)['rows'][0]
        self.assertIsNone(r['sell']['match'])
        self.assertEqual(render_cd._age(r['sell']), '?')


class Rows(unittest.TestCase):
    """R-V4."""

    def test_R_V4_order_kept_and_nothing_hidden_for_its_verdict(self):
        rows = [cd_row('Tin'), cd_row(buy=2500), cd_row(), cd_row('Stims')]
        res = checked(rows)
        self.assertEqual([(r['rank'], r['check']['verdict']) for r in res['rows']],
                         [(1, 'unknown'), (2, 'differs'), (3, 'ok'), (4, 'unknown')])
        self.assertEqual(res['best_confirmed'], 3)

    def test_R_V4_outside_the_systems_counted_not_shown(self):
        rows = [cd_row(b='Checkmate', b_sys='Pyro', sell=3600), cd_row(), cd_row(buy=2500)]
        res = checked(rows, systems=['Stanton'])
        self.assertEqual(([r['rank'] for r in res['rows']], res['outside_systems']), ([2, 3], 1))
        self.assertIn("1 of CargoDeck's rows is outside the chosen systems.", render_cd.text(res, TZ))
        self.assertEqual(checked(rows, systems=['Pyro', 'Stanton'])['outside_systems'], 0)

    def test_R_V4_top_and_best_confirmed(self):
        res = checked([cd_row(buy=2500)] + [cd_row()] * 5, top=3)
        self.assertEqual([r['rank'] for r in res['rows']], [1, 2, 3])
        self.assertEqual(res['best_confirmed'], 2)
        # Review T942: the line gives the row's two ages, in the words of its `age b/s` cell, and --json too.
        self.assertIn('Best confirmed: #2 (buy 2h, sell 2h).', render_cd.text(res, TZ))
        self.assertEqual(res['best_confirmed_age_h'], {'buy': 2.0, 'sell': 2.0})
        self.assertEqual(cdcheck.public(res)['best_confirmed_age_h'], {'buy': 2.0, 'sell': 2.0})
        cell = render_cd.text(res, TZ).splitlines()[3].split()
        self.assertIn('2h/2h', cell)
        res = checked([cd_row(buy=2500), cd_row('Tin')])
        self.assertIsNone(res['best_confirmed'])
        self.assertIn('Best confirmed: none of these rows passes the check.', render_cd.text(res, TZ))
        self.assertIsNone(checked([cd_row(buy=2500), cd_row()], top=1)['best_confirmed'])


class Pinned(unittest.TestCase):
    """R-V5, R-V6, R-V9: the fixture answer's text and `cargodeck` object, byte for byte, twice."""

    def test_R_V5_R_V6_pinned_byte_for_byte(self):
        for name, (argv, part) in CD_PINNED.items():
            want = (EXPECTED / name).read_bytes().decode('utf-8')
            for _ in range(2):
                code, out = pinned_output(argv, part)
                self.assertEqual((code, out), (0, want), name)

    def test_R_V5_the_brackets(self):
        a = answer(cd_row(), state='cached', asked_utc='2026-12-16T02:57:00Z', age_min=3,
                   args=cargodeck.args_for({'name': 'Drake Golem OX', 'cargo_how': 'game'},
                                           {'budget': 2000000, 'auto_load': True, 'systems': ['Stanton', 'Pyro']}))
        first = render_cd.text(checked(a), TZ).splitlines()[0]
        self.assertEqual(first, "CargoDeck's ranking [ref CD: patch 4.10.3, its data of 6:50 PM, asked 6:57 PM, "
                                "3 min ago] - Golem OX, budget 2,000,000, auto-load at both ends, all systems")
        a['updated_utc'] = '2026-12-16T02:26:00Z'                 # 31 minutes before it was asked
        self.assertTrue(render_cd.text(checked(a), TZ).splitlines()[0].endswith(
            '3 min ago, its data is 31 min old] - Golem OX, budget 2,000,000, auto-load at both ends, all systems'))
        a['updated_utc'] = '2026-12-16T02:27:00Z'                 # 30 minutes: not said
        self.assertNotIn('its data is', render_cd.text(checked(a), TZ))
        a.update(state='ok', age_min=0)
        self.assertIn('asked 6:57 PM] -', render_cd.text(checked(a), TZ))


class Wiring(Case):
    """R-V7, R-V8, R-V9 through `trade.main`, with the fake opener of stage 2 (no socket)."""

    def setUp(self):
        super().setUp()
        shutil.copytree(FIXTURE / 'cache', self.dir)
        self.mcp.answers = [(200, dict(JSON), CHECK.read_bytes())] * 3
        for name, value in (('default_opener', self.mcp), ('default_sleep', self.time.sleep),
                            ('default_clock', self.time.clock), ('default_log', self.logged.append)):
            p = mock.patch.object(fetch, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.own = fix_run(['--no-cd'])[1]

    def run_cd(self, argv=(), offline=False, now=FIX_NOW):
        return fix_run(['--auto-load', '--budget', '2000000'] + list(argv), self.dir, offline, now)

    def posts(self):
        self.assertTrue(all(c['url'] == MCP for c in self.mcp.calls))
        return len(self.mcp.calls)

    def test_R_V7_no_cd_is_the_reader_as_before(self):
        self.assertEqual(self.own, (EXPECTED / 'routes_default.txt').read_bytes().decode('utf-8'))
        code, out = fix_run([])                                   # --offline, nothing cached
        self.assertEqual((code, out), (0, render_cd.not_asked() + '\n' + self.own))
        self.assertEqual(json.loads(fix_run(['--no-cd', '--json'])[1]).get('cargodeck', 'none'), 'none')

    def test_R_V7_one_post_then_the_cache_and_none_with_cd_file_or_offline(self):
        code, out = self.run_cd()
        self.assertEqual((code, self.posts()), (0, 1))
        self.assertTrue(out.startswith("CargoDeck's ranking [ref CD: patch 4.10.3, its data of 6:50 PM, asked 7:00 PM] - "
                                       'Golem OX, budget 2,000,000, auto-load at both ends, Stanton\n'), out[:200])
        code, out = self.run_cd(now='2026-12-16T03:01:00Z')
        self.assertEqual((code, self.posts()), (0, 1))
        self.assertIn('asked 7:00 PM, 1 min ago]', out.splitlines()[0])
        code, out = self.run_cd(offline=True, now='2026-12-16T09:00:00Z')    # any age with --offline
        self.assertEqual(self.posts(), 1)
        self.assertEqual((code, out.splitlines()[0][:12]), (4, 'WARNING: SCT'))      # the expired sources first
        self.assertIn('asked Dec 15 7:00 PM, 6h ago]', next(x for x in out.splitlines() if x.startswith('CargoDeck')))
        self.run_cd(['--cd-file', str(CHECK)], offline=True, now='2026-12-16T03:30:00Z')
        self.assertEqual(self.posts(), 1)
        self.assertEqual([c['body']['params']['arguments']['system'] for c in self.mcp.calls], ['Stanton'])

    def test_R_V8_each_failure_first_line_tables_exit_4(self):
        own = fix_run(['--auto-load', '--budget', '2000000', '--no-cd'])[1]
        fails = {'network': OSError('invented'), 'HTTP 503': (503, {}, b''), 'closed (R-P4)': (401, {}, b''),
                 'shape changed: routes': (200, dict(JSON), envelope_bytes({'patch': 'x', 'updatedUtc': 'y'})),
                 'tool error: invented trouble': (200, dict(JSON), envelope_bytes({'error': 'invented trouble'}, err=True))}
        for reason, a in fails.items():
            shutil.rmtree(self.dir)
            shutil.copytree(FIXTURE / 'cache', self.dir)
            self.mcp.answers = [a] * 4
            code, out = self.run_cd()
            self.assertEqual((code, out), (4, render_cd.warning(reason) + '\n' + own), reason)
            self.assertFalse((self.dir / fetch.CD_ROUTES).exists())
            doc = json.loads(self.run_cd(['--json'])[1])
            self.assertEqual((doc['warnings'][0], doc['cargodeck']['rows']), (render_cd.warning(reason), []))

    def test_R_V8_offline_with_nothing_cached(self):
        code, out = self.run_cd(offline=True)
        self.assertEqual((code, self.posts()), (0, 0))
        self.assertEqual(out.splitlines()[0], "CargoDeck's ranking: not asked (--offline, nothing cached for these options)")
        doc = json.loads(self.run_cd(['--json'], offline=True)[1])
        self.assertEqual((doc['cargodeck']['state'], doc['cargodeck']['best_confirmed']), ('skipped', None))

    def test_R_V9_same_bytes_and_the_status_line(self):
        def status():
            buf = io.StringIO()
            code = trade.main(['status', '--offline', '--cache', str(self.dir), '--now', '2026-12-16T03:02:00Z',
                               '--game-dir', str(GAME), '--store', str(GAME / 'state.json')], tz=TZ, out=buf)
            return code, buf.getvalue()
        self.assertIn("CargoDeck's route finder: never asked\n", status()[1])
        self.assertEqual(self.run_cd()[0], 0)                     # asked: `ok`; the next two read the cache
        second = self.run_cd(now='2026-12-16T03:02:00Z')
        self.assertEqual(self.run_cd(now='2026-12-16T03:02:00Z'), second)
        self.assertEqual(self.run_cd(offline=True, now='2026-12-16T03:02:00Z'), second)
        self.assertEqual(self.posts(), 1)
        self.assertIn("CargoDeck's route finder: last asked Dec 15 7:00 PM, fresh, patch 4.10.3, 1 answer cached\n",
                      status()[1])
        buf = io.StringIO()
        trade.main(['status', '--json', '--offline', '--cache', str(self.dir), '--now', '2026-12-16T03:06:00Z',
                    '--game-dir', str(GAME), '--store', str(GAME / 'state.json')], tz=TZ, out=buf)
        doc = json.loads(buf.getvalue())
        self.assertEqual(doc['cd_route_finder'], {'last_asked_utc': '2026-12-16T03:00:00Z', 'state': 'expired',
                                                  'patch': '4.10.3', 'answers': 1})
        self.assertEqual(doc['figures_one_scan'], 1)


class Freshness(tf.Case):
    """R-H1: CargoDeck's reports expire after 5 minutes and are not fetched again within 5; UEX's prices
    after 15; sc-trade.tools' listings still after 60."""

    def test_R_H1_expiry(self):
        now = cache.parse_utc(FIX_NOW)
        for name, ttl in (('cd_reports.json', 5), ('uex_prices.json', 15), ('sctt_listings.json', 60)):
            for age_s, expired in ((ttl * 60 - 60, False), (ttl * 60, False), (ttl * 60 + 1, True)):
                with tempfile.TemporaryDirectory() as d:
                    t = cache.utc_iso(now - dt.timedelta(seconds=age_s))
                    cache.write_atomic(Path(d) / name, {'_meta': {'fetched_utc': t}, 'data': []})
                    self.assertEqual(cache.file_states(d, now)[name]['expired'], expired, (name, age_s))

    def test_R_H1_cd_reports_quiet_for_five_minutes(self):
        self.run_fetch(full=True)
        n = len(self.server.requests)
        self.run_fetch(now=tf.NOW + dt.timedelta(minutes=4), prices=True)
        self.assertEqual(self.server.urls()[n:], [])
        self.run_fetch(now=tf.NOW + dt.timedelta(minutes=5, seconds=10))   # the full fetch ended at 0:09
        self.assertEqual({u.split('?')[0] for u in self.server.urls()[n:]}, {'https://sccargodeck.com/api/reports'})


# Review T942's fix round (T944): F1 one clock, F2 and F3 the numbers, F4 two POSTs a command, F5 the
# saved answers. Each test fails on the build of facf269.

def _place(obj, key, value, row=0):
    """`obj`'s row `row` with the answer's number `key` set to `value`, at its own end or on the row."""
    r = obj['routes'][row]
    where = r['from'] if key in ('buyPriceAuec', 'stockScu') else r['to'] if key in ('sellPriceAuec', 'demandScu') else r
    where[key] = value
    return 'routes[%d].%s%s' % (row, '' if where is r else ('from.' if where is r['from'] else 'to.'), key)


class FixRoundT942(Case):

    def test_F2_an_int_of_any_size_is_a_shape_fault_never_an_exception(self):
        for key in ('buyPriceAuec', 'netProfitAuec', 'scu', 'maxBoxScu', 'demandScu', 'profitPerHourAuec'):
            for value in (10 ** 400, -10 ** 400, 10 ** 16):
                with self.subTest(key=key, digits=len(str(value))):
                    obj = inner()
                    where = _place(obj, key, value)
                    with self.assertRaises(cargodeck.Shape) as c:
                        cargodeck.parse_answer(envelope_bytes(obj), 'application/json')
                    self.assertEqual(c.exception.key, where)
        obj = inner()
        _place(obj, 'buyPriceAuec', 10 ** 400)
        self.mcp.answers = [(200, dict(JSON), envelope_bytes(obj))]
        r = self.ask()                                       # a fresh answer
        self.assertEqual((r['state'], r['reason']), ('failed', 'shape changed: routes[0].from.buyPriceAuec'))
        self.assertIsNone(self.file_bytes())
        saved = self.tmp / 'saved.json'
        saved.write_bytes(envelope_bytes(obj))
        self.assertEqual(cargodeck.load_file(saved)['reason'], 'shape changed: routes[0].from.buyPriceAuec')  # --cd-file
        huge_code = json.dumps({'jsonrpc': '2.0', 'id': 1, 'error': {'code': 10 ** 400, 'message': 'x'}}).encode()
        with self.assertRaises(cargodeck.ToolError):
            cargodeck.parse_answer(huge_code, 'application/json')

    def test_F3_each_number_inside_its_range(self):
        self.assertEqual(set(cargodeck.RANGES), {'buyPriceAuec', 'sellPriceAuec', 'scu', 'stockScu', 'demandScu',
                                                 'maxBoxScu', 'distanceGm', 'estMinutes', 'feesAuec', 'fuelAuec',
                                                 'netProfitAuec', 'profitPerHourAuec'})
        for key, (lo, hi) in cargodeck.RANGES.items():
            for value, fine in ((hi, True), (hi + 1, False), (1e308, False), (lo - 1, False)):
                with self.subTest(key=key, value=value):
                    obj = inner()
                    where = _place(obj, key, value)
                    if fine:
                        cargodeck.parse_answer(envelope_bytes(obj), 'application/json')
                        continue
                    with self.assertRaises(cargodeck.Shape) as c:
                        cargodeck.parse_answer(envelope_bytes(obj), 'application/json')
                    self.assertEqual(c.exception.key, where)

    def test_F1_the_post_is_stamped_when_it_was_sent(self):
        t0 = self.time.t
        server = Server(self.time)
        fetch.ensure_fresh(self.dir, NOW, full=True, opener=server, sleep=self.time.sleep, clock=self.time.clock,
                           log=self.logged.append)
        gets = len(self.logged)
        self.assertGreater(self.time.t - t0, 10)            # ensure_fresh took some seconds on the clock
        r = self.ask()
        sent = NOW + dt.timedelta(seconds=self.mcp.calls[0]['t'] - t0)
        self.assertEqual(self.logged[gets]['t_utc'], sent.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z')
        self.assertGreater(self.logged[gets]['t_utc'], self.logged[gets - 1]['t_utc'])
        self.assertEqual(r['asked_utc'], cache.utc_iso(sent))
        self.assertEqual(self.entries()[0]['asked_utc'], cache.utc_iso(sent))
        self.assertNotEqual(r['asked_utc'], cache.utc_iso(NOW))

    def test_F1_the_five_minutes_are_counted_at_the_ask(self):
        self.ask(now=NOW - dt.timedelta(minutes=4, seconds=55))        # asked 4:55 before the command
        server = Server(self.time)
        fetch.ensure_fresh(self.dir, NOW, full=True, opener=server, sleep=self.time.sleep, clock=self.time.clock,
                           log=self.logged.append)                    # ... which then took over 5 s
        r = self.ask()
        self.assertEqual((r['state'], len(self.mcp.calls)), ('ok', 2))

    def test_F4_two_posts_a_command_in_all(self):
        nf = (200, dict(JSON), (CD / 'ship_not_found.json').read_bytes())
        cases = [([OSError('a'), nf, OSError('b'), OSError('c')], 'tool error: ', 'not asked by cargo size'),
                 ([(503, {}, b''), nf, (503, {}, b''), ok()], 'tool error: ', 'not asked by cargo size'),
                 ([nf, OSError('a'), ok()], 'network', None),        # the retry by cargo size failed
                 ([nf, (502, {}, b''), ok()], 'HTTP 502', None)]
        for answers, reason, note in cases:
            with self.subTest(answers=answers):
                self.setUp()
                self.mcp.answers = list(answers)
                r = self.ask(scu=64)
                self.assertEqual(len(self.mcp.calls), fetch.CD_MAX_POSTS)
                self.assertEqual(r['state'], 'failed')
                self.assertTrue(r['reason'].startswith(reason), r['reason'])
                if note:
                    self.assertIn(note, r['note'])
                else:
                    self.assertNotIn('ship', self.mcp.calls[1]['body']['params']['arguments'])
                self.assertIsNone(self.file_bytes())
        self.assertEqual(fetch.CD_MAX_POSTS, 2)
        self.setUp()
        f = fetch.Fetcher(NOW, self.mcp, self.time.sleep, self.time.clock, self.logged.append)
        for tries in (0, 3):
            with self.assertRaises(ValueError):
                f.post(MCP, PLAN_ARGS, tries=tries)
        self.assertEqual(len(self.mcp.calls), 0)

    def _saved(self, edit):
        self.ask()                                                     # one good entry, asked at NOW
        p = self.dir / fetch.CD_ROUTES
        obj = json.loads(p.read_text(encoding='utf-8'))
        edit(obj['data'][0])
        p.write_text(json.dumps(obj), encoding='utf-8')
        return NOW + dt.timedelta(minutes=1)

    def test_F5_a_saved_answer_of_another_shape_is_no_saved_answer(self):
        def other_shape(e):
            e['routes'] = [{'commodity': 'Gold'}]
        bad = {'another row shape': (other_shape, 'routes[0].from'),
               'a price out of range': (lambda e: e['routes'][0]['from'].__setitem__('price', 1e308),
                                        'routes[0].from.price'),
               'an int of 400 digits': (lambda e: e['routes'][0].__setitem__('net_profit', 10 ** 400),
                                        'routes[0].net_profit'),
               'arguments the request could not have': (lambda e: e['args'].__setitem__('limit', 50), 'args'),
               'no patch': (lambda e: e.pop('patch'), 'patch')}
        for name, (edit, key) in bad.items():
            with self.subTest(name):
                self.setUp()
                later = self._saved(edit)
                faults = []
                self.assertEqual(fetch.cd_entries(self.dir, faults), [])
                self.assertEqual(faults[0][2], f'shape changed: {key}')
                r = self.ask(now=later, offline=True)
                self.assertEqual(r['state'], 'skipped')
                if key == 'args':                   # saved for other options: nothing to say about these
                    self.assertIsNone(r['note'])
                else:
                    self.assertIn(f'was not used (shape changed: {key})', r['note'])
                r = self.ask(now=later)                                 # asked again, as with nothing saved
                self.assertEqual((r['state'], len(self.mcp.calls)), ('ok', 2))
                self.assertEqual('was not used' in (r['note'] or ''), key != 'args')
                self.assertEqual(len(fetch.cd_entries(self.dir)), 1)    # the file holds only the good entry

    def test_F5_a_saved_answer_is_cleaned_like_a_fresh_one(self):
        def hostile(e):
            e['routes'][0]['to']['station'] = '\x1b[2JArea18\u2028'
            e['patch'] = '\x1b[31m' + 'P' * 300
            e['routes'] = e['routes'] * 15                              # 45 rows: 20 kept
        later = self._saved(hostile)
        r = self.ask(now=later, offline=True)
        self.assertEqual(r['state'], 'cached')
        self.assertEqual(r['routes'][0]['to']['station'], '[2JArea18')
        self.assertEqual(r['patch'], '[31m' + 'P' * 56)
        self.assertEqual(len(r['routes']), 20)
        self.assertFalse(any(ch in json.dumps(r, ensure_ascii=False) for ch in '\x1b\u2028'))


class WiringT942(Case):
    """F4 and F5 through `trade.main`, as the review's probes ran them (no socket)."""

    def setUp(self):
        super().setUp()
        shutil.copytree(FIXTURE / 'cache', self.dir)
        for name, value in (('default_opener', self.mcp), ('default_sleep', self.time.sleep),
                            ('default_clock', self.time.clock), ('default_log', self.logged.append)):
            p = mock.patch.object(fetch, name, value)
            p.start()
            self.addCleanup(p.stop)

    def run_cd(self, offline=False, now=FIX_NOW):
        return fix_run(['--auto-load', '--budget', '2000000'], self.dir, offline, now)

    def test_F4_a_command_sends_two_posts_at_most(self):
        nf = (200, dict(JSON), envelope_bytes({'error': 'Ship not found'}, err=True))
        self.mcp.answers = [OSError('a'), nf, OSError('b'), OSError('c')]
        code, out = self.run_cd()
        self.assertEqual((code, len(self.mcp.calls)), (4, 2))
        self.assertEqual(out.splitlines()[0], render_cd.warning('tool error: Ship not found'))

    def test_F5_routes_with_a_saved_row_of_another_shape(self):
        self.mcp.answers = [(200, dict(JSON), CHECK.read_bytes())]
        self.run_cd()
        p = self.dir / fetch.CD_ROUTES
        obj = json.loads(p.read_text(encoding='utf-8'))
        obj['data'][0]['routes'] = [{'commodity': 'Gold'}]
        p.write_text(json.dumps(obj), encoding='utf-8')
        code, out = self.run_cd(offline=True, now='2026-12-16T03:01:00Z')
        self.assertEqual(out.splitlines()[0], render_cd.not_asked())
        # The text output says why the saved answer was not used, as --json's note does.
        self.assertIn('was not used (shape changed:', out.splitlines()[1])
        self.assertEqual(len(self.mcp.calls), 1)


# --- plan T1000 T1: a budget kept on this PC ----------------------------------------------------------

def priced(buy, sell=None, scu=64, fees=None, fuel=None, net=1000, minutes=10.0, pph=None, commodity='Gold'):
    """A parsed row with the figures `apply_budget` reads; invented."""
    r = cd_row(commodity=commodity, buy=buy, sell=sell or buy + 1000, scu=scu)
    r.update(fees=fees, fuel=fuel, net_profit=net, minutes=minutes,
             profit_per_hour=pph if pph is not None else (None if not minutes else round(net * 60 / minutes)))
    return r


class ApplyBudget(unittest.TestCase):
    """`cargodeck.apply_budget`: the cap, the figures worked out again, the order, the counts."""

    def test_the_load_is_what_the_budget_buys_and_a_row_it_cannot_buy_is_left_out(self):
        rows = [priced(2400), priced(200001), priced(1000)]
        got = cargodeck.apply_budget(answer(*rows), 100000)
        # floor(100000 / 2400) = 41 SCU; the cut row's hour falls under the other's, so it ranks second.
        self.assertEqual([(r['commodity'], r['scu'], r['cd_rank']) for r in got['routes']],
                         [('Gold', 64, 3), ('Gold', 41, 1)])
        self.assertIsNone(got['routes'][0]['capped'])                        # 100 SCU affordable: as given
        self.assertEqual(got['local_budget'], {'budget': 100000, 'capped': 1, 'left_out': 1})
        self.assertEqual(cargodeck.apply_budget(answer(priced(2400)), 2400)['routes'][0]['scu'], 1)
        self.assertEqual(cargodeck.apply_budget(answer(priced(2400)), 2399)['local_budget']['left_out'], 1)

    def test_a_cut_row_is_worked_out_again_from_cargodecks_figures(self):
        r = priced(2400, 3200, fees=3200, fuel=400, net=44444, minutes=10.0, pph=266664)
        got = cargodeck.apply_budget(answer(r), 24000)['routes'][0]
        # 10 SCU bought, 54 not: 44,444 - 54 x 800 + 3,200 x 54 / 64 = 3,944; an hour: 3,944 x 60 / 10.
        self.assertEqual((got['scu'], got['net_profit'], got['profit_per_hour'], got['fees'], got['fuel']),
                         (10, 3944, 23664, 500, 400))
        self.assertEqual(got['capped'], {'scu': 64, 'fees': 3200, 'net_profit': 44444, 'profit_per_hour': 266664})
        no_fees = cargodeck.apply_budget(answer(priced(2400, 3200, net=44444, minutes=None)), 24000)['routes'][0]
        self.assertEqual((no_fees['net_profit'], no_fees['fees'], no_fees['profit_per_hour']),
                         (44444 - 54 * 800, None, None))

    def test_the_rows_are_ranked_again_only_when_one_was_cut(self):
        dear = priced(20000, 21500, net=96000, minutes=10.0, commodity='Dear')    # 64 x 1,500 margin
        cheap = priced(1000, 1700, net=44800, minutes=10.0, commodity='Cheap')    # 64 x 700 margin
        rows = [dear, cheap]
        got = cargodeck.apply_budget(answer(*rows), 200000)                      # Dear: 10 SCU, 15,000 net
        self.assertEqual([(r['commodity'], r['cd_rank'], r['net_profit']) for r in got['routes']],
                         [('Cheap', 2, 44800), ('Dear', 1, 15000)])
        by_profit = cargodeck.apply_budget(answer(*rows), 200000, 'profit')
        self.assertEqual([r['commodity'] for r in by_profit['routes']], ['Cheap', 'Dear'])
        rich = cargodeck.apply_budget(answer(*rows), 2000000)                    # nothing cut
        self.assertEqual([r['commodity'] for r in rich['routes']], ['Dear', 'Cheap'])
        odd = cargodeck.apply_budget(answer(priced(1000, pph=5), priced(1000, pph=9)), 10 ** 6)
        self.assertEqual([r['profit_per_hour'] for r in odd['routes']], [5, 9])  # CargoDeck's order kept
        tie = cargodeck.apply_budget(answer(priced(2000, commodity='A', net=500), priced(2000, commodity='B', net=500),
                                            priced(10, commodity='C', net=1, minutes=None)), 20000)
        self.assertEqual([r['commodity'] for r in tie['routes']], ['A', 'B', 'C'])   # ties as CargoDeck; no hour last

    def test_none_changes_nothing_and_the_answer_given_is_not_changed(self):
        a = answer(priced(2400), priced(1000))
        before = json.dumps(a, sort_keys=True)
        self.assertIs(cargodeck.apply_budget(a, None), a)
        cargodeck.apply_budget(a, 50000)
        self.assertEqual(json.dumps(a, sort_keys=True), before)
        failed = cargodeck.apply_budget(cargodeck.result('failed', 'network'), 50000)
        self.assertEqual((failed['routes'], failed['local_budget']), ([], {'budget': 50000, 'capped': 0, 'left_out': 0}))


class LocalBudget(Case):
    """`trade.py routes --local-budget N` (SC Dashboard's trade desk passes the live balance so): the
    balance is in no request body and no cache file; CargoDeck's rows are cut to it here; a typed
    `--budget` is sent as before (plan T1000 T1, steps 1 to 3)."""

    BALANCE = 1234567

    def setUp(self):
        super().setUp()
        shutil.copytree(FIXTURE / 'cache', self.dir)
        self.mcp.answers = [(200, dict(JSON), CHECK.read_bytes())] * 4
        for name, value in (('default_opener', self.mcp), ('default_sleep', self.time.sleep),
                            ('default_clock', self.time.clock), ('default_log', self.logged.append)):
            p = mock.patch.object(fetch, name, value)
            p.start()
            self.addCleanup(p.stop)

    def run_cd(self, argv, cache_dir=None, offline=False):
        return fix_run(['--auto-load', '--systems', 'all', '--json'] + list(argv), cache_dir or self.dir, offline)

    def test_the_balance_is_in_no_request_body_and_no_cache_file(self):
        code, out = self.run_cd(['--local-budget', str(self.BALANCE)])
        self.assertEqual((code, len(self.mcp.calls)), (0, 1))
        sent = self.mcp.calls[0]['kw']['body']
        self.assertEqual(self.mcp.calls[0]['body']['params']['arguments']['budget'], cargodeck.NO_BUDGET)
        prices = [r['from']['buyPriceAuec'] for r in json.loads(json.loads(CHECK.read_bytes())['result']['content'][0]
                                                                 ['text'])['routes']]
        derived = {self.BALANCE} | {self.BALANCE // p for p in prices}               # the balance and its loads
        for n in derived:
            self.assertNotIn(str(n).encode(), sent, n)
            self.assertNotIn(f'{n:,}'.encode(), sent, n)
        cached = (self.dir / fetch.CD_ROUTES).read_bytes()
        self.assertNotIn(str(self.BALANCE).encode(), cached)
        other = self.tmp / 'other'
        shutil.copytree(FIXTURE / 'cache', other)
        self.run_cd([], cache_dir=other)                                              # no balance at all
        self.assertEqual(len(self.mcp.calls), 2)
        self.assertEqual(self.mcp.calls[1]['kw']['body'], sent, 'the same body as with no balance')
        self.assertEqual(json.loads(out)['cargodeck']['local_budget'],
                         {'budget': self.BALANCE, 'capped': 0, 'left_out': 0})         # 64 SCU of Gold is 256,000

    def test_a_typed_budget_is_still_sent(self):
        self.run_cd(['--budget', str(self.BALANCE)])
        self.assertEqual(self.mcp.calls[0]['body']['params']['arguments']['budget'], self.BALANCE)

    def test_the_two_budgets_are_one_or_the_other_and_a_local_one_is_one_or_more(self):
        with mock.patch('sys.stderr', io.StringIO()) as err:
            self.assertEqual(self.run_cd(['--budget', '5', '--local-budget', '5'])[0], 2)
        self.assertIn('not allowed with argument --budget', err.getvalue())
        code, out = self.run_cd(['--local-budget', '0'])
        self.assertEqual((code, out.strip(), self.mcp.calls), (2, '--local-budget must be a whole number of aUEC, 1 or more.', []))

    def test_the_fixture_ranked_for_a_budget(self):
        code, out = self.run_cd(['--local-budget', '100000', '--cd-file', str(CHECK)], offline=True)
        cd = json.loads(out)['cargodeck']
        self.assertEqual((code, self.mcp.calls), (0, []))
        self.assertEqual(cd['local_budget'], {'budget': 100000, 'capped': 6, 'left_out': 0})
        # CargoDeck's #4 (Laranite, 1,250 an SCU of margin) passes its #3 (Agricium, 300) once both are cut.
        self.assertEqual([(r['rank'], r['cd_rank'], r['load']) for r in cd['rows']],
                         [(1, 1, 25), (2, 2, 41), (3, 4, 42), (4, 3, 40), (5, 5, 35), (6, 6, 24)])
        self.assertEqual([r['capped']['scu'] for r in cd['rows']], [64] * 6)
        self.assertEqual(cd['best_confirmed'], 2)
        plain = fix_run(['--auto-load', '--systems', 'all', '--local-budget', '100000', '--cd-file', str(CHECK)])[1]
        lines = plain.splitlines()
        self.assertTrue(lines[1].startswith('#  CD#  buy at -> sell at'), lines[1])
        self.assertIn(render_cd.budget_line(cd['local_budget']), lines)
        self.assertIn(render_cd.CAPPED_FOOTER, lines)
        self.assertIn('59,884*', lines[2])
        bare = fix_run(['--auto-load', '--systems', 'all', '--cd-file', str(CHECK)])[1]
        self.assertNotIn('CD#', bare)
        self.assertNotIn(render_cd.CAPPED_FOOTER, bare)

    def test_the_readers_own_rows_are_capped_as_by_a_typed_budget(self):
        own = lambda *a: json.loads(fix_run(['--no-cd', '--json'] + list(a))[1])['rows']  # noqa: E731
        self.assertEqual(own('--local-budget', '30000'), own('--budget', '30000'))
        self.assertTrue(own())
        self.assertNotEqual(own('--local-budget', '30000'), own())


if __name__ == '__main__':
    unittest.main()
