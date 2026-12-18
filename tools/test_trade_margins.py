"""Tests of `trade.py margins` (plan T998 stage MG1: M-T1 to M-T10): `sctrade/margins.py`,
`render_margins.py`, the margins builder in `cargodeck.py` and `fetch.ask_margins`.

    python -B -m unittest discover -s tools -p "test_trade_margins.py"

No test opens a socket (the fetch tests reuse `test_trade_cd.Case`'s guards and its invented MCP server).
`trade_fixture/cd_mcp/margins_within.json`, `margins_out_pyro.json` and `margins_out_nyx.json` are invented
route-finder answers asked for the margin order (real names of places and commodities, invented prices,
stocks, fees and times). A case the fixture lacks is patched in memory here, so no fixture file and no
other command's pinned output moves. `expected/margins.json` and `margins.txt` are the command's output on
the fixture, byte for byte; to write them again after a deliberate change, run this file with `--write`
and read the diff.
"""
import contextlib
import datetime as dt
import io
import itertools
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import trade  # noqa: E402
from sctrade import cargodeck, fetch, game, margins, model  # noqa: E402
from sctrade.cache import parse_utc  # noqa: E402
from test_trade_cd import JSON, Case, envelope_bytes  # noqa: E402
from test_trade_fetch import NOW  # noqa: E402

FIXTURE = TOOLS / 'trade_fixture'
GAME = FIXTURE / 'game'
CD = FIXTURE / 'cd_mcp'
FILES = [CD / 'margins_within.json', CD / 'margins_out_pyro.json', CD / 'margins_out_nyx.json']
EXPECTED = FIXTURE / 'expected'
FIX_NOW = '2026-12-16T03:00:00Z'
TZ = dt.timezone(dt.timedelta(hours=-8))
PINNED = ['--system', 'stanton'] + [x for f in FILES for x in ('--cd-file', str(f))]
WITHIN = {'scu': 100, 'budget': 500_000_000, 'system': 'Pyro', 'auto_load_only': True, 'stations_only': True,
          'include_illegal': False, 'sort_by': 'margin_per_scu', 'limit': 20}
PAIR = {'scu': 100, 'budget': 500_000_000, 'from_system': 'Pyro', 'to_system': 'Stanton', 'auto_load_only': True,
        'stations_only': True, 'include_illegal': False, 'sort_by': 'margin_per_scu', 'limit': 20}
OPTS = {'system': 'Stanton', 'sort': 'scu', 'top': 3, 'auto_load': False, 'stations_only': False, 'illegal': False,
        'unconfirmed': False, 'any_stock': False}


def run(argv, offline=True, now=FIX_NOW, cache_dir=FIXTURE / 'cache'):
    out = io.StringIO()
    argv = ['margins', *argv, '--cache', str(cache_dir), '--game-dir', str(GAME), '--store', str(GAME / 'state.json'),
            '--now', now] + (['--offline'] if offline else [])
    code = trade.main(argv, tz=TZ, out=out)
    return code, out.getvalue()


def run_json(argv, **kw):
    code, text = run(argv + ['--json'], **kw)
    return code, json.loads(text)


def dataset():
    tables = game.load_paths(game.paths(str(GAME), str(GAME / 'state.json')))
    return model.load(FIXTURE / 'cache', parse_utc(FIX_NOW), 30, game=tables)


def t_of(ds, name):
    found = [k for k, t in ds.terminals.items() if t['name'] == name]
    assert len(found) == 1, name
    return found[0]


def fig(ds, terminal, commodity, side):
    return ds.figures[(t_of(ds, terminal), commodity, side)]


def cd_row(c, fs, fp, ts, tp, fsys='Stanton', tsys='Stanton', scu=100, fees=6400, illegal=False):
    return {'commodity': c, 'illegal': illegal,
            'from': {'station': fs, 'system': fsys, 'buyPriceAuec': fp, 'stockScu': 500, 'autoLoad': True,
                     'source': 'Player Scan'},
            'to': {'station': ts, 'system': tsys, 'sellPriceAuec': tp, 'demandScu': 200, 'autoLoad': True,
                   'source': 'UEX'},
            'scu': scu, 'netProfitAuec': 1, 'feesAuec': fees, 'fuelAuec': 0}


def answer(rows, state='file'):
    parsed = cargodeck.parse_inner({'patch': '4.10.3', 'updatedUtc': '2026-12-16T02:40:00.000Z', 'routes': rows})
    return cargodeck.result(state, parsed=parsed)


def built(ds, within=None, out=None, system='Stanton', **opts):
    """`margins.build` on `ds` with the given CargoDeck rows for the `within` ask and the first `out` ask."""
    asks = margins.plan_asks(system)
    for i, a in enumerate(asks):
        rows = within if i == 0 else (out if i == 1 else None)
        a['answer'] = answer(rows) if rows is not None else cargodeck.result('off', '--no-cd')
    return margins.build(ds, {**OPTS, 'system': system, **opts}, asks)


def div(result, key):
    return next(d for d in result['divisions'] if d['key'] == key)


