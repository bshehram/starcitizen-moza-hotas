"""The cache folder (plan T931 section 4.1): read, atomic write, ages and expiry.

Each file is `{"_meta": {...}, "data": ...}`, written to a temporary file in the same folder and
moved into place, so a reader never sees half a file. The default folder is
`guide/data/ref/trade/` (git-ignored: the sources' terms forbid republishing their data).
"""
import datetime as dt
import json
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DIR = REPO / 'guide' / 'data' / 'ref' / 'trade'

UTC = dt.timezone.utc
MIN = 60
DAY = 24 * 60 * MIN

# name -> (source label, expires after seconds, holds price reports)
FILES = {
    'sctt_listings.json': ('SCTT', 60 * MIN, True),
    'sctt_locations.json': ('SCTT', 7 * DAY, False),
    'sctt_ships.json': ('SCTT', 7 * DAY, False),
    'sctt_shops.json': ('SCTT', 7 * DAY, False),
    'sctt_items.json': ('SCTT', 7 * DAY, False),
    'uex_prices.json': ('UEX', 15 * MIN, True),       # plan T938 R-H1 (60 until Dec 17)
    'uex_commodities.json': ('UEX', 7 * DAY, False),
    'uex_terminals.json': ('UEX', 7 * DAY, False),
    'cd_reports.json': ('CD', 5 * MIN, True),         # plan T938 R-H1 (15 until Dec 17)
}
SOURCES = ('SCTT', 'UEX', 'CD')
PRICE_FILE = {'SCTT': 'sctt_listings.json', 'UEX': 'uex_prices.json', 'CD': 'cd_reports.json'}
LOCK = 'fetch.lock'
LOCK_S = 5 * MIN


def parse_utc(s):
    """An ISO time (`Z`, an offset, or none = UTC; fractions allowed) as an aware UTC datetime,
    or None when it is not one."""
    if not isinstance(s, str) or not s:
        return None
    t = s.strip()
    if t.endswith('Z') or t.endswith('z'):
        t = t[:-1] + '+00:00'
    try:
        d = dt.datetime.fromisoformat(t)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d.astimezone(UTC)


def utc_iso(d):
    """`2026-12-16T03:00:00Z`, or None."""
    if d is None:
        return None
    return d.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def read(cache_dir, name):
    """(object, problem): the file's object, or None with `missing` or `unreadable: <why>`."""
    p = Path(cache_dir) / name
    if not p.is_file():
        return None, 'missing'
    try:
        obj = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        return None, f'unreadable: {type(e).__name__}'
    if not isinstance(obj, dict) or not isinstance(obj.get('_meta'), dict) or 'data' not in obj:
        return None, 'unreadable: not {"_meta", "data"}'
    return obj, None


def write_atomic(path, obj):
    """Write `obj` as JSON through a temporary file in the same folder and a rename."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)


def file_states(cache_dir, now):
    """Per cache file: {"source", "found", "problem", "fetched_utc", "age_s", "expired"}."""
    out = {}
    for name, (src, ttl, _prices) in FILES.items():
        obj, problem = read(cache_dir, name)
        fetched = parse_utc(obj['_meta'].get('fetched_utc')) if obj else None
        age = (now - fetched).total_seconds() if fetched else None
        out[name] = {'source': src, 'found': obj is not None, 'problem': problem,
                     'fetched_utc': utc_iso(fetched), 'age_s': age,
                     'expired': None if age is None else age > ttl, 'ttl_s': ttl}
    return out
