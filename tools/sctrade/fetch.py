"""Fetching (plan T931 section 4): the allowlist, politeness, retries, the listing sync, the lock.

The only module of `sctrade` that imports a network module. Everything it may request is the nine
URLs of `URLS` (R-P1), with exactly the two headers of `HEADERS` (R-P2), one request at a time and
at least `GAP_S` between the starts of any two (R-F1). It never sends a credential of any kind and
never calls sc-trade.tools' licensed endpoints (its route finder, best buyers, price histories):
those answers are the part the site licenses, and its terms forbid reproducing its data (plan T931
section 2). An open endpoint that starts answering 400, 401 or 403 stops that source (R-P4).

The seam (R-C3): `ensure_fresh(cache_dir, now, *, prices=False, full=False, opener=None,
sleep=None, clock=None, log=None) -> {source: state}`. `opener(url, headers) -> (status, headers,
bytes)` (a network error raises `OSError` or `http.client.HTTPException`), `sleep(seconds)`,
`clock() -> seconds` (monotonic, fine-grained) and `log(record)` are injected by the tests; the real ones are the
module's `default_opener`, `default_sleep` (`time.sleep`), `default_clock`
(`time.perf_counter`) and `default_log` (one line per request
on stderr: local time to the millisecond, URL, status, bytes). A state is R-O4's (`fetched_utc`, `reports`,
`newest_utc`, `state`, `error`) with `note` (what was done, printed by `refresh`) and `requests`.

States: `fresh` (the price file was fetched in this run), `cached` (within its expiry, or fetched
less than 10 minutes ago: R-F3), `expired` (past its expiry and the refresh failed; `error` says
why, and the command prints R-O6's `WARNING:` line and exits 4), `missing` (no price file and the
fetch failed: exit 3). A failed list file sets `error` and leaves the state to the price file.
`error` starts with R-O6's reason (`network`, `HTTP <n>`, `closed (R-P4)`, `shape changed: <key>`,
`another run is fetching`) and names the URL.

One POST (plan T938 section 4.6, R-K1 to R-K8): the allowlist's tenth entry is SC CargoDeck's MCP
endpoint, `MCP`, which may only be POSTed to, as the nine may only be read with GET
(`check_url(url, method)`). Its body is built by `cargodeck.request_body` (the second tool's by
`cargodeck.prices_body`, H-T2; a margins ask's by `cargodeck.margin_body`, plan T998 M-T4) and nothing
else, and only
`ask_cargodeck` sends it: `ask_cargodeck(cache_dir, now, args, *, offline=False, scu=None,
opener=None, sleep=None, clock=None, log=None) -> dict` (R-K8; `cargodeck.result`'s keys), or for
`margins` `ask_margins(cache_dir, now, args, ...)`, the same path on `cargodeck.check_margin_args`'. It goes
through the same `Fetcher` (one at a time, `GAP_S` after the start of the process's previous request
on the same clock, logged), with its own limits: `POST_TIMEOUT_S`, one retry after `POST_RETRY_S` on
a network error or a 5xx, none on a 429, `CLOSED` is `closed (R-P4)`; exactly the three headers of
`POST_HEADERS`. The same arguments are not asked again within `CD_FRESH_S` (the cached entry is
answered, whatever `--refresh` says), and at most `CD_MAX_POSTS` (two) POSTs a call in all (review
T942 F4, the lead's ruling): the ask and one retry, either R-K4's after a network error or a 5xx, or
R-K3's when CargoDeck does not know the ship and `scu` (the cargo size) was given, whichever comes
first. Every Fetcher given the same `now` on the same clock stamps on one clock (`_ANCHOR`, review
T942 F1), so the POST's log line and `asked_utc` are the time its request started. Answers are cached
in `CD_ROUTES` (R-K7) and read back through `cargodeck.parse_saved` (review T942 F5). A failure of the site never raises and never rewrites that file. For a POST the
opener is called as `opener(url, headers, body=bytes, method='POST', timeout=20, max_bytes=...)`;
a GET still as `opener(url, headers)`.

A second tool on the same POST (plan T964 H-T2): `ask_prices(cache_dir, now, args, *, offline=False,
opener=None, sleep=None, clock=None, log=None) -> dict` sends `cargodeck.PRICES_TOOL`
(`get_commodity_prices`) with `cargodeck.check_price_args`' three arguments (the commodity's name,
`auto_load_only`, `limit`), to the same `MCP` address through the same `Fetcher.post`, with the same
limits (the same arguments not asked again within `CD_FRESH_S`, at most `CD_MAX_POSTS` POSTs a call).
Answers are kept in `CD_PRICES` (parsed rows only, newest first, at most `cargodeck.KEEP_ENTRIES`, none
older than a day) and read back through `cargodeck.parse_saved_prices`.
"""
import datetime as dt
import gzip
import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import cache, cargodeck, sources