def trades(d):
    return [(r['commodity'], r['buy']['terminal'], r['sell']['terminal']) for r in d['rows']]


class Pinned(unittest.TestCase):
    """M-T10: the output on the fixture, byte for byte; M-T8's shape; M-T9's text."""

    def test_json(self):
        code, text = run(PINNED + ['--json'])
        self.assertEqual(code, 0)
        self.assertEqual(text, (EXPECTED / 'margins.json').read_text(encoding='utf-8'))
        doc = json.loads(text)
        self.assertEqual(list(doc), ['command', 'generated_utc', 'system', 'options', 'divisions', 'sources',
                                     'warnings'])
        self.assertEqual([d['key'] for d in doc['divisions']], ['within', 'out'])
        out = div(doc, 'out')
        self.assertEqual((out['from'], out['to']), (['Stanton'], ['Pyro']))
        row = div(doc, 'within')['rows'][0]
        self.assertEqual(list(row), ['commodity', 'margin', 'margin_pct', 'buy', 'sell', 'jumps', 'via', 'flags',
                                     'more_buyers', 'cd'])
        for k in ('terminal', 'place', 'body', 'system', 'demand', 'price', 'qty', 'ts_utc', 'age_h', 'age_mark',
                  'src', 'flags', 'others', 'origins', 'stock'):
            self.assertIn(k, row['buy'])
            self.assertIn(k, row['sell'])

    def test_text(self):
        code, text = run(PINNED)
        self.assertEqual(code, 0)
        self.assertEqual(text, (EXPECTED / 'margins.txt').read_text(encoding='utf-8'))
        self.assertIn('CD #4 agrees', text)
        self.assertIn('CD #10 differs', text)
        self.assertIn('Pyro Gateway', text)
        self.assertIn("CargoDeck's estimate: about 65 a SCU for both ends", text)
        self.assertIn('CargoDeck ranks higher: #2 Gold, Lorville > Area18, +2,200 (unconfirmed)', text)

    def test_no_not_ranked_on_the_fixture(self):
        _c, doc = run_json(PINNED)
        whys = [a['why'] for d in doc['divisions'] for a in d['cargodeck']['above']]
        self.assertEqual(sorted(set(whys)), ['illegal', 'unconfirmed', 'unknown'])
        self.assertNotIn('not ranked', whys)


