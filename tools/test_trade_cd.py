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


if __name__ == '__main__':
    unittest.main()
