"""Tests of `tools/sctrade/fetch.py` (plan T931 stage C): R-P1 to R-P5, R-F1 to R-F8, R-C1, R-C2, R-O6.

    python -B -m unittest discover -s tools -p "test_trade_fetch.py"

No test opens a socket (R-T3): every fetch gets a fake opener that records each request (URL and
headers) and answers from an invented server, a fake sleep and a fake clock (no real waiting);
`socket.socket` and the real opener are replaced by ones that fail the test. Every figure, time,
batch id and player name here is invented: the sources' terms forbid reproducing their data.
"""
import ast
import contextlib
import datetime as dt
import io
import json
import math
import shutil
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import trade  # noqa: E402
from sctrade import cache, fetch  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 16, 3, 0, 0, tzinfo=UTC)
TZ = dt.timezone(dt.timedelta(hours=-8))
FIXTURE = TOOLS / 'trade_fixture'
LISTINGS = fetch.LISTINGS
UEX = 'https://api.uexcorp.space/2.0/'
NINE = {
    'https://sc-trade.tools/api/crowdsource/commodity-listings', 'https://sc-trade.tools/api/locations',
    'https://sc-trade.tools/api/ships', 'https://sc-trade.tools/api/commodity/shops',
    'https://sc-trade.tools/api/commodity/items', UEX + 'commodities_prices_all', UEX + 'commodities',
    UEX + 'terminals', 'https://sccargodeck.com/api/reports'}