class Legs(unittest.TestCase):
    """M-T2: each filter, each leg counted once under the first that applies; M-T3: the grouping and order."""

    def test_counts_on_the_fixture(self):
        r = built(dataset())
        w = div(r, 'within')
        self.assertEqual(w['left_out'], {'illegal': 1, 'unknown_legality': 0, 'unconfirmed': 9, 'no_stock': 0,
                                         'manual_load': 0, 'not_station': 0})
        self.assertEqual(w['totals'], {'trades': 3, 'legs': 3})
        self.assertEqual(trades(w)[0], ('Laranite (Raw)', 'ArcCorp Mining Area 045', 'Area18 / TDD'))

    def test_each_filter(self):
        ds = dataset()
        fig(ds, 'Port Tressler', 'laraniteore', 'buy')['level'] = 1          # empty: no_stock
        r = built(ds)
        w = div(r, 'within')
        self.assertEqual(w['left_out']['no_stock'], 1)
        self.assertNotIn(('Laranite (Raw)', 'Port Tressler', 'Area18 / TDD'), trades(w))
        r = built(ds, any_stock=True)
        row = next(x for x in div(r, 'within')['rows'] if x['buy']['terminal'] == 'Port Tressler')
        self.assertIn('stock empty', row['flags'])
        ds = dataset()
        r = built(ds, auto_load=True)
        self.assertEqual(div(r, 'within')['left_out']['manual_load'], 3)
        self.assertEqual(div(r, 'out')['left_out']['manual_load'], 1)       # ArcCorp Mining Area 045
        self.assertEqual(trades(div(r, 'out')), [('Laranite (Raw)', 'Port Tressler', 'Checkmate')])
        r = built(ds, stations_only=True)
        self.assertEqual(div(r, 'out')['left_out']['not_station'], 1)
        r = built(ds, illegal=True)
        self.assertEqual(trades(div(r, 'within'))[0], ('Widow', 'Port Tressler', 'Area18 / TDD'))
        self.assertIn('illegal', div(r, 'within')['rows'][0]['flags'])
        ds.commodities['stims']['illegal'] = None
        r = built(ds)
        self.assertEqual(div(r, 'within')['left_out']['unknown_legality'], 1)
        r = built(ds, unconfirmed=True, illegal=True, top=10)
        self.assertEqual(div(r, 'within')['left_out'], {**dict.fromkeys(margins.LEFT_KEYS, 0), 'no_stock': 4})
        legs = {x['commodity']: x['flags'] for x in div(r, 'within')['rows']}
        self.assertIn('legality ?', legs['Stims'])

    def test_first_reason_only(self):
        ds = dataset()       # Lorville's Gold is unconfirmed, empty and stock 0: one count, under unconfirmed
        r = built(ds, system='Stanton')
        g = fig(ds, 'Lorville', 'gold', 'buy')
        self.assertTrue(g['qty'] == 0 and g['level'] == 1 and 'unconfirmed' in g['flags'])
        self.assertEqual(div(r, 'within')['left_out']['no_stock'], 0)

    def test_one_row_a_trade_and_ties(self):
        ds = dataset()
        e = fig(ds, 'Everus Harbor', 'laraniteore', 'sell')
        e.update({'flags': [], 'level': 3, 'price': 3200.0})              # a second buyer at the same price
        r = built(ds)
        w = div(r, 'within')
        first = w['rows'][0]
        self.assertEqual((first['sell']['terminal'], first['more_buyers']), ('Area18 / TDD', 1))   # name A to Z
        self.assertEqual(w['totals'], {'trades': 3, 'legs': 5})
        fig(ds, 'Port Tressler', 'laraniteore', 'buy')['price'] = 2350.0    # two trades, one margin
        fig(ds, 'Lorville', 'stims', 'sell')['price'] = 1120.0             # a third, another commodity
        w = div(built(ds), 'within')
        self.assertEqual([(c, b) for c, b, _s in trades(w)],
                         [('Laranite (Raw)', 'ArcCorp Mining Area 045'), ('Laranite (Raw)', 'Port Tressler'),
                          ('Stims', 'Area18 / TDD')])
        self.assertEqual({x['margin'] for x in w['rows']}, {850.0})
        ds.terminals[t_of(ds, 'Port Tressler')]['name'] = 'AAA Invented Terminal'      # names, not keys, order
        w = div(built(ds), 'within')
        self.assertEqual([b for _c, b, _s in trades(w)][:2], ['AAA Invented Terminal', 'ArcCorp Mining Area 045'])

    def test_best_leg_is_the_highest(self):
        w = div(built(dataset(), unconfirmed=True), 'within')
        row = next(x for x in w['rows'] if x['buy']['terminal'] == 'ArcCorp Mining Area 045')
        self.assertEqual((row['sell']['terminal'], row['more_buyers']), ('Lorville', 1))

    def test_no_leg_inside_one_place(self):
        ds = dataset()
        io = t_of(ds, 'Area18 / IO Tower')
        ds.figures[(io, 'stims', 'sell')] = dict(fig(ds, 'Lorville', 'stims', 'sell'), price=999.0)
        w = div(built(ds), 'within')
        row = next(x for x in w['rows'] if x['commodity'] == 'Stims')
        self.assertEqual((row['sell']['terminal'], row['more_buyers']), ('Lorville', 0))

    def test_the_two_sorts(self):
        ds = dataset()
        fig(ds, 'Lorville', 'stims', 'sell')['price'] = 540.0
        by_scu = [c for c, _b, _s in trades(div(built(ds), 'within'))]
        by_pct = [c for c, _b, _s in trades(div(built(ds, sort='pct'), 'within'))]
        self.assertEqual(by_scu, ['Laranite (Raw)', 'Laranite (Raw)', 'Stims'])
        self.assertEqual(by_pct, ['Stims', 'Laranite (Raw)', 'Laranite (Raw)'])
        self.assertEqual(div(built(ds, sort='pct'), 'within')['rows'][0]['margin_pct'], 100.0)

    def test_top_cuts_after_counting(self):
        w = div(built(dataset(), top=1), 'within')
        self.assertEqual((len(w['rows']), w['totals']['trades']), (1, 3))


