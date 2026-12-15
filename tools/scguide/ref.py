"""scguide.ref - community layers, fetched only on command (plan T854, 4.3 "Layers that are not the game's";
R-C6; stage C2): `python tools/guide.py ref fetch uex-items`.

A layer is a dated snapshot in guide/data/ref/ (git-ignored), in the shape scguide/compile.py joins:
{"_meta": {"source", "day", "kind", "by": "name", ...}, "values": {exact record name: value}}. A community
figure never enters a game table; the compile shows it on the record as a block of its own with its source
and day (R-C6), joined by the record's exact English name within one kind, never by a near match.

uex-items: UEX's item prices, every terminal's price for every item [ref: UEX API 2.0, read 2026-12-15].
  - Endpoint: GET https://api.uexcorp.space/2.0/items_prices_all, no parameters; it answered without a
    token on 2026-12-15 (24,154 rows of id, id_item, id_category, id_terminal, price_buy, price_sell,
    date_added, date_modified (Unix seconds), item_name, item_uuid, terminal_name), and `categories`
    (id, type, section, name, is_game_related, is_mining, date_added, date_modified) names each row's section.
  - Terms: UEX's API page says "You're welcome to use the UEX API in any project, open source or closed,
    free or paid." and gives a quota of 172,800 requests a day (120 a minute); it says nothing of
    republishing, and its data "comes from community reports". So the snapshot stays git-ignored, is
    fetched only on command (two requests), and the client sends a generic name, nothing about the user.
  - A price of 0 is UEX's "none" and is left out; a day is the row's date_modified, as UTC. Rows are
    untrusted: only the fields used are read, each type-checked; a row that fails is counted, not kept.
  - One file per kind, since a layer has one kind: `uex_items.ship_item.json` and `uex_items.gear.json`.
    Which UEX section is which kind is declared in SECTION_KINDS [inferred from the section names]; a
    section given to both kinds joins only where a record of that kind has that exact name. Rows of any
    other section are counted in `_meta.unmapped` and not kept.
"""
import datetime
import json
import math
from pathlib import Path

from .kb import common

UEX = 'https://api.uexcorp.space/2.0/'
USER_AGENT = 'reference-builder'                 # a generic client name, as build_reference.py sends
SECTION_KINDS = {
    'Avionics': ('ship_item',), 'Propulsion': ('ship_item',), 'Systems': ('ship_item',),
    'Vehicle Weapons': ('ship_item',), 'Liveries': ('ship_item',),
    'Armor': ('gear',), 'Clothing': ('gear',), 'Undersuits': ('gear',), 'Personal Weapons': ('gear',),
    'Decorations': ('gear',), 'Flair': ('gear',),
    'Utility': ('ship_item', 'gear'), 'Module': ('ship_item', 'gear'), 'Miscellaneous': ('ship_item', 'gear'),
    'Technology': ('ship_item', 'gear'),
}
TERMS = ("UEX API page: \"You're welcome to use the UEX API in any project, open source or closed, free or "
         "paid.\" Community reports; not republished (git-ignored).")


class RefError(Exception):
    """A fetch that gave nothing usable."""


def get_json(url):
    import urllib.request                        # imported here: nothing else in the Guide goes online
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode('utf-8'))


def _rows(doc, what):
    rows = doc.get('data') if isinstance(doc, dict) and doc.get('status') == 'ok' else None
    if not isinstance(rows, list):
        raise RefError('UEX %s: no list of rows (status %r)' % (what, (doc or {}).get('status') if isinstance(doc, dict) else None))
    return [r for r in rows if isinstance(r, dict)]


def _text(v):
    return v.strip() if isinstance(v, str) and v.strip() and len(v) < 200 else None


def _price(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0 < v < 1e10 else None


def _day(ts):
    try:
        return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def uex_items(prices_doc, categories_doc, today):
    """{file name: layer doc} from the two answers."""
    sections = {}
    for c in _rows(categories_doc, 'categories'):
        if isinstance(c.get('id'), int) and _text(c.get('section')):
            sections[c['id']] = _text(c['section'])
    values = {'ship_item': {}, 'gear': {}}
    unmapped, bad, kept = {}, 0, 0
    for r in _rows(prices_doc, 'items_prices_all'):
        name, terminal, sec = _text(r.get('item_name')), _text(r.get('terminal_name')), sections.get(r.get('id_category'))
        buy, sell, day = _price(r.get('price_buy')), _price(r.get('price_sell')), _day(r.get('date_modified'))
        if not name or not terminal or not day:
            bad += 1
            continue
        if sec not in SECTION_KINDS:
            unmapped[sec or '(no section)'] = unmapped.get(sec or '(no section)', 0) + 1
            continue
        if buy is None and sell is None:
            continue
        entry = {'terminal': terminal, 'day': day}
        if buy is not None:
            entry['buy'] = buy
        if sell is not None:
            entry['sell'] = sell
        for kind in SECTION_KINDS[sec]:
            values[kind].setdefault(name, []).append(entry)
        kept += 1
    out = {}
    for kind, vals in values.items():
        for v in vals.values():
            v.sort(key=lambda e: (e['terminal'], e['day']))
        out['uex_items.%s.json' % kind] = {
            '_meta': {'source': 'UEX', 'day': today, 'kind': kind, 'by': 'name',
                      'endpoint': UEX + 'items_prices_all', 'terms': TERMS, 'rows_kept': kept,
                      'rows_unreadable': bad, 'unmapped': dict(sorted(unmapped.items()))},
            'values': dict(sorted(vals.items()))}
    return out


LAYERS = ('uex-items',)


def cmd_fetch(args, get=None, today=None, out=print):
    """`ref fetch <layer>`: exit 0 written, 2 nothing usable (nothing written)."""
    get = get or get_json
    today = today or datetime.date.today().isoformat()
    dest = Path(args.data) / 'ref'
    try:
        prices = get(UEX + 'items_prices_all')
        cats = get(UEX + 'categories')
        files = uex_items(prices, cats, today)
    except (RefError, OSError, ValueError) as e:
        out('ref fetch %s: %s; nothing written' % (args.layer, e))
        return 2
    if not any(d['values'] for d in files.values()):
        out('ref fetch %s: no priced item in the answer; nothing written' % args.layer)
        return 2
    dest.mkdir(parents=True, exist_ok=True)
    for name, doc in files.items():
        common.write_atomic(dest / name, json.dumps(doc, ensure_ascii=False, indent=1) + '\n')
        out('wrote  %s (%d names, kind %s, day %s)' % (dest / name, len(doc['values']), doc['_meta']['kind'], today))
    m = next(iter(files.values()))['_meta']
    if m['unmapped']:
        out('not kept (no kind declared for the section): %s'
            % ', '.join('%s %d' % kv for kv in m['unmapped'].items()))
    return 0