USER_AGENT = 'Mozilla/5.0 (compatible; sc-trade-reader/1.0)'
HEADERS = {'User-Agent': USER_AGENT, 'Accept': 'application/json'}   # R-P2: these two, no other
GAP_S = 1.1                 # R-F1: between the starts of any two requests, one clock for all hosts
TIMEOUT_S = 60              # R-F1
RETRY_WAITS = (15, 30)      # R-F2: two retries on 429, 5xx or a network error
RETRY_AFTER_MAX = 120       # R-F2: a numeric Retry-After wins, up to this
QUIET_S = 10 * 60           # R-F3: never the same file again within 10 minutes of its last fetch
QUIET_FILE = {'cd_reports.json': 5 * 60}   # plan T938 R-H1: CargoDeck's reports, 5 minutes (QUIET_S else)
FULL_EVERY_S = 7 * cache.DAY    # R-F4: a full listings fetch at least this often
OVERLAP_S = 24 * 3600       # R-F5: a short fetch asks from the last fetch's start minus this
DRIFT_ROWS, DRIFT_PART = 50, 0.02   # R-F6
CD_KEEP_S = 30 * cache.DAY  # section 4.1: CargoDeck reports kept for 30 days
MAX_PAGES = 1000            # a guard against an answer whose page count never ends
CLOSED = (400, 401, 403)    # R-P4

LISTINGS = 'https://sc-trade.tools/api/crowdsource/commodity-listings'
URLS = {   # section 4.1: the nine, file -> URL (the listings take `page`, `submitedAtOrAfter`)
    'sctt_listings.json': LISTINGS,
    'sctt_locations.json': 'https://sc-trade.tools/api/locations',
    'sctt_ships.json': 'https://sc-trade.tools/api/ships',
    'sctt_shops.json': 'https://sc-trade.tools/api/commodity/shops',
    'sctt_items.json': 'https://sc-trade.tools/api/commodity/items',
    'uex_prices.json': 'https://api.uexcorp.space/2.0/commodities_prices_all',
    'uex_commodities.json': 'https://api.uexcorp.space/2.0/commodities',
    'uex_terminals.json': 'https://api.uexcorp.space/2.0/terminals',
    'cd_reports.json': 'https://sccargodeck.com/api/reports',
}
MCP = 'https://sccargodeck.com/mcp'   # R-K1: the tenth entry, POST only, no query
POST_HEADERS = {'User-Agent': USER_AGENT, 'Accept': 'application/json, text/event-stream',
                'Content-Type': 'application/json'}   # R-K5: these three, no other
POST_TIMEOUT_S = 20         # R-K4
POST_RETRY_S = 5            # R-K4: one retry after this, on a network error or a 5xx; none on a 429
CD_FRESH_S = 5 * 60         # R-K4: the same arguments are not asked again within this
CD_MAX_POSTS = 2            # review T942 F4, the lead's ruling: POSTs a command, in all (the ask and one retry)
CD_ROUTES = 'cd_routes.json'   # R-K7: in the cache folder; not one of `cache.FILES`
CD_PRICES = 'cd_prices.json'   # plan T964 H-T2: `get_commodity_prices`' answers, kept as CD_ROUTES is
ALLOW = {}   # (host, exact path) -> the query keys it may carry (R-P1)
METHOD = {}  # (host, exact path) -> the one method it may be requested with (R-K1)
for _u in URLS.values():
    _p = urllib.parse.urlsplit(_u)
    ALLOW[(_p.netloc, _p.path)] = frozenset({'page', 'submitedAtOrAfter'} if _u == LISTINGS else ())
    METHOD[(_p.netloc, _p.path)] = 'GET'