class FixRoundT1016(unittest.TestCase):
    """Review T1016, finding 2: five rules of M-T2, M-T3 and M-T6 the code kept and no test pinned (its
    mutations M2, M10, M12, M14 and M22). Each case is patched in memory; the fixture files do not move."""

    def test_m10_stock_0_alone_is_no_stock(self):
        """M-T2: a buy figure with `qty` 0 and nothing else wrong (a level of stock, confirmed) is `no_stock`."""
        ds = dataset()
        base = div(built(ds), 'within')['left_out']
        pt = fig(ds, 'Port Tressler', 'laraniteore', 'buy')
        self.assertTrue(pt['level'] not in (1, 7) and 'unconfirmed' not in pt['flags'] and pt['qty'] > 0)
        pt['qty'] = 0
        w = div(built(ds), 'within')
        self.assertEqual(w['left_out'], {**base, 'no_stock': base['no_stock'] + 1})
        self.assertNotIn('Port Tressler', [b for _c, b, _s in trades(w)])
        rows = div(built(ds, any_stock=True), 'within')['rows']
        row = next(x for x in rows if x['buy']['terminal'] == 'Port Tressler')
        self.assertIn('stock 0?', row['flags'])

    def test_m12_stations_only_at_the_sell_end(self):
        """M-T2: `--stations-only` drops a leg whose sell end is an outpost, the buy end a station."""
        ds = dataset()
        outpost = t_of(ds, 'ArcCorp Mining Area 045')
        tdd = fig(ds, 'Area18 / TDD', 'laraniteore', 'sell')
        ds.figures[(outpost, 'laraniteore', 'sell')] = dict(tdd, price=tdd['price'] + 100)   # pays more than TDD
        row = next(x for x in div(built(ds), 'within')['rows'] if x['buy']['terminal'] == 'Port Tressler')
        self.assertEqual(row['sell']['terminal'], 'ArcCorp Mining Area 045')     # kept without the option
        base = div(built(dataset(), stations_only=True), 'within')['left_out']
        w = div(built(ds, stations_only=True), 'within')
        self.assertEqual(w['left_out'], {**base, 'not_station': base['not_station'] + 1})
        row = next(x for x in w['rows'] if x['buy']['terminal'] == 'Port Tressler')
        self.assertEqual((row['sell']['terminal'], row['more_buyers']), ('Area18 / TDD', 0))

    def test_m2_the_tie_is_broken_by_name_not_key(self):
        """M-T3: equal figures, the best leg is the sell terminal whose name comes first, A to Z, though its key
        comes second."""
        ds = dataset()
        e = t_of(ds, 'Everus Harbor')
        fig(ds, 'Everus Harbor', 'laraniteore', 'sell').update(
            {'flags': [], 'level': 3, 'price': fig(ds, 'Area18 / TDD', 'laraniteore', 'sell')['price']})
        ds.terminals[e]['name'] = 'AAA Invented Buyer'
        self.assertLess(t_of(ds, 'Area18 / TDD'), e)                             # by key TDD would come first
        first = div(built(ds), 'within')['rows'][0]
        self.assertEqual((first['buy']['terminal'], first['sell']['terminal'], first['more_buyers']),
                         ('ArcCorp Mining Area 045', 'AAA Invented Buyer', 1))

    def test_m14_illegal_comes_before_unconfirmed(self):
        """M-T2: a leg both illegal (or of unknown legality) and unconfirmed is counted once, under the legality."""
        ds = dataset()
        base = div(built(ds), 'within')['left_out']
        self.assertGreater(base['illegal'], 0)
        fig(ds, 'Area18 / TDD', 'widow', 'sell')['flags'] = ['unconfirmed']     # the illegal leg, now unconfirmed
        self.assertEqual(div(built(ds), 'within')['left_out'], base)
        ds = dataset()
        ds.commodities['stims']['illegal'] = None
        base = div(built(ds), 'within')['left_out']
        self.assertEqual(base['unknown_legality'], 1)
        fig(ds, 'Lorville', 'stims', 'sell')['flags'] = ['unconfirmed']
        self.assertEqual(div(built(ds), 'within')['left_out'], base)

    def test_m22_above_under_pct_compares_the_percent(self):
        """M-T6 under `--sort pct`: a CargoDeck row is above the last shown row by its percent margin, not by
        its aUEC margin."""
        ds = dataset()
        shown = div(built(ds, sort='pct'), 'within')['rows']
        last = shown[-1]
        self.assertEqual(len(shown), 3)
        low_pct = cd_row('Agricium', 'Baijini Point', 1900, 'Port Tressler', 2000)     # 100 a SCU, 5.3 %
        high_pct = cd_row('Agricium', 'Nowhere 1', 1900, 'Port Tressler', 2750)        # 850 a SCU, 44.7 %
        self.assertTrue(100 > last['margin_pct'] > 100 / 1900 * 100)
        self.assertGreater(850 / 1900 * 100, last['margin_pct'])
        above = div(built(ds, within=[low_pct, high_pct], sort='pct'), 'within')['cargodeck']['above']
        self.assertEqual([(a['buy'], a['why']) for a in above], [('Nowhere 1', 'unknown')])
        tiny = cd_row('Agricium', 'Nowhere 2', 20, 'Port Tressler', 40)                # 20 a SCU, 100 %
        self.assertLess(20, last['margin_pct'])
        above = div(built(ds, within=[tiny], sort='pct'), 'within')['cargodeck']['above']
        self.assertEqual([a['buy'] for a in above], ['Nowhere 2'])