def iso(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def listing(i, hours_ago=1.0):
    """An invented listing row (the shape of plan 2.5)."""
    ts = NOW - dt.timedelta(hours=hours_ago)
    return {'location': 'stanton > hurston > everus harbor', 'transaction': 'BUYS' if i % 2 else 'SELLS',
            'commodity': 'laranite', 'price': 1000 + i, 'quantity': i, 'saturation': 0.5,
            'boxSizesInScu': None, 'batchId': f'fixture-batch-{i}', 'timestamp': ts.strftime('%Y-%m-%dT%H:%M:%S.000+00:00')}


def cd_row(i, hours_ago=2.0):
    ms = int((NOW - dt.timedelta(hours=hours_ago)).timestamp() * 1000)
    return {'time': ms, 'shop': 'Stanton > microTech > Port Tressler > Port Tressler', 'item': 'Agricium',
            'action': 'BUYS', 'price': 2000 + i, 'qty': 5, 'status': 'LOW', 'inv': 5, 'crowd': 'normal',
            'conf': True, 'id': 7000 + i, 'by': 'Invented Pilot', 'user': 'invented_user'}


class Clock:
    """A fake monotonic clock: `sleep` moves it, each request takes `per_request` seconds."""

    def __init__(self):
        self.t, self.sleeps = 1000.0, []

    def clock(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


class Server:
    """An invented server for the nine URLs; records every request (URL, headers, clock time)."""

    def __init__(self, clock, rows=None, page_size=3):
        self.clock, self.size = clock, page_size
        self.rows = list(rows if rows is not None else [listing(i) for i in range(7)])   # newest first
        self.requests = []
        self.override = {}     # URL path -> list of answers (status, headers, body) or exceptions, used in turn
        self.after_page = None  # a function called after each listings page is served
        self.lists = {'locations': [{'name': 'Stanton > Hurston > Everus Harbor', 'type': 'Space station'}],
                      'ships': [{'name': 'Golem OX', 'maxBoxSizeInScu': 32}],
                      'commodity/shops': [{'name': 'Stanton > Hurston > Everus Harbor'}],
                      'commodity/items': [{'name': 'Laranite'}]}
        self.uex = {'commodities_prices_all': [{'id_terminal': 1, 'commodity_name': 'Laranite', 'price_buy': 0,
                                                'price_sell': 1500, 'date_modified': int(NOW.timestamp()) - 600}],
                    'commodities': [{'name': 'Laranite', 'is_illegal': 0}],
                    'terminals': [{'id': 1, 'name': 'Invented Terminal'}]}
        self.cd = [cd_row(1), cd_row(2)]

    def __call__(self, url, headers):
        self.requests.append({'url': url, 'headers': dict(headers), 't': self.clock.t})
        self.clock.t += 0.05
        path = url.split('?')[0]
        if self.override.get(path):
            a = self.override[path].pop(0)
            if isinstance(a, BaseException):
                raise a
            return a
        if path == LISTINGS:
            return 200, {'content-type': 'application/json'}, self.listings(url)
        if path.startswith('https://sc-trade.tools/api/'):
            return 200, {}, json.dumps(self.lists[path[len('https://sc-trade.tools/api/'):]]).encode()
        if path.startswith(UEX):
            return 200, {}, json.dumps({'status': 'ok', 'data': self.uex[path[len(UEX):]]}).encode()
        if path == 'https://sccargodeck.com/api/reports':
            return 200, {}, json.dumps(self.cd).encode()
        raise AssertionError(f'the fake server has no {url}')

    def listings(self, url):
        q = dict(p.split('=', 1) for p in url.split('?', 1)[1].split('&'))
        rows = self.rows
        if 'submitedAtOrAfter' in q:
            rows = [r for r in rows if r['timestamp'][:19] + 'Z' >= q['submitedAtOrAfter']]
        n = int(q['page'])
        pages = math.ceil(len(rows) / self.size)
        body = {'content': rows[n * self.size:(n + 1) * self.size],
                'page': {'size': self.size, 'number': n, 'totalElements': len(rows), 'totalPages': pages}}
        if self.after_page:
            self.after_page(n)
        return json.dumps(body).encode()

    def urls(self):
        return [r['url'] for r in self.requests]


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='trade_fetch_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = self.tmp / 'cache'
        self.time = Clock()
        self.server = Server(self.time)
        self.logged = []

        def no_socket(*a, **k):
            raise AssertionError('a test opened a socket (R-T3)')

        def no_real_opener(*a, **k):
            raise AssertionError('a test reached the real opener (R-T3)')

        for target, name, value in ((socket, 'socket', no_socket), (socket, 'create_connection', no_socket),
                                    (fetch, 'default_opener', no_real_opener)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def run_fetch(self, now=NOW, **kw):
        return fetch.ensure_fresh(self.dir, now, opener=self.server, sleep=self.time.sleep,
                                  clock=self.time.clock, log=self.logged.append, **kw)

    def read(self, name):
        return json.loads((self.dir / name).read_text(encoding='utf-8'))


class Policy(Case):
    def test_R_P1_allowlist_is_the_nine(self):
        self.assertEqual(set(fetch.URLS.values()), NINE)
        self.assertEqual(set(fetch.URLS), set(cache.FILES))
        for url in NINE:
            self.assertEqual(fetch.check_url(url), url)
        fetch.check_url(LISTINGS + '?page=12&submitedAtOrAfter=2026-12-15T03:00:00Z')

    def test_R_P1_refused_before_the_opener(self):
        bad = ['https://sc-trade.tools/api/tools/trades', 'https://sc-trade.tools/api/commodity/transactions',
               'https://sc-trade.tools/api/commodity/reports', 'https://sc-trade.tools/api/system/time',
               'https://evil.example/api/locations', 'http://sc-trade.tools/api/locations',
               'https://sc-trade.tools:8443/api/locations', 'https://:@sc-trade.tools/api/locations',
               'https://sc-trade.tools/api/locations?page=1', 'https://sc-trade.tools/api/locations#x',
               LISTINGS + '?page=abc', LISTINGS + '?page=1&page=2', LISTINGS + '?size=1000',
               LISTINGS + '?page=1&submitedAtOrAfter=yesterday', 'https://sccargodeck.com/api/me',
               'https://sccargodeck.com/api/data', 'https://api.uexcorp.space/2.0/commodities/',
               'https://SC-TRADE.TOOLS/api/locations', None]
        f = fetch.Fetcher(NOW, self.server, self.time.sleep, self.time.clock, self.logged.append)
        for url in bad:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    f.get(url)
        self.assertEqual(self.server.requests, [])

    def test_R_P1_only_fetch_imports_a_network_module(self):
        files = [TOOLS / 'trade.py'] + sorted((TOOLS / 'sctrade').glob('*.py'))
        net = {'urllib', 'http', 'socket', 'requests', 'ssl', 'httpx', 'aiohttp'}
        for p in files:
            tree = ast.parse(p.read_text(encoding='utf-8'))
            mods = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods |= {a.name.split('.')[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mods.add(node.module.split('.')[0])
            with self.subTest(file=p.name):
                if p.name == 'fetch.py':
                    self.assertTrue(mods & net)
                else:
                    self.assertFalse(mods & net)

    def test_R_P2_exactly_two_headers_on_every_request(self):
        states = self.run_fetch(full=True)
        self.assertEqual({s['state'] for s in states.values()}, {'fresh'})
        self.assertGreaterEqual(len(self.server.requests), 11)
        for r in self.server.requests:
            self.assertEqual(r['headers'], {'User-Agent': 'Mozilla/5.0 (compatible; sc-trade-reader/1.0)',
                                            'Accept': 'application/json'})
            text = (r['url'] + json.dumps(r['headers'])).lower()
            for word in ('token', 'epoch', 'authorization', 'cookie'):
                self.assertNotIn(word, text)
        self.assertEqual({u.split('?')[0] for u in self.server.urls()}, NINE)

    def test_R_P2_real_opener_follows_no_redirect_and_keeps_no_cookie(self):
        handlers = [type(h).__name__ for h in fetch._OPENER.handlers]
        self.assertIn('_NoRedirect', handlers)
        self.assertNotIn('HTTPRedirectHandler', handlers)
        self.assertNotIn('HTTPCookieProcessor', handlers)
        self.assertIsNone(fetch._NoRedirect().redirect_request(None, None, 302, 'Found', {}, 'https://x.example/'))

    def test_R_P3_cache_is_under_git_ignored_guide_data(self):
        rel = cache.DEFAULT_DIR.relative_to(TOOLS.parent).as_posix()
        self.assertEqual(rel, 'guide/data/ref/trade')
        ignore = TOOLS.parent / '.gitignore'
        if not ignore.exists():     # R-T5: an export of tools/ alone has no repo .gitignore beside it
            self.skipTest(f'no {ignore} (not a checkout of the repo): the git-ignore rule cannot be read here')
        lines = ignore.read_text(encoding='utf-8').splitlines()
        self.assertTrue(any(line.strip() in ('guide/data/', '/guide/data/') for line in lines))

    def test_R_P4_closed_endpoint_stops_its_source_without_retry(self):
        for status in (400, 401, 403):
            with self.subTest(status=status):
                self.setUp()
                self.server.override[LISTINGS] = [(status, {}, b'{"error": "invented"}')]
                states = self.run_fetch(full=True)
                sctt = [u for u in self.server.urls() if 'sc-trade.tools' in u]
                self.assertEqual(sctt, [LISTINGS + '?page=0'])     # one request, no retry, no list asked
                self.assertEqual(self.time.sleeps, [s for s in self.time.sleeps if s <= fetch.GAP_S])
                err = states['SCTT']['error']
                self.assertIn(f'closed (R-P4): HTTP {status}', err)
                self.assertIn(LISTINGS, err)
                self.assertIn('must never be changed to send a token', err)
                self.assertEqual(states['SCTT']['state'], 'missing')
                self.assertEqual(states['UEX']['state'], 'fresh')   # R-F8
                self.assertEqual(states['CD']['state'], 'fresh')

    def test_R_P5_cargodeck_names_never_cached(self):
        self.dir.mkdir(parents=True)
        cache.write_atomic(self.dir / 'cd_reports.json', {'_meta': {'fetched_utc': iso(NOW - dt.timedelta(hours=1))},
                                                          'data': [cd_row(9, hours_ago=5)]})
        states = self.run_fetch(prices=True)
        self.assertEqual(states['CD']['state'], 'fresh')
        text = (self.dir / 'cd_reports.json').read_text(encoding='utf-8')
        for word in ('"by"', '"user"', '"id"', 'Invented Pilot', 'invented_user'):
            self.assertNotIn(word, text)
        self.assertEqual(len(self.read('cd_reports.json')['data']), 3)


class Fetching(Case):
    def test_R_F1_one_at_a_time_and_gaps(self):
        self.run_fetch(full=True)
        starts = [r['t'] for r in self.server.requests]
        self.assertGreater(len(starts), 10)
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        self.assertGreaterEqual(min(gaps), 1.1 - 1e-9)
        self.assertEqual(fetch.TIMEOUT_S, 60)
        self.assertEqual(len(self.logged), len(starts))
        self.assertEqual({'t_utc', 'url', 'status', 'bytes', 'attempt'}, set(self.logged[0]))

    def test_R_F1_default_clock_resolves_milliseconds(self):
        import time
        info = time.get_clock_info(fetch.CLOCK_NAME)
        self.assertTrue(info.monotonic)
        self.assertLessEqual(info.resolution, 0.001)
        self.assertIs(fetch.default_clock, getattr(time, fetch.CLOCK_NAME))

    def test_R_F2_retries_twice_on_503_then_succeeds(self):
        self.server.override[UEX + 'commodities_prices_all'] = [(503, {}, b''), (503, {}, b'')]
        states = self.run_fetch(prices=True)
        self.assertEqual(states['UEX']['state'], 'fresh')
        self.assertEqual(self.server.urls().count(UEX + 'commodities_prices_all'), 3)
        self.assertIn(15, self.time.sleeps)
        self.assertIn(30, self.time.sleeps)

    def test_R_F2_gives_up_after_two_retries(self):
        for answer, reason in (((503, {}, b''), 'HTTP 503'), ((429, {}, b''), 'HTTP 429'),
                               (OSError('invented'), 'network (OSError)')):
            with self.subTest(reason=reason):
                self.setUp()
                self.server.override['https://sccargodeck.com/api/reports'] = [answer] * 3
                states = self.run_fetch(prices=True)
                self.assertEqual(self.server.urls().count('https://sccargodeck.com/api/reports'), 3)
                self.assertTrue(states['CD']['error'].startswith(reason))
                self.assertIn('https://sccargodeck.com/api/reports', states['CD']['error'])

    def test_R_F2_retry_after_wins_up_to_120(self):
        url = UEX + 'commodities_prices_all'
        self.server.override[url] = [(429, {'Retry-After': '7'}, b''), (503, {'retry-after': '900'}, b'')]
        self.run_fetch(prices=True)
        self.assertIn(7.0, self.time.sleeps)
        self.assertIn(120.0, self.time.sleeps)
        self.assertNotIn(15, self.time.sleeps)

    def test_R_F2_other_status_fails_at_once(self):
        self.server.override[UEX + 'commodities_prices_all'] = [(404, {}, b''), (302, {'location': 'x'}, b'')]
        states = self.run_fetch(prices=True)
        self.assertEqual(self.server.urls().count(UEX + 'commodities_prices_all'), 1)
        self.assertTrue(states['UEX']['error'].startswith('HTTP 404 at ' + UEX))

    def test_R_F3_ten_minutes_even_with_refresh_and_full(self):
        # T938 R-H1: the quiet time is per file, 5 minutes for cd_reports.json and 10 for the others
        self.run_fetch(full=True)
        n = len(self.server.requests)
        for later, kw in ((4, {'prices': True}), (9, {'full': True})):
            states = self.run_fetch(now=NOW + dt.timedelta(minutes=later), **kw)
            self.assertEqual({u.split('?')[0] for u in self.server.urls()[n:]},
                             set() if later < 5 else {'https://sccargodeck.com/api/reports'})
            self.assertIn('not asked again', states['SCTT']['note'])
            self.assertEqual(states['SCTT']['state'], 'cached')
            self.assertIsNone(states['SCTT']['error'])
        n = len(self.server.requests)
        self.run_fetch(now=NOW + dt.timedelta(minutes=11), prices=True)
        later = self.server.urls()[n:]
        self.assertTrue(later)
        self.assertLessEqual(len(later), 8)
        self.assertTrue(all(u.split('?')[0] in (LISTINGS, UEX + 'commodities_prices_all') for u in later))

    def test_R_F4_full_fetch_dedupes_and_follows_growth(self):
        self.server.rows = [listing(i) for i in range(7)]
        self.server.rows.insert(3, dict(self.server.rows[2]))          # a duplicate row
        grown = []

        def grow(n):
            if n == 1 and not grown:                                    # the list grows while paging
                grown.append(1)
                self.server.rows[0:0] = [listing(i) for i in (100, 101, 102)]
        self.server.after_page = grow
        states = self.run_fetch()
        self.assertEqual(states['SCTT']['state'], 'fresh')
        data = self.read('sctt_listings.json')
        keys = {r['batchId'] for r in data['data']}
        self.assertEqual(len(data['data']), len(keys))
        self.assertTrue({f'fixture-batch-{i}' for i in range(7)} <= keys)   # nothing lost by the shift
        pages = [u for u in self.server.urls() if u.startswith(LISTINGS)]
        self.assertEqual(pages, [f'{LISTINGS}?page={n}' for n in range(len(pages))])
        self.assertEqual(len(pages), 4)          # totalPages read again: 3 at first, 4 after the growth
        self.assertEqual(data['_meta']['last_full_utc'], data['_meta']['fetched_utc'])

    def test_R_F4_full_fetch_replaces_and_its_triggers(self):
        old = [listing(50, hours_ago=3)]
        cases = (('--full', {'full': True}, NOW - dt.timedelta(hours=2), 7),
                 ('over 7 days', {}, NOW - dt.timedelta(days=8), 7),
                 ('server total fell', {'prices': True}, NOW - dt.timedelta(hours=2), 99))
        for label, kw, last_full, server_total in cases:
            with self.subTest(label):
                self.setUp()
                self.dir.mkdir(parents=True)
                cache.write_atomic(self.dir / 'sctt_listings.json', {
                    '_meta': {'fetched_utc': iso(NOW - dt.timedelta(hours=2)), 'last_full_utc': iso(last_full),
                              'server_total': server_total}, 'data': old})
                self.run_fetch(**kw)
                urls = [u for u in self.server.urls() if u.startswith(LISTINGS)]
                self.assertNotIn('submitedAtOrAfter', urls[-1])
                data = self.read('sctt_listings.json')
                self.assertNotIn('fixture-batch-50', {r['batchId'] for r in data['data']})
                self.assertEqual(data['_meta']['fetch'], 'full')

    def test_R_F5_short_fetch_merges_since_last_start_minus_24h(self):
        self.dir.mkdir(parents=True)
        last = NOW - dt.timedelta(hours=2)
        cache.write_atomic(self.dir / 'sctt_listings.json', {
            '_meta': {'fetched_utc': iso(last), 'last_full_utc': iso(NOW - dt.timedelta(days=1)), 'server_total': 7},
            'data': [listing(i, hours_ago=30) for i in range(3, 7)] + [listing(60, hours_ago=40)]})
        self.server.rows = [listing(i, hours_ago=1) for i in range(3)] + [listing(i, hours_ago=30) for i in range(3, 7)]
        states = self.run_fetch(prices=True)
        urls = [u for u in self.server.urls() if u.startswith(LISTINGS)]
        since = iso(last - dt.timedelta(hours=24))
        self.assertEqual(urls[0], LISTINGS + '?page=0')
        self.assertEqual(urls[1:], [f'{LISTINGS}?page=0&submitedAtOrAfter={since}'])
        data = self.read('sctt_listings.json')
        keys = {r['batchId'] for r in data['data']}
        self.assertEqual(keys, {f'fixture-batch-{i}' for i in list(range(7)) + [60]})   # old rows kept
        self.assertEqual(data['_meta']['fetch'], 'short')
        self.assertEqual(data['_meta']['last_full_utc'], iso(NOW - dt.timedelta(days=1)))
        self.assertIn('short fetch', states['SCTT']['note'])

    def test_R_F6_server_ahead_of_the_cache_means_a_full_fetch(self):
        self.dir.mkdir(parents=True)
        cache.write_atomic(self.dir / 'sctt_listings.json', {
            '_meta': {'fetched_utc': iso(NOW - dt.timedelta(hours=2)), 'last_full_utc': iso(NOW - dt.timedelta(days=1)),
                      'server_total': 10}, 'data': [listing(i) for i in range(10)]})
        self.server.rows = [listing(i, hours_ago=40) for i in range(200, 400)]   # 150 rows the short fetch misses
        self.server.size = 50
        states = self.run_fetch(prices=True)
        urls = [u for u in self.server.urls() if u.startswith(LISTINGS)]
        self.assertEqual(urls[-4:], [f'{LISTINGS}?page={n}' for n in range(4)])
        data = self.read('sctt_listings.json')
        self.assertEqual(len(data['data']), 200)
        self.assertEqual(data['_meta']['fetch'], 'full')
        self.assertIn('R-F6', states['SCTT']['note'])

    def test_R_F6_small_drift_needs_no_full_fetch(self):
        self.dir.mkdir(parents=True)
        cache.write_atomic(self.dir / 'sctt_listings.json', {
            '_meta': {'fetched_utc': iso(NOW - dt.timedelta(hours=2)), 'last_full_utc': iso(NOW - dt.timedelta(days=1)),
                      'server_total': 7}, 'data': [listing(i) for i in range(7)]})
        self.server.rows = [listing(i) for i in range(7)] + [listing(i, hours_ago=40) for i in range(300, 340)]
        self.run_fetch(prices=True)
        self.assertEqual(self.read('sctt_listings.json')['_meta']['fetch'], 'short')

    def test_R_F7_a_bad_answer_keeps_the_old_file(self):
        bad = (
            ('sctt_listings.json', LISTINGS, (200, {}, b'{"page": {"totalPages": 1}}'), 'shape changed: content'),
            ('sctt_listings.json', LISTINGS, (200, {}, b'{"content": [{"location": "x"}], "page": {"totalPages": 1}}'),
             'shape changed: transaction'),
            ('uex_prices.json', UEX + 'commodities_prices_all', (200, {}, b'{"status": "error"}'), 'shape changed: status'),
            ('uex_prices.json', UEX + 'commodities_prices_all', (200, {}, b'{"status": "ok", "data": []}'),
             'shape changed: [empty list]'),
            ('cd_reports.json', 'https://sccargodeck.com/api/reports', (200, {}, b'[]'), 'shape changed: [empty list]'),
            ('cd_reports.json', 'https://sccargodeck.com/api/reports', (200, {}, b'not json'), 'shape changed: [json]'),
            ('sctt_locations.json', 'https://sc-trade.tools/api/locations', (200, {}, b'[]'),
             'shape changed: [non-empty list]'),
        )
        for name, url, answer, reason in bad:
            with self.subTest(name=name, reason=reason):
                self.setUp()
                self.dir.mkdir(parents=True)
                src = cache.FILES[name][0]
                old = {'_meta': {'fetched_utc': iso(NOW - dt.timedelta(days=9)), 'last_full_utc': iso(NOW - dt.timedelta(days=9))},
                       'data': [listing(1)] if name == 'sctt_listings.json' else [cd_row(1)] if src == 'CD'
                       else [{'name': 'Invented', 'id_terminal': 1, 'commodity_name': 'Laranite', 'price_buy': 1,
                              'price_sell': 2, 'date_modified': 1}]}
                cache.write_atomic(self.dir / name, old)
                before = (self.dir / name).read_bytes()
                self.server.override[url] = [answer]
                states = self.run_fetch()
                self.assertEqual((self.dir / name).read_bytes(), before)
                self.assertIn(reason, states[src]['error'])
                self.assertIn(url, states[src]['error'])

    def test_R_F8_sources_fail_apart(self):
        self.server.override[LISTINGS] = [OSError('invented')] * 3
        states = self.run_fetch()
        self.assertEqual(states['SCTT']['state'], 'missing')
        self.assertTrue(states['SCTT']['error'].startswith('network'))
        self.assertIn('stopped:', states['SCTT']['note'])
        self.assertEqual((states['UEX']['state'], states['CD']['state']), ('fresh', 'fresh'))
        self.assertEqual(sorted(p.name for p in self.dir.glob('*.json')),
                         sorted(n for n in cache.FILES if not n.startswith('sctt_')))


class CacheRules(Case):
    def test_R_C1_what_is_due(self):
        self.run_fetch(full=True)
        n = len(self.server.requests)
        self.run_fetch(now=NOW + dt.timedelta(minutes=10))     # CD expired (5 min, T938 R-H1), the rest not
        self.assertEqual({u.split('?')[0] for u in self.server.urls()[n:]}, {'https://sccargodeck.com/api/reports'})
        n = len(self.server.requests)
        self.run_fetch(now=NOW + dt.timedelta(minutes=40), prices=True)   # the three price files, no list
        self.assertEqual({u.split('?')[0] for u in self.server.urls()[n:]},
                         {LISTINGS, UEX + 'commodities_prices_all', 'https://sccargodeck.com/api/reports'})
        n = len(self.server.requests)
        self.run_fetch(now=NOW + dt.timedelta(days=8))           # everything expired
        self.assertEqual({u.split('?')[0] for u in self.server.urls()[n:]}, NINE)
        n = len(self.server.requests)
        self.run_fetch(now=NOW + dt.timedelta(days=8, minutes=30), full=True)
        self.assertEqual({u.split('?')[0] for u in self.server.urls()[n:]}, NINE)

    def test_R_C2_a_young_lock_means_no_fetch(self):
        self.dir.mkdir(parents=True)
        (self.dir / cache.LOCK).write_text(json.dumps({'pid': -1, 'start_utc': iso(NOW - dt.timedelta(minutes=2))}))
        states = self.run_fetch()
        self.assertEqual(self.server.requests, [])
        self.assertEqual(states['SCTT']['state'], 'missing')
        self.assertIn('another run is fetching', states['SCTT']['error'])
        self.assertTrue((self.dir / cache.LOCK).exists())

    def test_R_C2_an_old_lock_is_taken_over_and_removed(self):
        self.dir.mkdir(parents=True)
        (self.dir / cache.LOCK).write_text(json.dumps({'pid': -1, 'start_utc': iso(NOW - dt.timedelta(minutes=6))}))
        states = self.run_fetch()
        self.assertEqual(states['UEX']['state'], 'fresh')
        self.assertFalse((self.dir / cache.LOCK).exists())

    def test_R_C2_nothing_due_takes_no_lock(self):
        self.run_fetch(full=True)
        with mock.patch.object(fetch, 'take_lock', side_effect=AssertionError('lock taken')):
            self.run_fetch(now=NOW + dt.timedelta(minutes=1))


class Commands(Case):
    """R-O6 through `trade.main`, the network cut by a failing opener."""

    def main(self, *argv):
        out = io.StringIO()
        err = io.StringIO()

        def down(url, headers):
            self.server.requests.append({'url': url, 'headers': dict(headers), 't': self.time.t})
            raise OSError('invented: the network is down')
        with mock.patch.object(fetch, 'default_opener', down), \
                mock.patch.object(fetch, 'default_sleep', self.time.sleep), \
                mock.patch.object(fetch, 'default_clock', self.time.clock), contextlib.redirect_stderr(err):
            code = trade.main(list(argv) + ['--cache', str(self.dir), '--game-dir', str(FIXTURE / 'game'),
                                            '--store', str(FIXTURE / 'game' / 'state.json')], tz=TZ, out=out)
        return code, out.getvalue(), err.getvalue()

    def test_R_O6_no_cache_and_no_network_is_exit_3(self):
        code, out, err = self.main('prices', 'everus harbor', '--now', iso(NOW))
        self.assertEqual(code, 3)
        self.assertIn('No usable data: SCTT', out)
        self.assertIn('network (OSError) at ' + LISTINGS, out)
        self.assertEqual(len(self.server.requests), 9)            # three sources, three tries each
        self.assertEqual(len(err.strip().splitlines()), 9)        # the request log, one line each

    def test_R_O6_expired_cache_and_no_network_is_exit_4_warning_first(self):
        shutil.copytree(FIXTURE / 'cache', self.dir)
        code, out, _err = self.main('prices', 'everus harbor', '--now', iso(NOW + dt.timedelta(days=2)))
        self.assertEqual(code, 4)
        first = out.splitlines()[0]
        self.assertTrue(first.startswith('WARNING: SCTT could not be refreshed (network (OSError) at '), first)
        self.assertTrue(first.endswith('; its data is 2d old'), first)
        self.assertIn('Everus Harbor', out)

    def test_R_O6_refresh_reports_each_source(self):
        code, out, _err = self.main('refresh', '--now', iso(NOW))
        self.assertEqual(code, 3)
        self.assertEqual([line.split(':')[0] for line in out.splitlines()], ['SCTT', 'UEX', 'CD'])
        self.assertIn('missing', out)

    def test_R_C1_offline_opens_nothing(self):
        shutil.copytree(FIXTURE / 'cache', self.dir)
        code, _out, _err = self.main('prices', 'everus harbor', '--offline', '--now', iso(NOW + dt.timedelta(days=2)))
        self.assertEqual(code, 4)
        self.assertEqual(self.server.requests, [])


if __name__ == '__main__':
    unittest.main()
