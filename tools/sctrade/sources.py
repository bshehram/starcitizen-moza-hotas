"""Each source's rows -> reports (plan T931 section 5.1), and the shape checks (R-F7).

A report: {"src", "place_raw", "commodity_raw", "side", "price", "qty", "level", "boxes", "ts",
"demand"} plus, for UEX, "terminal_id". `side` is the player's: `buy` = you pay, `sell` = you get.
"""
import datetime as dt

from .cache import UTC, parse_utc

QTY_MAX = 100_000          # a stock or inventory above this is a misread (T088)
LEVEL_NAMES = {1: 'empty', 2: 'very low', 3: 'low', 4: 'medium', 5: 'high', 6: 'very high', 7: 'full'}
CD_LEVELS = {'OUT OF STOCK': 1, 'VERY LOW': 2, 'LOW': 3, 'MEDIUM': 4, 'HIGH': 5, 'VERY HIGH': 6, 'MAX': 7}
SHOP_SIDE = {'SELLS': 'buy', 'BUYS': 'sell'}   # the shop's side -> the player's
CD_DROP = ('id', 'by', 'user')                 # R-P5: never cached, printed or put in --json
LISTING_KEY = ('batchId', 'location', 'commodity', 'transaction', 'timestamp', 'price', 'quantity')

# R-F7: the keys the tool reads, per cache file.
SHAPES = {
    'sctt_listings_page': (('content', 'page'), ('location', 'transaction', 'commodity', 'price', 'timestamp')),
    'uex_prices.json': (('status', 'data'), ('id_terminal', 'commodity_name', 'price_buy', 'price_sell',
                                             'date_modified')),
    'cd_reports.json': ((), ('time', 'shop', 'item', 'action', 'price')),
}


def number(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def qty_ok(q):
    q = number(q)
    return int(q) if q is not None and 0 <= q <= QTY_MAX else None


def ts_iso(d):
    return d.strftime('%Y-%m-%dT%H:%M:%SZ') if d else None


def check(kind, payload):
    """R-F7: the first missing key (as text) of an answer, or None when its shape holds.
    `kind` is a cache file name, `sctt_listings_page`, or a reference list's file name."""
    if kind == 'sctt_listings_page':
        if not isinstance(payload, dict) or not isinstance(payload.get('content'), list):
            return 'content'
        if not isinstance(payload.get('page'), dict) or 'totalPages' not in payload['page']:
            return 'page.totalPages'
        rows = payload['content']
    elif kind == 'uex_prices.json' or kind in ('uex_commodities.json', 'uex_terminals.json'):
        if not isinstance(payload, dict) or payload.get('status') != 'ok':
            return 'status'
        if not isinstance(payload.get('data'), list):
            return 'data'
        rows = payload['data']
        if kind != 'uex_prices.json':
            return _named(rows)
    elif kind == 'cd_reports.json':
        if not isinstance(payload, list):
            return '[list]'
        rows = payload
    else:
        return _named(payload)
    need = SHAPES['sctt_listings_page' if kind == 'sctt_listings_page' else kind][1]
    for r in rows:
        if not isinstance(r, dict):
            return '[row object]'
        for k in need:
            if k not in r:
                return k
    return None


def _named(rows):
    if not isinstance(rows, list) or not rows:
        return '[non-empty list]'
    for r in rows:
        if not isinstance(r, dict) or 'name' not in r:
            return 'name'
    return None


def sctt_reports(rows):
    """(reports, duplicates) from sc-trade.tools' listing rows, de-duplicated on R-F4's key."""
    out, seen, dups = [], set(), 0
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        k = tuple(r.get(x) for x in LISTING_KEY)
        if k in seen:
            dups += 1
            continue
        seen.add(k)
        side, price, ts = SHOP_SIDE.get(r.get('transaction')), number(r.get('price')), parse_utc(r.get('timestamp'))
        if not side or not price or price <= 0 or not ts:
            continue
        sat = number(r.get('saturation'))
        boxes = r.get('boxSizesInScu')
        out.append({'src': 'SCTT', 'place_raw': r.get('location') or '', 'commodity_raw': r.get('commodity') or '',
                    'side': side, 'price': price, 'qty': qty_ok(r.get('quantity')),
                    'level': None if sat is None else int(round(sat * 6)) + 1,
                    'boxes': sorted(int(b) for b in boxes if number(b)) if isinstance(boxes, list) and boxes else None,
                    'ts': ts_iso(ts), 'demand': None})
    return out, dups


def average(v):
    """UEX's average price of a row (`price_sell_avg`, `price_buy_avg`; plan T943 R-T3): a number above
    0, else None (absent, not a number, 0 or below). Its window is not stated [ref UEX]."""
    v = number(v)
    return v if v is not None and v > 0 and v == v and v != float('inf') else None


def uex_reports(rows):
    """Reports from UEX's `commodities_prices_all` rows: one per side with a price above 0. Each also
    carries the row's two averages, `price_sell_avg` and `price_buy_avg` (`average`, None when absent),
    for `market` (plan T943 R-T3); nothing else reads them."""
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        mod = number(r.get('date_modified')) or number(r.get('date_added'))
        ts = dt.datetime.fromtimestamp(mod, UTC) if mod else None
        if not ts:
            continue
        boxes = sorted({int(x) for x in str(r.get('container_sizes') or '').split(',') if x.strip().isdigit()}) or None
        avgs = {'price_sell_avg': average(r.get('price_sell_avg')), 'price_buy_avg': average(r.get('price_buy_avg'))}
        for side, pk, qk, lk in (('buy', 'price_buy', 'scu_buy', 'status_buy'),
                                 ('sell', 'price_sell', 'scu_sell_stock', 'status_sell')):
            price = number(r.get(pk))
            if not price or price <= 0:
                continue
            lv = r.get(lk)
            out.append({'src': 'UEX', 'place_raw': r.get('terminal_name') or '', 'terminal_id': r.get('id_terminal'),
                        'commodity_raw': r.get('commodity_name') or '', 'side': side, 'price': price,
                        'qty': qty_ok(r.get(qk)), 'level': lv if isinstance(lv, int) and 1 <= lv <= 7 else None,
                        'boxes': boxes, 'ts': ts_iso(ts),
                        'demand': qty_ok(r.get('scu_sell')) if side == 'sell' else None, **avgs})
    return out


def strip_cd(row):
    """R-P5: a CargoDeck row without `id`, `by` and `user`."""
    return {k: v for k, v in row.items() if k not in CD_DROP}


def cd_reports(rows):
    """Reports from SC CargoDeck's `/api/reports` rows (names dropped first, R-P5)."""
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        r = strip_cd(r)
        side, price, ms = SHOP_SIDE.get(r.get('action')), number(r.get('price')), number(r.get('time'))
        if not side or not price or price <= 0 or not ms:
            continue
        q = r.get('qty') if r.get('qty') is not None else r.get('inv')
        out.append({'src': 'CD', 'place_raw': r.get('shop') or '', 'commodity_raw': r.get('item') or '',
                    'side': side, 'price': price, 'qty': qty_ok(q), 'level': CD_LEVELS.get(r.get('status')),
                    'boxes': None, 'ts': ts_iso(dt.datetime.fromtimestamp(ms / 1000, UTC)), 'demand': None})
    return out