class Divisions(unittest.TestCase):
    """M-T7: the two divisions and anywhere mode; `via` and `jumps`."""

    def test_anywhere(self):
        r = built(dataset(), system=None)
        self.assertIsNone(r['system'])
        w, o = div(r, 'within'), div(r, 'out')
        self.assertEqual((w['from'], w['to']), (['Pyro', 'Stanton'], ['Pyro', 'Stanton']))
        self.assertEqual(len(w['rows']), 3)
        self.assertEqual([x['sell']['terminal'] for x in o['rows']], ['Checkmate', 'Checkmate'])
        self.assertTrue(all(x['buy']['system'] != x['sell']['system'] for x in o['rows']))
        self.assertTrue(all(x['buy']['system'] == x['sell']['system'] for x in w['rows']))

    def test_anywhere_splits_the_one_ask(self):
        within = json.loads(FILES[0].read_text(encoding='utf-8'))['routes']
        out = json.loads(FILES[1].read_text(encoding='utf-8'))['routes']
        asks = margins.plan_asks(None)
        self.assertEqual(len(asks), 1)
        asks[0]['answer'] = answer(within + out)
        r = margins.build(dataset(), {**OPTS, 'system': None}, asks)
        self.assertEqual([x['cd']['rank'] for x in div(r, 'out')['rows']], [11, 12])
        self.assertNotIn('Hydrogen', [a['commodity'] for a in div(r, 'within')['cargodeck']['above']])
        self.assertIn('Hydrogen', [a['commodity'] for a in div(r, 'out')['cargodeck']['above']])

    def test_via(self):
        gw = {'a': {'b': 1}, 'b': {'a': 1, 'c': 1}, 'c': {'b': 1}, 'd': {}}
        names = {('a', 'b'): 'B Gateway', ('b', 'a'): 'A Gateway', ('b', 'c'): 'C Gateway', ('c', 'b'): 'B Gateway'}
        ds = None
        self.assertEqual(margins.via_of(ds, 'A', 'A', gw, names), ([], 0))
        self.assertEqual(margins.via_of(ds, 'A', 'B', gw, names), (['B Gateway'], 1))
        self.assertEqual(margins.via_of(ds, 'A', 'C', gw, names), (['B Gateway', 'C Gateway'], 2))
        self.assertEqual(margins.via_of(ds, 'A', 'D', gw, names), (None, None))
        row = div(built(dataset()), 'out')['rows'][0]
        self.assertEqual((row['via'], row['jumps']), (['Pyro Gateway'], 1))
        row = div(built(dataset()), 'within')['rows'][0]
        self.assertEqual((row['via'], row['jumps']), ([], 0))


