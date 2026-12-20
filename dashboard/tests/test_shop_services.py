"""What a place sells and offers (T1072): shops.json's `services`, the shops' `sells` / `where` / `uex`,
the stock built from a UEX snapshot, and the reference reader's three lookups.

The stock, its goods and its prices here are invented: UEX's data stays out of the repo (PRICES_WHY in
build_reference.py). The committed shops.json is checked as it is, with no game file read."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REF = HERE.parent / 'reference'
for p in (HERE.parent, REF, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import build_reference as br  # noqa: E402
import scdash_testlib as lib  # noqa: E402,F401  (the browser tripwire)
from scdash.refdata import RefData  # noqa: E402

NYX_STATIONS = ('alpha', 'delta', 'theta', 'lambda')


def load(name):
    return json.loads((REF / name).read_text(encoding='utf-8'))


class CommittedTable(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        doc = load('shops.json')
        cls.doc, cls.shops, cls.services = doc, doc['shops'], doc['services']

    def test_every_levski_shop_has_a_kind_and_a_place_in_levski(self):
        here = self.services['levski']['shops']
        self.assertGreater(len(here), 25)
        for code in here:
            s = self.shops[code]
            with self.subTest(shop=code):
                self.assertNotEqual(s['kind'], 'other')
                self.assertNotRegex(s['name'], r'\b(XS|Stall|Levski)\b')
                if s['kind'] != 'landing services':
                    self.assertTrue((s.get('where') or {}).get('levski'), 'where in Levski')
                    self.assertTrue(s.get('sells'))

    def test_a_label_takes_its_numbered_shops_kind(self):
        for code in ('SCShop_Cordrys_Levski', 'SCShop_ConscientiousObjects_Levski'):
            self.assertEqual((self.shops[code]['kind'], self.shops[code]['inventory']), ('item shop', 'ITEM'), code)
        self.assertEqual(self.shops['SCShop_Levski_Dealership_Teachs']['kind'], 'ship dealer')

    def test_services_agree_with_the_star_map_and_the_shops(self):
        for pid, e in self.services.items():
            with self.subTest(place=pid):
                self.assertTrue(e['name'] and e['system'])
                for code in e['shops']:
                    self.assertIn(pid, self.shops[code]['places'])
                for n in e.get('notes') or []:
                    self.assertIn(n['src'], ('game', 'ref', 'seen', 'user'))
                    self.assertEqual('source' in n, n['src'] == 'ref')
        self.assertEqual(self.services['levski']['hangar'], 'XL')
        self.assertIn('Hospital', self.services['levski']['amenities'])
        for s in NYX_STATIONS:
            self.assertIn('Clinic', self.services['people-s-service-station-' + s]['amenities'])

    def test_nyx_one_sells_nothing(self):
        """Its whole ground was read for shops. The day a patch puts one there, this fails and the note goes."""
        tiles = self.doc['_meta']['ground_tiles']
        self.assertGreater(tiles['containers'], 500)
        self.assertEqual(tiles['shops'], [])
        e = self.services['nyx-i']
        self.assertEqual((e['shops'], e['amenities']), ([], []))
        self.assertTrue(any('No shop' in n['text'] for n in e['notes']))


class ShopDetails(unittest.TestCase):

    def rows(self):
        blank = {'places': ['a'], 'kind': 'other', 'inventory': None}
        return {'SCShop_X': dict(blank), 'SCShop_X-001': dict(blank, kind='item shop', inventory='ITEM'),
                'SCShop_Y': dict(blank), 'SCShop_Y-001': dict(blank, kind='item shop', inventory='ITEM'),
                'SCShop_Y-002': dict(blank, kind='commodity terminal', inventory='COMMODITY'), 'SCShop_Z': dict(blank)}

    def test_inherits_only_when_the_numbered_ones_agree(self):
        out = self.rows()
        br.shop_details(out, {})
        self.assertEqual(out['SCShop_X']['kind'], 'item shop')
        self.assertEqual(out['SCShop_Y']['kind'], 'other')
        self.assertEqual(out['SCShop_Z']['kind'], 'other')

    def test_where_is_kept_only_for_a_place_the_shop_is_at(self):
        out = self.rows()
        br.shop_details(out, {'labels': [{'pattern': 'SCShop_X', 'name': 'X', 'sells': 'pies', 'uex': ['Pie Hut'],
                                          'where': {'a': 'attic', 'b': 'barn'}}]})
        self.assertEqual(out['SCShop_X']['where'], {'a': 'attic'})
        self.assertEqual((out['SCShop_X']['sells'], out['SCShop_X']['uex']), ('pies', ['Pie Hut']))
        self.assertNotIn('where', out['SCShop_Z'])


LOCS = {'A_Station': {'name': 'Field Station', 'short': 'Field', 'place': 'field-station'}}
SHOPS = {'SCShop_Pie': {'name': 'Pies', 'kind': 'item shop', 'places': ['field-station'], 'uex': ['Pie Hut']},
         'SCShop_Pie-001': {'name': 'Pies', 'kind': 'item shop', 'places': ['field-station'], 'uex': ['Pie Hut']},
         'SCShop_Hat': {'name': 'Hats', 'kind': 'item shop', 'places': ['field-station']}}


def snapshot(folder):
    def put(name, rows):
        (Path(folder) / name).write_text(json.dumps({'data': rows}), encoding='utf-8')
    put('terminals.json', [{'id': 1, 'type': 'item', 'name': 'Pie Hut - Field Station', 'star_system_name': 'Exmp',
                            'space_station_name': 'Field Station'},
                           {'id': 2, 'type': 'item', 'name': 'Elsewhere', 'star_system_name': 'Exmp'}])
    put('commodities_prices_all.json', [])
    put('items_prices_all.json', [
        {'item_name': 'Test Pie', 'id_terminal': 1, 'price_buy': 12, 'price_sell': 0, 'id_category': 5,
         'date_modified': 1790000000},
        {'item_name': 'Test Pie', 'id_terminal': 2, 'price_buy': 9, 'price_sell': 4, 'id_category': 5},
        {'item_name': 'No Price', 'id_terminal': 1, 'price_buy': 0, 'price_sell': None},
        {'item_name': 'Lost', 'id_terminal': 99, 'price_buy': 5}])
    put('vehicles_purchases_prices_all.json', [{'vehicle_name': 'Test Cart', 'id_terminal': 1, 'price_buy': 700}])
    put('vehicles_rentals_prices_all.json', [{'vehicle_name': 'Test Cart', 'id_terminal': 1, 'price_rent': 70}])
    put('categories.json', [{'id': 5, 'section': 'Food', 'name': 'Pies'}])


class Stock(unittest.TestCase):

    def build(self, folder):
        snapshot(folder)
        with mock.patch.object(br, '_get_json', side_effect=AssertionError('network use')):
            snap = br.load_uex([folder], br.STOCK_FILES)
        return br.build_stock(LOCS, SHOPS, snap)

    def test_goods_rows_and_the_shop_uex_names(self):
        with tempfile.TemporaryDirectory() as d:
            terms, goods, counts = self.build(d)
        self.assertEqual(set(goods), {'item:Test Pie', 'ship:Test Cart', 'rental:Test Cart'})
        self.assertEqual(goods['item:Test Pie']['rows'], [[1, 12, None, '2026-09-21'], [2, 9, 4, None]])
        self.assertEqual(goods['item:Test Pie']['category'], 'Pies')
        self.assertEqual((terms['1']['place'], terms['1']['shop']), ('field-station', 'SCShop_Pie-001'))
        self.assertEqual((terms['2']['place'], terms['2']['shop']), (None, None))
        self.assertEqual(br.uex_terminals(LOCS, dict(SHOPS, SCShop_Pie2={'name': 'Other pies', 'kind': 'rental', 'places':
                         ['field-station'], 'uex': ['Pie Hut']}), [{'id': 1, 'type': 'item', 'name': 'Pie Hut - F',
                         'space_station_name': 'Field Station'}])[1]['shop'], None, 'two different shops: none named')
        self.assertEqual((counts['goods'], counts['rows'], counts['terminals_with_shop']), (3, 4, 1))

    def test_no_snapshot_no_stock(self):
        with tempfile.TemporaryDirectory() as d:
            snapshot(d)
            (Path(d) / 'categories.json').unlink()
            self.assertIsNone(br.load_uex([d], br.STOCK_FILES))
            self.assertIsNotNone(br.load_uex([d]), 'the prices need only their own two files')

    def test_stock_stays_out_of_the_repo(self):
        self.assertEqual(br.out_path('stock'), br.DATA_REF / 'stock.json')
        self.assertFalse((REF / 'stock.json').exists())

    def test_the_readers_lookups(self):
        with tempfile.TemporaryDirectory() as d:
            terms, goods, _ = self.build(d)
            (Path(d) / 'stock.json').write_text(json.dumps({'terminals': terms, 'goods': goods}), encoding='utf-8')
            ref = RefData(folder=REF, prices=Path(d) / 'prices.json')
            at = ref.stock_at('field-station')
            self.assertEqual([(r['good'], r['kind'], r['price']) for r in at],
                             [('Test Cart', 'rental', 70), ('Test Cart', 'ship', 700), ('Test Pie', 'item', 12)]
                             if at[0]['kind'] == 'rental' else
                             [('Test Cart', 'ship', 700), ('Test Cart', 'rental', 70), ('Test Pie', 'item', 12)])
            self.assertEqual([r['price'] for r in ref.sold_where('test pie')], [9, 12])
            self.assertEqual(ref.stock_at('levski'), [])
            self.assertEqual(ref.sold_where('Nothing'), [])
            none = RefData(folder=REF, prices=Path(d) / 'gone' / 'prices.json')
            self.assertEqual((none.stock_at('field-station'), none.sold_where('Test Pie')), ([], []))


class PlaceServices(unittest.TestCase):

    def test_levski_and_nyx_one(self):
        ref = RefData(folder=REF, prices=Path(tempfile.gettempdir()) / 'scdash-no-such' / 'prices.json')
        e = ref.place_services('levski')
        names = [s['name'] for s in e['shops']]
        self.assertEqual(names.count("Cordry's"), 1, 'a shop and its numbered entity once')
        self.assertIn('Refinery shop', names)
        self.assertEqual(next(s for s in e['shops'] if s['name'] == 'Refinery shop')['where'], 'Refinery deck')
        self.assertEqual(e['hangar'], 'XL')
        self.assertTrue(all(len(n) == 2 for n in e['notes']))
        self.assertEqual(ref.place_services('nyx-i')['shops'], [])
        self.assertIsNone(ref.place_services('no-such-place'))
        self.assertEqual(ref.shop('SCShop_Levski_Refinery_Store')['name'], 'Refinery shop')


if __name__ == '__main__':
    unittest.main()
