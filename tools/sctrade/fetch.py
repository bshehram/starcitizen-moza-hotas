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

from . import cache, sources

USER_AGENT = 'Mozilla/5.0 (compatible; sc-trade-reader/1.0)'
HEADERS = {'User-Agent': USER_AGENT, 'Accept': 'application/json'}   # R-P2: these two, no other
GAP_S = 1.1                 # R-F1: between the starts of any two requests, one clock for all hosts
TIMEOUT_S = 60              # R-F1
RETRY_WAITS = (15, 30)      # R-F2: two retries on 429, 5xx or a network error
RETRY_AFTER_MAX = 120       # R-F2: a numeric Retry-After wins, up to this
QUIET_S = 10 * 60           # R-F3: never the same file again within 10 minutes of its last fetch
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
ALLOW = {}   # (host, exact path) -> the query keys it may carry (R-P1)
for _u in URLS.values():
    _p = urllib.parse.urlsplit(_u)
    ALLOW[(_p.netloc, _p.path)] = frozenset({'page', 'submitedAtOrAfter'} if _u == LISTINGS else ())
QUERY_VALUE = {'page': re.compile(r'\d{1,4}\Z'),
               'submitedAtOrAfter': re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z')}
ORDER = {'SCTT': ['sctt_listings.json', 'sctt_locations.json', 'sctt_ships.json', 'sctt_shops.json',
                  'sctt_items.json'],
         'UEX': ['uex_prices.json', 'uex_commodities.json', 'uex_terminals.json'],
         'CD': ['cd_reports.json']}
CD_KEY = ('time', 'shop', 'item', 'action', 'price')


def check_url(url):
    """R-P1: `url` unchanged when it is one of the nine with allowed query keys, else `ValueError`."""
    if not isinstance(url, str):
        raise ValueError(f'not an allowed URL: {url!r}')
    p = urllib.parse.urlsplit(url)
    keys = ALLOW.get((p.netloc, p.path))
    if p.scheme != 'https' or keys is None or p.fragment or '@' in p.netloc:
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


def default_opener(url, headers):
    """The real request: (status, {lower-case header: value}, body). urllib asks for no compression
    (`Accept-Encoding: identity`), keeps no cookie and follows no redirect."""
    req = urllib.request.Request(check_url(url), headers=dict(headers), method='GET')
    try:
        with _OPENER.open(req, timeout=TIMEOUT_S) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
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
    print(f"{when} GET {rec['url']} {rec['status']} {rec['bytes']} bytes", file=sys.stderr, flush=True)


class Failure(Exception):
    """A request or an answer that failed; `reason` is R-O6's, `stop` ends the source's fetch."""

    def __init__(self, reason, url, stop=False):
        super().__init__(f'{reason} at {url}')
        self.reason, self.url, self.stop = reason, url, stop


class Fetcher:
    """One run's requests: the allowlist, the gap, the retries, the log, the request count."""

    def __init__(self, now, opener, sleep, clock, log):
        self.opener, self.sleep, self.clock, self.log = opener, sleep, clock, log
        self.now, self.t0 = now, clock()
        self.last = None
        self.count = 0

    def stamp(self):
        """The run's time now: the run's clock plus the time spent since it started."""
        return self.now + dt.timedelta(seconds=max(0.0, self.clock() - self.t0))

    def get(self, url):
        check_url(url)   # before any socket (R-P1)
        for attempt in range(len(RETRY_WAITS) + 1):
            if self.last is not None:
                wait = self.last + GAP_S - self.clock()
                if wait > 0:
                    self.sleep(wait)
            self.last = self.clock()
            when = self.stamp().strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
            self.count += 1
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
    if age is not None and age < QUIET_S:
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