class CargoDeckBeside(unittest.TestCase):
    """M-T5 (`cd`) and M-T6 (`above`, every `why`)."""

    def test_cd_matched_agreeing_differing_null(self):
        _c, doc = run_json(PINNED)
        cds = [x['cd'] for x in div(doc, 'within')['rows']]
        self.assertEqual(cds, [{'rank': 4, 'agrees': True, 'fee_per_scu': 64},
                               {'rank': 6, 'agrees': True, 'fee_per_scu': 60},
                               {'rank': 10, 'agrees': False, 'fee_per_scu': None}])
        _c, doc = run_json(['--system', 'stanton', '--no-cd'])
        self.assertEqual({x['cd'] is None for d in doc['divisions'] for x in d['rows']}, {True})
        self.assertEqual({d['cargodeck']['state'] for d in doc['divisions']}, {'not asked'})

    def test_lowest_rank_wins(self):
        rows = [cd_row('Laranite (Raw)', 'Port Tressler', 2400, 'Area18', 3200, fees=3000),
                cd_row('Laranite (Raw)', 'Port Tressler', 2400, 'Area18', 3200, fees=9000)]
        w = div(built(dataset(), within=rows), 'within')
        pt = next(x for x in w['rows'] if x['buy']['terminal'] == 'Port Tressler')
        self.assertEqual(pt['cd'], {'rank': 1, 'agrees': True, 'fee_per_scu': 30})

    def test_exclusions(self):
        shown_leg = cd_row('Laranite (Raw)', 'ArcCorp Mining Area 045', 2350, 'Area18', 3200)
        other_buyer = cd_row('Laranite (Raw)', 'ArcCorp Mining Area 045', 2350, 'Everus Harbor', 3150)
        pays_more = cd_row('Laranite (Raw)', 'ArcCorp Mining Area 045', 2350, 'Everus Harbor', 3300)
        w = div(built(dataset(), within=[shown_leg, other_buyer]), 'within')
        self.assertEqual(w['cargodeck']['above'], [])
        higher_within_2pct = cd_row('Laranite (Raw)', 'ArcCorp Mining Area 045', 2350, 'Area18', 3250)
        w = div(built(dataset(), within=[higher_within_2pct]), 'within')    # the shown leg itself
        self.assertEqual(w['cargodeck']['above'], [])
        same_price = cd_row('Laranite (Raw)', 'ArcCorp Mining Area 045', 2350, 'Everus Harbor', 3200)
        w = div(built(dataset(), within=[same_price]), 'within')     # pays no more: the same price
        self.assertEqual(w['cargodeck']['above'], [])
        w = div(built(dataset(), within=[shown_leg, pays_more]), 'within')
        self.assertEqual([(a['sell'], a['why']) for a in w['cargodeck']['above']], [('Everus Harbor', 'differs')])

    def test_only_above_the_last_shown_row(self):
        low = cd_row('Stims', 'Area18', 270, 'Lorville', 330)          # 60, below the third row's 70
        unknown = cd_row('Agricium', 'Baijini Point', 1900, 'Port Tressler', 2750)
        w = div(built(dataset(), within=[low, unknown]), 'within')
        self.assertEqual([a['commodity'] for a in w['cargodeck']['above']], ['Agricium'])
        level = cd_row('Agricium', 'Baijini Point', 1900, 'Port Tressler', 1970)   # 70: not above the 70
        self.assertEqual(div(built(dataset(), within=[level]), 'within')['cargodeck']['above'], [])
        w = div(built(dataset(), within=[low, unknown], top=5), 'within')     # fewer than top shown: all
        self.assertEqual(len(w['cargodeck']['above']), 1)                    # the stims leg is shown
        low2 = cd_row('Medical Supplies', 'Seraphim Station', 1550, 'Everus Harbor', 2000)
        w = div(built(dataset(), within=[low2], top=5), 'within')
        self.assertEqual([a['why'] for a in w['cargodeck']['above']], ['unconfirmed'])

    def test_at_most_five(self):
        rows = [cd_row('Agricium', f'Nowhere {i}', 1000, 'Port Tressler', 2000 + i) for i in range(7)]
        cd = div(built(dataset(), within=rows), 'within')['cargodeck']
        self.assertEqual((len(cd['above']), cd['above_more']), (5, 2))
        self.assertEqual([a['margin'] for a in cd['above']], [1006, 1005, 1004, 1003, 1002])

    def why(self, ds, row, **opts):
        above = div(built(ds, within=[row], **opts), 'within')['cargodeck']['above']
        self.assertEqual(len(above), 1, above)
        return above[0]['why'], above[0]['detail']

    def test_every_why(self):
        ds = dataset()
        self.assertEqual(self.why(ds, cd_row('Agricium', 'Baijini Point', 1900, 'Port Tressler', 2750))[0],
                         'unknown')
        self.assertEqual(self.why(ds, cd_row('Laranite (Raw)', 'Port Tressler', 2400, 'Area18', 3500), top=1)[0],
                         'differs')
        self.assertEqual(self.why(ds, cd_row('Gold', 'Lorville', 4800, 'Area18', 7000))[0], 'unconfirmed')
        ds = dataset()
        fig(ds, 'Port Tressler', 'laraniteore', 'buy')['level'] = 1
        self.assertEqual(self.why(ds, cd_row('Laranite (Raw)', 'Port Tressler', 2400, 'Area18', 3200))[0],
                         'no stock')
        ds = dataset()
        self.assertEqual(self.why(ds, cd_row('Laranite (Raw)', 'ArcCorp Mining Area 045', 2350, 'Area18', 3200),
                                  stations_only=True)[0], 'not station')
        self.assertEqual(self.why(ds, cd_row('Laranite (Raw)', 'Port Tressler', 2400, 'Area18', 3200),
                                  auto_load=True)[0], 'manual load')
        self.assertEqual(self.why(ds, cd_row('Widow', 'Port Tressler', 2800, 'Area18', 6000))[0], 'illegal')
        ds.commodities['stims']['illegal'] = None
        self.assertEqual(self.why(ds, cd_row('Stims', 'Area18', 270, 'Lorville', 340), top=5)[0], 'legality ?')
        ds = dataset()
        fig(ds, 'Area18 / TDD', 'laraniteore', 'sell')['price'] = 2390.0
        self.assertEqual(self.why(ds, cd_row('Laranite (Raw)', 'Port Tressler', 2400, 'Area18', 2420), top=5)[0],
                         'no margin')
        ds = dataset()        # within 2 % at each end, a margin above the shown one's: ours ranks it second
        self.assertEqual(self.why(ds, cd_row('Laranite (Raw)', 'Port Tressler', 2380, 'Area18', 3240), top=1),
                         ('not ranked', 'ours #2'))

    def test_one_a_leg(self):
        rows = [cd_row('Agricium', 'Baijini Point', 1900, 'Port Tressler', 2750),
                cd_row('Agricium', 'Baijini Point', 1900, 'Port Tressler', 2950)]
        above = div(built(dataset(), within=rows), 'within')['cargodeck']['above']
        self.assertEqual([a['rank'] for a in above], [1])

    def test_states(self):
        st = margins.division_state
        self.assertEqual(st([{'state': 'ok'}, {'state': 'cached'}]), 'ok')
        self.assertEqual(st([{'state': 'ok'}, {'state': 'failed'}]), 'partial')
        self.assertEqual(st([{'state': 'ok'}, {'state': 'skipped'}]), 'partial')
        self.assertEqual(st([{'state': 'failed'}]), 'failed')
        self.assertEqual(st([{'state': 'off'}]), 'not asked')
        self.assertEqual(st([{'state': 'skipped'}, {'state': 'not asked'}]), 'not asked')
        self.assertEqual(st([]), 'not asked')