_p = urllib.parse.urlsplit(MCP)
ALLOW[(_p.netloc, _p.path)], METHOD[(_p.netloc, _p.path)] = frozenset(), 'POST'
QUERY_VALUE = {'page': re.compile(r'\d{1,4}\Z'),
               'submitedAtOrAfter': re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z')}
ORDER = {'SCTT': ['sctt_listings.json', 'sctt_locations.json', 'sctt_ships.json', 'sctt_shops.json',
                  'sctt_items.json'],
         'UEX': ['uex_prices.json', 'uex_commodities.json', 'uex_terminals.json'],
         'CD': ['cd_reports.json']}
CD_KEY = ('time', 'shop', 'item', 'action', 'price')


def check_url(url, method='GET'):
    """R-P1, R-K1: `url` unchanged when it is one of the ten with allowed query keys and `method` is
    its one method (GET for the nine, POST for `MCP`), else `ValueError`."""
    if not isinstance(url, str):
        raise ValueError(f'not an allowed URL: {url!r}')
    p = urllib.parse.urlsplit(url)
    keys = ALLOW.get((p.netloc, p.path))
    if p.scheme != 'https' or keys is None or p.fragment or '@' in p.netloc:
        raise ValueError(f'not an allowed URL: {url}')
    if method != METHOD[(p.netloc, p.path)]:
        raise ValueError(f'not an allowed method for {url}: {method!r}')
    if method == 'POST' and url != MCP:   # R-K1: the POST's URL exactly, not even an empty query
        raise ValueError(f'not an allowed URL: {url}')
    seen = set()
    for part in p.query.split('&') if p.query else ():
        k, eq, v = part.partition('=')
        if not eq or k not in keys or k in seen or not QUERY_VALUE[k].match(v):
            raise ValueError(f'not an allowed query in {url}: {part!r}')
        seen.add(k)
    return url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is not followed (it could lead off the allowlist): a 3xx is answered as itself."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def default_opener(url, headers, body=None, method='GET', timeout=TIMEOUT_S, max_bytes=None):
    """The real request: (status, {lower-case header: value}, body). urllib asks for no compression
    (`Accept-Encoding: identity`), keeps no cookie and follows no redirect. `max_bytes` stops the read
    one byte past it (the POST's 1 MB, R-K6), so a longer answer is refused without being read whole."""
    check_url(url, method)
    if (body is not None) != (method == 'POST') or (body is not None and not cargodeck.is_request_body(body)):
        raise ValueError('a body is sent only with the POST, and only as cargodeck built it (R-K2, H-T2)')
    req = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
    n = -1 if max_bytes is None else max_bytes + 1
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read(n)
    except urllib.error.HTTPError as e:
        try:
            body = e.read(n)
        except (OSError, http.client.HTTPException):
            body = b''
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, body


default_sleep = time.sleep
# R-F1: a clock fine enough for the 1.1 s gap; on Windows before Python 3.13 `time.monotonic`
# moves in steps of about 16 ms, and a live log showed a gap of 1.094 s with it (T934).
CLOCK_NAME = 'perf_counter'
default_clock = getattr(time, CLOCK_NAME)


def default_log(rec):
    """One line per request on stderr: local time, URL, status, bytes."""
    t = cache.parse_utc(rec['t_utc'])
    when = t.astimezone().strftime('%H:%M:%S.%f')[:-3] if t else '?'
    print(f"{when} {rec.get('method', 'GET')} {rec['url']} {rec['status']} {rec['bytes']} bytes", file=sys.stderr,
          flush=True)


class Failure(Exception):
    """A request or an answer that failed; `reason` is R-O6's, `stop` ends the source's fetch."""

    def __init__(self, reason, url, stop=False):
        super().__init__(f'{reason} at {url}')
        self.reason, self.url, self.stop = reason, url, stop


_LAST = {'clock': None, 't': None}   # the process's newest request start, and the clock it was read on
# Review T942 F1: the clock reading at which a command's `now` held, kept per (clock, now), so that every
# Fetcher of one command (`ensure_fresh`'s, then `ask_cargodeck`'s, both given the command's `now`)
# stamps on one clock: `now` plus the time since the first of them began. Before, each Fetcher counted
# from its own start, so the POST's log line, `asked_utc` and the 5-minute window were early by however
# long `ensure_fresh` took.
_ANCHOR = {'clock': None, 'now': None, 't0': None}


class Fetcher:
    """One run's requests: the allowlist, the gap, the retries, the log, the request count. A new
    Fetcher on the same clock keeps the gap after the process's previous request (R-F1, R-K4), so a
    POST after `ensure_fresh`'s last GET waits like any other request; and given the same `now` on the
    same clock it keeps the first one's time (`_ANCHOR`), so its stamps are the real times too."""

    def __init__(self, now, opener, sleep, clock, log):
        self.opener, self.sleep, self.clock, self.log = opener, sleep, clock, log
        if _ANCHOR['clock'] == clock and _ANCHOR['now'] == now:   # `==`: a bound method is new at each use
            self.t0 = _ANCHOR['t0']
        else:
            self.t0 = clock()
            _ANCHOR.update(clock=clock, now=now, t0=self.t0)
        self.now = now
        self.last = _LAST['t'] if _LAST['clock'] == clock else None
        self.count = 0
        self.started = None   # the stamp of the newest request's start (after its gap wait)

    def stamp(self):
        """The run's time now: the command's `now` plus the time spent on its clock since then."""
        return self.now + dt.timedelta(seconds=max(0.0, self.clock() - self.t0))

    def _begin(self):
        """Wait out the gap (R-F1), note the start for this run and the process; the log's time."""
        if self.last is not None:
            wait = self.last + GAP_S - self.clock()
            if wait > 0:
                self.sleep(wait)
        self.last = self.clock()
        _LAST['clock'], _LAST['t'] = self.clock, self.last
        self.count += 1
        self.started = self.stamp()
        return self.started.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

    def post(self, url, args, tries=2, tool=cargodeck.TOOL):
        """R-K1, R-K2, R-K4, R-K5: the one POST, its body built here by `cargodeck.body_for(args, tool)`
        (`cargodeck.body_for(args, tool)` for `tool` one of `cargodeck.TOOLS`, H-T2: no caller hands in a
        body), sent at most `tries` times (a retry only after a network error or a
        5xx); (headers, body) of a 2xx answer, else `Failure` with the bare reason (`network`,
        `HTTP <n>`, `closed (R-P4)`). `self.started` is the stamp of the answered attempt's start."""
        check_url(url, 'POST')   # before any socket (R-K1)
        body = cargodeck.body_for(args, tool)   # R-K2, H-T2: ValueError for any other tool or arguments
        if not 1 <= tries <= 2:
            raise ValueError('a POST is sent once, or twice with its one retry (R-K4)')
        for attempt in range(tries):
            when = self._begin()
            try:
                status, headers, answer = self.opener(url, dict(POST_HEADERS), body=body, method='POST',
                                                      timeout=POST_TIMEOUT_S, max_bytes=cargodeck.MAX_BODY)
                why = None
            except (OSError, http.client.HTTPException) as e:
                status, headers, answer, why = None, {}, b'', f'network ({type(e).__name__})'
            self.log({'t_utc': when, 'method': 'POST', 'url': url, 'status': status if status is not None else why,
                      'bytes': len(answer or b''), 'attempt': attempt + 1})
            if status is not None and 200 <= status < 300:
                return headers or {}, answer or b''
            if status in CLOSED:
                raise Failure('closed (R-P4)', url, stop=True)
            if (status is None or 500 <= status <= 599) and attempt + 1 < tries:
                self.sleep(POST_RETRY_S)
                continue
            raise Failure('network' if status is None else f'HTTP {status}', url, stop=True)
        raise AssertionError('unreachable')

    def get(self, url):
        check_url(url)   # before any socket (R-P1)
        for attempt in range(len(RETRY_WAITS) + 1):
            when = self._begin()
            try:
                status, headers, body = self.opener(url, dict(HEADERS))
            except (OSError, http.client.HTTPException) as e:
                status, headers, body, why = None, {}, b'', f'network ({type(e).__name__})'
            self.log({'t_utc': when, 'url': url, 'status': status if status is not None else why,
                      'bytes': len(body or b''), 'attempt': attempt + 1})
            if status is not None and 200 <= status < 300:
                return headers or {}, body or b''
            if status in CLOSED:
                raise Failure(f'closed (R-P4): HTTP {status}; this endpoint is no longer open, and this tool'
                              ' must never be changed to send a token or a key', url, stop=True)
            retry = status is None or status == 429 or 500 <= status <= 599
            if not retry:
                raise Failure(f'HTTP {status}', url)
            if attempt == len(RETRY_WAITS):
                raise Failure(why if status is None else f'HTTP {status}', url, stop=True)
            wait = RETRY_WAITS[attempt]
            after = _header(headers, 'retry-after')
            if after is not None and re.fullmatch(r'\s*\d+(\.\d+)?\s*', after):
                wait = min(float(after), RETRY_AFTER_MAX)
            self.sleep(wait)
        raise AssertionError('unreachable')

    def get_json(self, url, kind):
        """The answer as JSON, its shape checked (R-F7), and its sha256."""
        headers, body = self.get(url)
        enc = (_header(headers, 'content-encoding') or 'identity').strip().lower()
        if enc == 'gzip':
            try:
                body = gzip.decompress(body)
            except (OSError, EOFError):
                raise Failure('shape changed: [gzip]', url)
        elif enc != 'identity':
            raise Failure(f'shape changed: [content-encoding {enc}]', url)
        try:
            payload = json.loads(body.decode('utf-8'))
        except (UnicodeDecodeError, ValueError):
            raise Failure('shape changed: [json]', url)
        missing = sources.check(kind, payload)
        if missing:
            raise Failure(f'shape changed: {missing}', url)
        return payload, hashlib.sha256(body).hexdigest()


def _header(headers, name):
    for k, v in (headers or {}).items():
        if str(k).lower() == name:
            return str(v)
    return None


def _age_s(now, iso):
    t = cache.parse_utc(iso)
    return None if t is None else (now - t).total_seconds()


def _mins(s):
    return f'{max(0, int(s // 60))} min'


# --- the lock (R-C2) ---------------------------------------------------------------------------

def take_lock(cache_dir, now):
    """(True, None) when this run holds `fetch.lock` now, else (False, its age in seconds)."""
    p = Path(cache_dir) / cache.LOCK
    p.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            age = _lock_age(p, now)
            if age is not None and abs(age) < cache.LOCK_S:
                return False, age
            try:
                p.unlink()   # older than 5 minutes: a run that ended without removing it
            except OSError:
                return False, age
            continue
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump({'pid': os.getpid(), 'start_utc': cache.utc_iso(now)}, f)
        return True, None
    return False, None


def _lock_age(p, now):
    try:
        return _age_s(now, json.loads(p.read_text(encoding='utf-8')).get('start_utc'))
    except (OSError, ValueError, AttributeError):
        return None


def drop_lock(cache_dir):
    p = Path(cache_dir) / cache.LOCK
    try:
        if json.loads(p.read_text(encoding='utf-8')).get('pid') == os.getpid():
            p.unlink()
    except (OSError, ValueError, AttributeError):
        pass


# --- the files -----------------------------------------------------------------------------------

def _rows_of(obj):
    return obj['data'] if obj and isinstance(obj.get('data'), list) else []


def _listing_key(r):
    return tuple(json.dumps(r.get(k), sort_keys=True) for k in sources.LISTING_KEY)


def _merge(rows, new, keyf):
    seen = {keyf(r) for r in rows}
    added = 0
    for r in new:
        if isinstance(r, dict) and keyf(r) not in seen:
            seen.add(keyf(r))
            rows.append(r)
            added += 1
    return added


def fetch_listings(f, cache_dir, obj, force_full):
    """R-F4 to R-F6. Writes `sctt_listings.json`; returns the note."""
    meta = obj['_meta'] if obj else {}
    rows = [r for r in _rows_of(obj) if isinstance(r, dict)]
    last_full = _age_s(f.now, meta.get('last_full_utc'))
    since = cache.parse_utc(meta.get('fetched_utc'))
    why = ('--full' if force_full else 'no cache' if not obj else 'no full fetch yet' if last_full is None
           else 'last full fetch over 7 days ago' if last_full > FULL_EVERY_S else None)
    note = ''
    if why is None and since is None:
        why = 'no fetch time in the cache'
    if why is None:
        start = cache.utc_iso(f.stamp())
        p0, _ = f.get_json(f'{LISTINGS}?page=0', 'sctt_listings_page')
        total = p0['page'].get('totalElements')
        if not p0['content'] and rows:
            raise Failure('shape changed: [empty page 0]', LISTINGS)
        old_total = meta.get('server_total')
        if isinstance(total, int) and isinstance(old_total, int) and total < old_total:
            why = f'the server total fell from {old_total:,} to {total:,}'
        else:
            merged = list(rows)
            added = _merge(merged, p0['content'], _listing_key)
            after = cache.utc_iso(since - dt.timedelta(seconds=OVERLAP_S))
            page, pages, read = 0, 1, 1
            while page < pages and page < MAX_PAGES:
                d, _ = f.get_json(f'{LISTINGS}?page={page}&submitedAtOrAfter={after}', 'sctt_listings_page')
                read += 1
                pages = _pages(d)
                added += _merge(merged, d['content'], _listing_key)
                page += 1
                if not d['content']:
                    break
            cache.write_atomic(Path(cache_dir) / 'sctt_listings.json', {
                '_meta': {'fetched_utc': start, 'last_full_utc': meta.get('last_full_utc'),
                          'server_total': total if isinstance(total, int) else old_total, 'pages': read,
                          'fetch': 'short', 'since_utc': after, 'user_agent': USER_AGENT},
                'data': merged})
            note = f'listings: short fetch since {after}, {read} pages, {added:,} new rows, {len(merged):,} kept'
            if isinstance(total, int) and total - len(merged) > max(DRIFT_ROWS, DRIFT_PART * len(merged)):
                why = f'the server holds {total:,}, the cache {len(merged):,} (R-F6)'   # R-F6
            else:
                return note
    start = cache.utc_iso(f.stamp())
    merged, page, pages, total = [], 0, 1, None
    while page < pages and page < MAX_PAGES:
        d, _ = f.get_json(f'{LISTINGS}?page={page}', 'sctt_listings_page')
        pages = _pages(d)
        total = d['page'].get('totalElements', total)
        _merge(merged, d['content'], _listing_key)
        page += 1
        if not d['content']:
            break
    if not merged and rows:
        raise Failure('shape changed: [no rows]', LISTINGS)
    cache.write_atomic(Path(cache_dir) / 'sctt_listings.json', {
        '_meta': {'fetched_utc': start, 'last_full_utc': start,
                  'server_total': total if isinstance(total, int) else None, 'pages': page,
                  'fetch': 'full', 'user_agent': USER_AGENT},
        'data': merged})
    full = f'listings: full fetch ({why}), {page} pages, {len(merged):,} unique rows of {total} on the server'
    return f'{note}; {full}' if note else full


def _pages(d):
    n = d['page'].get('totalPages')
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise Failure('shape changed: page.totalPages', LISTINGS)
    return n


def fetch_plain(f, cache_dir, name, obj):
    """One of the other eight files. Returns the note."""
    url = URLS[name]
    start = cache.utc_iso(f.stamp())
    payload, sha = f.get_json(url, name)
    data = payload['data'] if name.startswith('uex_') else payload
    old = _rows_of(obj)
    if name == 'cd_reports.json':
        fresh = [sources.strip_cd(r) for r in data]   # R-P5: before anything is kept
        kept = [sources.strip_cd(r) for r in old if isinstance(r, dict)]
        _merge(kept, fresh, lambda r: tuple(json.dumps(r.get(k), sort_keys=True) for k in CD_KEY))
        floor = (f.now.timestamp() - CD_KEEP_S) * 1000
        data = sorted((r for r in kept if sources.number(r.get('time')) and sources.number(r['time']) >= floor),
                      key=lambda r: -sources.number(r['time']))
        if not fresh and old:
            raise Failure('shape changed: [empty list]', url)
    elif not data and old:
        raise Failure('shape changed: [empty list]', url)
    cache.write_atomic(Path(cache_dir) / name, {'_meta': {'url': url, 'fetched_utc': start, 'sha256': sha},
                                                'data': data})
    return f'{name[:-5]}: {len(data):,} rows'


# --- the run -------------------------------------------------------------------------------------

def _due(name, obj, problem, now, prices, full):
    """(fetch it?, why not): R-C1's rules, then R-F3's ten minutes."""
    src, ttl, is_price = cache.FILES[name]
    age = _age_s(now, obj['_meta'].get('fetched_utc')) if obj else None
    wanted = full or obj is None or age is None or age > ttl or (prices and is_price)
    if not wanted:
        return False, None
    if age is not None and age < QUIET_FILE.get(name, QUIET_S):
        return False, f'{name[:-5]} fetched {_mins(age)} ago, not asked again'
    return True, None


def ensure_fresh(cache_dir, now, *, prices=False, full=False, opener=None, sleep=None, clock=None, log=None):
    """Bring the cache's due files up to date (R-C1); returns {source: state} (module docstring)."""
    cache_dir = Path(cache_dir)
    f = Fetcher(now, opener or default_opener, sleep or default_sleep, clock or default_clock, log or default_log)
    plan, notes, errors, fetched = {}, {s: [] for s in cache.SOURCES}, {s: [] for s in cache.SOURCES}, set()
    for s in cache.SOURCES:
        for name in ORDER[s]:
            obj, problem = cache.read(cache_dir, name)
            go, why = _due(name, obj, problem, now, prices, full)
            if go:
                plan.setdefault(s, []).append((name, obj))
            elif why:
                notes[s].append(why)
    counts = {s: 0 for s in cache.SOURCES}
    if plan:
        held, age = take_lock(cache_dir, now)
        if not held:
            started = f'started {_mins(age)} ago' if age is not None else 'start not readable'
            for s in plan:
                errors[s].append(f'another run is fetching ({cache.LOCK}, {started}); answered from the cache')
        else:
            try:
                for s in cache.SOURCES:
                    before = f.count
                    for name, obj in plan.get(s, []):
                        try:
                            if name == 'sctt_listings.json':
                                notes[s].append(fetch_listings(f, cache_dir, obj, full))
                            else:
                                notes[s].append(fetch_plain(f, cache_dir, name, obj))
                            fetched.add(name)
                        except Failure as e:
                            errors[s].append(str(e))
                            if e.stop:
                                rest = [n for n, _ in plan[s] if n != name and n not in fetched]
                                if rest:
                                    notes[s].append('stopped: ' + ', '.join(n[:-5] for n in rest) + ' not asked')
                                break
                    counts[s] = f.count - before
            finally:
                drop_lock(cache_dir)
    return {s: _state(s, cache_dir, now, fetched, notes[s], errors[s], counts[s]) for s in cache.SOURCES}


def _state(s, cache_dir, now, fetched, notes, errors, count):
    name = cache.PRICE_FILE[s]
    obj, _problem = cache.read(cache_dir, name)
    ttl = cache.FILES[name][1]
    reports, newest = 0, None
    if obj:
        rows = _rows_of(obj)
        reps = (sources.sctt_reports(rows)[0] if s == 'SCTT' else sources.uex_reports(rows) if s == 'UEX'
                else sources.cd_reports(rows))
        reports = len(reps)
        newest = max((r['ts'] for r in reps), default=None)
    age = _age_s(now, obj['_meta'].get('fetched_utc')) if obj else None
    if name in fetched:
        state = 'fresh'
    elif obj is None:
        state = 'missing'
    elif age is None or age > ttl:
        state = 'expired'
    else:
        state = 'cached'
    error = '; '.join(errors) or None
    if state == 'expired' and error is None:
        error = 'not fetched'
    note = '; '.join(notes + [f'{count} requests'] if count else notes) or None
    return {'fetched_utc': obj['_meta'].get('fetched_utc') if obj else None, 'reports': reports,
            'newest_utc': newest, 'state': state, 'error': error, 'note': note, 'requests': count}


# --- CargoDeck's route finder (plan T938 R-K4, R-K7, R-K8) -----------------------------------------

def cd_entries(cache_dir, faults=None):
    """R-K7: the entries of `CD_ROUTES`, newest first, each read through `cargodeck.parse_saved` (the
    same check and cleaning as a fresh answer, review T942 F5) and with a readable `asked_utc`. An entry
    that fails is passed over, as if not saved; when `faults` is a list, (the entry's `args` key or
    None, its `asked_as` key or None, the reason) is appended to it for each one."""
    obj, _problem = cache.read(cache_dir, CD_ROUTES)
    rows = obj['data'] if obj and isinstance(obj.get('data'), list) else []
    out = []
    for e in rows:
        try:
            ok = cargodeck.parse_saved(e)
            if cache.parse_utc(ok['asked_utc']) is None:
                raise cargodeck.Shape('asked_utc')
            out.append(ok)
        except cargodeck.Shape as s:
            if faults is not None:
                keys = [cargodeck.args_key(e[k]) if isinstance(e, dict) and isinstance(e.get(k), dict) else None
                        for k in ('args', 'asked_as')]
                faults.append((keys[0], keys[1], f'shape changed: {s.key}'))
    return out


def _cd_fault(faults, args):
    """The note for a saved answer for `args` that failed its check (review T942 F5), else None."""
    key = cargodeck.args_key(args)
    for a, b, why in faults:
        if key in (a, b):
            return f'the saved answer for these options in {CD_ROUTES} was not used ({why})'
    return None


def _cd_find(entries, args):
    """The newest entry asked with `args`, or answered for them by cargo size (`asked_as`, R-K3)."""
    key = cargodeck.args_key(args)
    for e in entries:
        if cargodeck.args_key(e['args']) == key or (
                isinstance(e.get('asked_as'), dict) and cargodeck.args_key(e['asked_as']) == key):
            return e
    return None


def _cd_write(cache_dir, now, entry):
    """R-K7: the new entry first, the one with the same `args` replaced, entries over a day old
    dropped, at most `cargodeck.KEEP_ENTRIES`; parsed rows only, through `cache.write_atomic`."""
    key = cargodeck.args_key(entry['args'])
    keep = [entry]
    for e in cd_entries(cache_dir):
        age = _age_s(now, e['asked_utc'])
        if cargodeck.args_key(e['args']) != key and age is not None and age <= cargodeck.KEEP_S:
            keep.append(e)
    cache.write_atomic(Path(cache_dir) / CD_ROUTES, {'_meta': {'endpoint': MCP, 'user_agent': USER_AGENT},
                                                    'data': keep[:cargodeck.KEEP_ENTRIES]})


def _cd_answer(state, e, now, note=None):
    age = _age_s(now, e['asked_utc'])
    if note is None and isinstance(e.get('asked_as'), dict):
        note = (f"CargoDeck did not know the ship {e['asked_as'].get('ship')!r}; "
                f"asked by cargo size, {e['args'].get('scu')} SCU")
    return cargodeck.result(state, args=e['args'], asked_utc=e['asked_utc'],
                            age_min=None if age is None else max(0, int(age // 60)),
                            parsed={'patch': e.get('patch'), 'updated_utc': e.get('updated_utc'),
                                    'routes': e['routes']}, note=note)


def ask_cargodeck(cache_dir, now, args, *, offline=False, scu=None, opener=None, sleep=None, clock=None,
                  log=None):
    """R-K8: CargoDeck's routes for `args` (`cargodeck.args_for`'s): `ok` asked now, `cached` (an entry
    under `CD_FRESH_S` old, or any age with `offline`), `failed` (`reason` `network`, `HTTP <n>`,
    `closed (R-P4)`, `shape changed: <key>`, `tool error: <text>`), or `skipped` (`offline, nothing
    cached`). `scu`, the cargo size, allows R-K3's one retry when CargoDeck does not know the ship.
    Bad `args` are a `ValueError` before anything is read or sent; a failure of the site never raises
    and never changes the cache file."""
    return _ask_routes(cache_dir, now, cargodeck.check_args(args), offline, scu, opener, sleep, clock, log)


def ask_margins(cache_dir, now, args, *, offline=False, opener=None, sleep=None, clock=None, log=None):
    """Plan T998 M-T4: one margins ask (`cargodeck.margin_args`'), by `ask_cargodeck`'s path and rules:
    the one allowed POST (its body `cargodeck.margin_body`'s), at most two POSTs (the ask and one retry
    after a network error or a 5xx, none after a 429), the same arguments not asked again within
    `CD_FRESH_S`, kept in `CD_ROUTES` under its arguments, any kept answer with `offline`. R-K8's dict.
    Bad `args` are a `ValueError` before anything is read or sent."""
    return _ask_routes(cache_dir, now, cargodeck.check_margin_args(args), offline, None, opener, sleep, clock, log)


def _ask_routes(cache_dir, now, args, offline, scu, opener, sleep, clock, log):
    """`ask_cargodeck`'s and `ask_margins`' one path, on arguments their own check has passed."""
    # One clock with the command's other Fetchers (review T942 F1): `now` is the command's start, and
    # `t` the time now, after whatever `ensure_fresh` took.
    f = Fetcher(now, opener or default_opener, sleep or default_sleep, clock or default_clock, log or default_log)
    t = f.stamp()
    faults = []
    entries = cd_entries(cache_dir, faults)
    hit = _cd_find(entries, args)
    if hit is not None:
        age = _age_s(t, hit['asked_utc'])
        if offline or (age is not None and 0 <= age < CD_FRESH_S):
            return _cd_answer('cached', hit, t)
    if offline:
        return cargodeck.result('skipped', 'offline, nothing cached', args=args, note=_cd_fault(faults, args))
    asked, note = args, _cd_fault(faults, args)
    for turn in range(2):
        failed = None
        try:
            # Review T942 F4, the lead's ruling: at most CD_MAX_POSTS POSTs a command in all, the first
            # ask and one retry, whether that retry is R-K4's (a network error or a 5xx) or R-K3's.
            headers, answer = f.post(MCP, asked, tries=CD_MAX_POSTS - f.count)
            start = cache.utc_iso(f.started)
            enc = (_header(headers, 'content-encoding') or 'identity').strip().lower()
            if enc != 'identity':
                raise cargodeck.Shape(f'[content-encoding {cargodeck.clean(enc, 20)}]')
            parsed = cargodeck.parse_answer(answer, _header(headers, 'content-type'))
        except Failure as e:
            failed = (e.reason, 'the endpoint refused the request (HTTP 400, 401 or 403): it is no longer open, and'
                      ' this tool must never be changed to send a key' if e.reason.startswith('closed') else str(e))
        except cargodeck.Shape as e:
            failed = (f'shape changed: {e.key}', None)
        except cargodeck.ToolError as e:
            if turn == 0 and 'ship' in asked and scu is not None and 'not found' in e.text.lower():
                by_size = cargodeck.by_cargo(asked, scu)    # R-K3: once more, by the cargo size
                hit = _cd_find(entries, by_size)
                age = _age_s(f.stamp(), hit['asked_utc']) if hit else None
                ship_note = f"CargoDeck does not know the ship {asked['ship']!r}; asked by cargo size, {scu} SCU"
                if age is not None and 0 <= age < CD_FRESH_S:
                    return _cd_answer('cached', hit, f.stamp(), ship_note)
                if f.count < CD_MAX_POSTS:
                    asked, note = by_size, '; '.join(n for n in (note, ship_note) if n)
                    continue
                failed = (f'tool error: {e.text}', f"CargoDeck does not know the ship {asked['ship']!r}; not asked by "
                          f'cargo size: {CD_MAX_POSTS} POSTs a command at most, and the retry was spent')
            else:
                failed = (f'tool error: {e.text}', None)
        if failed:
            return cargodeck.result('failed', failed[0], args=asked, note=failed[1] if failed[1] else note)
        entry = {'args': asked, 'asked_utc': start, 'patch': parsed['patch'], 'updated_utc': parsed['updated_utc'],
                 'routes': parsed['routes']}
        if asked is not args:
            entry['asked_as'] = args
        _cd_write(cache_dir, f.stamp(), entry)
        return cargodeck.result('ok', args=asked, asked_utc=start, age_min=0, parsed=parsed, note=note)
    raise AssertionError('unreachable')


# --- CargoDeck's get_commodity_prices (plan T964 H-T2) ----------------------------------------------

def cd_price_entries(cache_dir, faults=None):
    """The entries of `CD_PRICES`, newest first, each read through `cargodeck.parse_saved_prices` and
    with a readable `asked_utc`; an entry that fails is passed over (its `args` key and the reason are
    appended to `faults` when it is a list)."""
    obj, _problem = cache.read(cache_dir, CD_PRICES)
    rows = obj['data'] if obj and isinstance(obj.get('data'), list) else []
    out = []
    for e in rows:
        try:
            ok = cargodeck.parse_saved_prices(e)
            if cache.parse_utc(ok['asked_utc']) is None:
                raise cargodeck.Shape('asked_utc')
            out.append(ok)
        except cargodeck.Shape as s:
            if faults is not None:
                key = cargodeck.args_key(e['args']) if isinstance(e, dict) and isinstance(e.get('args'), dict) else None
                faults.append((key, None, f'shape changed: {s.key}'))
    return out


def _cd_price_write(cache_dir, now, entry):
    """The new entry first, the one with the same `args` replaced, entries over a day old dropped, at
    most `cargodeck.KEEP_ENTRIES`; parsed rows only, through `cache.write_atomic`."""
    key = cargodeck.args_key(entry['args'])
    keep = [entry]
    for e in cd_price_entries(cache_dir):
        age = _age_s(now, e['asked_utc'])
        if cargodeck.args_key(e['args']) != key and age is not None and age <= cargodeck.KEEP_S:
            keep.append({k: e[k] for k in ('args', 'asked_utc', 'commodity', 'patch', 'total', 'rows')})
    cache.write_atomic(Path(cache_dir) / CD_PRICES, {'_meta': {'endpoint': MCP, 'user_agent': USER_AGENT,
                                                              'tool': cargodeck.PRICES_TOOL},
                                                    'data': keep[:cargodeck.KEEP_ENTRIES]})


def _price_answer(state, e, now):
    age = _age_s(now, e['asked_utc'])
    return cargodeck.prices_result(state, args=e['args'], asked_utc=e['asked_utc'],
                                   age_min=None if age is None else max(0, int(age // 60)), parsed=e)


def ask_prices(cache_dir, now, args, *, offline=False, opener=None, sleep=None, clock=None, log=None):
    """H-T2: CargoDeck's sell terminals for `args` (`cargodeck.price_args`'): `ok` asked now, `cached` (an
    entry under `CD_FRESH_S` old, or any age with `offline`), `failed` (`network`, `HTTP <n>`,
    `closed (R-P4)`, `shape changed: <key>`, `tool error: <text>`), or `skipped` (`offline, nothing
    cached`). Bad `args` are a `ValueError` before anything is read or sent; a failure of the site never
    raises and never changes the cache file."""
    args = cargodeck.check_price_args(args)
    f = Fetcher(now, opener or default_opener, sleep or default_sleep, clock or default_clock, log or default_log)
    t = f.stamp()
    faults = []
    key = cargodeck.args_key(args)
    hit = next((e for e in cd_price_entries(cache_dir, faults) if cargodeck.args_key(e['args']) == key), None)
    if hit is not None:
        age = _age_s(t, hit['asked_utc'])
        if offline or (age is not None and 0 <= age < CD_FRESH_S):
            return _price_answer('cached', hit, t)
    note = _cd_fault(faults, args)
    if note:
        note = note.replace(CD_ROUTES, CD_PRICES)
    if offline:
        return cargodeck.prices_result('skipped', 'offline, nothing cached', args=args, note=note)
    try:
        headers, answer = f.post(MCP, args, tries=CD_MAX_POSTS, tool=cargodeck.PRICES_TOOL)
        start = cache.utc_iso(f.started)
        enc = (_header(headers, 'content-encoding') or 'identity').strip().lower()
        if enc != 'identity':
            raise cargodeck.Shape(f'[content-encoding {cargodeck.clean(enc, 20)}]')
        parsed = cargodeck.parse_prices_answer(answer, _header(headers, 'content-type'))
    except Failure as e:
        why = ('the endpoint refused the request (HTTP 400, 401 or 403): it is no longer open, and this tool must'
               ' never be changed to send a key' if e.reason.startswith('closed') else str(e))
        return cargodeck.prices_result('failed', e.reason, args=args, note=why)
    except cargodeck.Shape as e:
        return cargodeck.prices_result('failed', f'shape changed: {e.key}', args=args, note=note)
    except cargodeck.ToolError as e:
        return cargodeck.prices_result('failed', f'tool error: {e.text}', args=args, note=note)
    entry = {'args': args, 'asked_utc': start, 'commodity': parsed['commodity'], 'patch': parsed['patch'],
             'total': parsed['total'], 'rows': parsed['rows']}
    _cd_price_write(cache_dir, f.stamp(), entry)
    return cargodeck.prices_result('ok', args=args, asked_utc=start, age_min=0, parsed=parsed, note=note)