class Body(unittest.TestCase):
    """M-T4 and P2: the margins body, held to exactly its keys and values; `check_args` not widened."""

    def test_pinned(self):
        self.assertEqual(cargodeck.margin_body(WITHIN),
                         b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"find_trade_routes",'
                         b'"arguments":{"scu":100,"budget":500000000,"system":"Pyro","auto_load_only":true,'
                         b'"stations_only":true,"include_illegal":false,"sort_by":"margin_per_scu","limit":20}}}')
        self.assertEqual(json.loads(cargodeck.margin_body(PAIR))['params']['arguments'], PAIR)
        self.assertEqual(list(json.loads(cargodeck.margin_body(dict(reversed(list(PAIR.items())))))['params']
                              ['arguments']), list(PAIR))
        for args in (WITHIN, PAIR):
            body = cargodeck.margin_body(args)
            self.assertTrue(cargodeck.is_request_body(body))
            self.assertEqual(cargodeck.body_for(args), body)

    def test_every_option(self):
        wheres = [{'system': s} for s in cargodeck.SYSTEMS] + \
                 [{'from_system': a, 'to_system': b} for a in cargodeck.SYSTEMS[1:] for b in cargodeck.SYSTEMS[1:]
                  if a != b]
        n = 0
        for sort, al, so, il in itertools.product(('scu', 'pct'), (False, True), (False, True), (False, True)):
            for w in wheres:
                pair = (w['from_system'], w['to_system']) if 'from_system' in w else None
                got = cargodeck.margin_args(sort, al, so, il, system=w.get('system'), pair=pair)
                body = json.loads(cargodeck.margin_body(got))
                a = body['params']['arguments']
                self.assertEqual(body['params']['name'], 'find_trade_routes')
                self.assertEqual(list(a), ['scu', 'budget', *w, 'auto_load_only', 'stations_only', 'include_illegal',
                                           'sort_by', 'limit'])
                self.assertEqual((a['scu'], a['budget'], a['limit']), (100, cargodeck.NO_BUDGET, 20))
                self.assertEqual(a['sort_by'], {'scu': 'margin_per_scu', 'pct': 'roi'}[sort])
                self.assertNotIn('ship', a)
                n += 1
        self.assertEqual(n, 16 * 10)

    def test_refused(self):
        bad = [{**PAIR, 'to_system': 'Pyro'}, {**WITHIN, 'system': 'pyro'}, {**PAIR, 'from_system': 'All'},
               {**WITHIN, 'limit': 20.0}, {**WITHIN, 'limit': 19}, {**WITHIN, 'scu': 64}, {**WITHIN, 'scu': 100.0},
               {**WITHIN, 'budget': 2_000_000}, {**WITHIN, 'budget': True}, {**WITHIN, 'ship': 'Golem OX'},
               {**WITHIN, 'thirteenth': 1}, {**WITHIN, 'from_system': 'Pyro'}, {**WITHIN, 'sort_by': 'profit_per_hour'},
               {**WITHIN, 'sort_by': 'MARGIN_PER_SCU'}, {**WITHIN, 'auto_load_only': 1}, {**WITHIN, 'system': None},
               {k: v for k, v in WITHIN.items() if k != 'limit'}, {**PAIR, 'system': 'Pyro'}, [WITHIN],
               {**WITHIN, 'from_station': 'Checkmate'}]
        for args in bad:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    cargodeck.margin_body(args)
        with self.assertRaises(ValueError):            # routes' check is not widened
            cargodeck.request_body({**WITHIN, 'sort_by': 'profit_per_hour', 'system': 'All'} | {'scu': 64}
                                   | {'from_system': 'Pyro'})
        with self.assertRaises(ValueError):
            cargodeck.check_args({'scu': 64, 'budget': 1, 'system': 'All', 'auto_load_only': True,
                                  'stations_only': True, 'include_illegal': False, 'sort_by': 'margin_per_scu',
                                  'limit': 20})


class Asks(Case):
    """M-T4 and P3: the POSTs, the 5-minute rule, the cache, nothing with `--offline` or `--no-cd`."""

    def ask(self, args=None, now=NOW, **kw):
        return fetch.ask_margins(self.dir, now, WITHIN if args is None else args, opener=self.mcp,
                                 sleep=self.time.sleep, clock=self.time.clock, log=self.logged.append, **kw)

    def inner(self):
        return json.loads(FILES[0].read_text(encoding='utf-8'))

    def test_one_post_then_kept_for_five_minutes(self):
        self.mcp.answers = [(200, dict(JSON), envelope_bytes(self.inner()))] * 3
        a = self.ask()
        self.assertEqual((a['state'], len(self.mcp.calls)), ('ok', 1))
        self.assertEqual(self.mcp.calls[0]['body']['params'], {'name': 'find_trade_routes', 'arguments': WITHIN})
        b = self.ask(now=NOW + dt.timedelta(minutes=4, seconds=50))
        self.assertEqual((b['state'], len(self.mcp.calls)), ('cached', 1))
        self.assertEqual(b['routes'], a['routes'])
        c = self.ask(now=NOW + dt.timedelta(minutes=5, seconds=10))
        self.assertEqual((c['state'], len(self.mcp.calls)), ('ok', 2))
        self.assertEqual([e['args'] for e in self.entries()], [WITHIN])
        self.assertEqual(self.ask(offline=True, now=NOW + dt.timedelta(hours=5))['state'], 'cached')
        self.assertEqual(len(self.mcp.calls), 2)

    def test_two_posts_at_most_and_none_after_429(self):
        for answers, state, posts in (([(503, {}, b''), (503, {}, b'')], 'failed', 2),
                                      ([OSError('invented'), (200, dict(JSON), envelope_bytes(self.inner()))], 'ok', 2),
                                      ([(429, {'retry-after': '1'}, b'')], 'failed', 1)):
            with self.subTest(answers=answers):
                self.mcp.calls.clear()
                self.mcp.answers = list(answers)
                got = self.ask(args={**WITHIN, 'stations_only': not WITHIN['stations_only']} if state == 'ok'
                               else WITHIN, now=NOW + dt.timedelta(hours=len(answers)))
                self.assertEqual((got['state'], len(self.mcp.calls)), (state, posts))

    def test_offline_sends_nothing(self):
        got = self.ask(offline=True)
        self.assertEqual((got['state'], got['reason'], len(self.mcp.calls)), ('skipped', 'offline, nothing cached', 0))

    def test_a_routes_write_keeps_the_margins_entry(self):
        self.mcp.answers = [(200, dict(JSON), envelope_bytes(self.inner()))]
        self.ask()
        routes_inner = json.loads((CD / 'routes_check.json').read_text(encoding='utf-8'))
        self.mcp.answers = [(200, dict(JSON), json.dumps(routes_inner).encode())]
        fetch.ask_cargodeck(self.dir, NOW, {'ship': 'Golem OX', 'budget': 2000000, 'system': 'All',
                                            'auto_load_only': True, 'stations_only': False, 'include_illegal': False,
                                            'sort_by': 'profit_per_hour', 'limit': 20}, opener=self.mcp,
                            sleep=self.time.sleep, clock=self.time.clock, log=self.logged.append)
        self.assertEqual(len(self.entries()), 2)
        faults = []
        self.assertEqual(len(fetch.cd_entries(self.dir, faults)), 2)
        self.assertEqual(faults, [])

    def test_bad_args_send_nothing(self):
        with self.assertRaises(ValueError):
            self.ask(args={**WITHIN, 'budget': 1})
        self.assertEqual(len(self.mcp.calls), 0)


class Wiring(unittest.TestCase):
    """M-T1, M-T4, M-T9: the asks a run makes, and the exit codes."""

    def record(self, argv, offline=False):
        seen = []

        def fake(cache_dir, now, args, *, offline=False, **kw):
            seen.append((dict(args), offline))
            return cargodeck.result('cached' if offline else 'ok', args=args,
                                    parsed={'patch': 'x', 'updated_utc': 'y', 'routes': []})
        with mock.patch.object(fetch, 'ask_margins', fake), \
                mock.patch.object(fetch, 'ensure_fresh', side_effect=AssertionError('fetched')):
            code, _t = run(argv, offline=True)
        return code, seen

    def test_asks_in_order(self):
        code, seen = self.record(['--system', 'PYRO', '--auto-load', '--sort', 'pct'])
        self.assertEqual(code, 0)
        where = [{k: a[k] for k in ('system', 'from_system', 'to_system') if k in a} for a, _o in seen]
        self.assertEqual(where, [{'system': 'Pyro'}, {'from_system': 'Pyro', 'to_system': 'Stanton'},
                                 {'from_system': 'Pyro', 'to_system': 'Nyx'}])
        self.assertTrue(all(a['sort_by'] == 'roi' and a['auto_load_only'] and o for a, o in seen))
        _c, seen = self.record([])
        self.assertEqual([a['system'] for a, _o in seen], ['All'])

    def test_no_cd_and_cd_file_ask_nothing(self):
        for argv in (['--no-cd'], ['--system', 'stanton', '--cd-file', str(FILES[0])]):
            with self.subTest(argv=argv):
                _code, seen = self.record(argv)
                self.assertEqual(seen, [])
        _c, doc = run_json(['--system', 'stanton', '--cd-file', str(FILES[0])])
        asks = [a['state'] for d in doc['divisions'] for a in d['cargodeck']['asks']]
        self.assertEqual(asks, ['file', 'not asked', 'not asked'])
        self.assertEqual(div(doc, 'out')['cargodeck']['state'], 'not asked')

    def test_exit_codes(self):
        self.assertEqual(run(['--system', 'Hurston', '--no-cd']), (2, 'unknown system Hurston\n'))
        self.assertEqual(run(['--top', '0', '--no-cd'])[0], 2)
        self.assertEqual(run(PINNED + ['--cd-file', str(FILES[0])])[0], 2)
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(run(['--no-cd'], cache_dir=Path(empty))[0], 3)
        code, text = run(['--system', 'stanton', '--cd-file', str(CD / 'no_such_file.json')])
        self.assertEqual(code, 4)
        self.assertTrue(text.startswith('WARNING: CargoDeck did not answer for In Stanton (file: '
                                        'FileNotFoundError); that list is not cross-checked\n'), text[:200])
        self.assertIn('In Stanton:', text)


def write_expected():
    for name, argv in (('margins.json', PINNED + ['--json']), ('margins.txt', PINNED)):
        code, text = run(argv)
        assert code == 0, (name, code)
        (EXPECTED / name).write_text(text, encoding='utf-8', newline='\n')
        print('wrote', EXPECTED / name)


if __name__ == '__main__':
    if '--write' in sys.argv:
        with contextlib.redirect_stderr(io.StringIO()):
            write_expected()
    else:
        unittest.main()
