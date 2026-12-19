"""SC Guide: what a place offers and what a shop sells (shops.json's `services`, `sells`, `where`; T1072).
Run: python -m unittest discover -s tools -p "test_guide_services.py". Names and goods are invented."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from scguide import ids, sections  # noqa: E402

DOC = {
    'shops': {
        'SCShop_Pie': {'name': 'Pies', 'kind': 'item shop', 'place': 'test-town', 'places': ['test-town'],
                       'sells': 'pies', 'uex': ['Pie Hut'], 'where': {'test-town': 'the cellar'}},
        'SCShop_Bar': {'name': 'Bar', 'kind': 'item shop', 'place': None, 'places': [], 'sells': 'drinks'}},
    'services': {'test-town': {'name': 'Test Town', 'system': 'Exmp', 'amenities': ['Clinic', 'Hangar M'], 'hangar': 'M',
                               'shops': ['SCShop_Pie'], 'notes': [
                                   {'text': 'One clinic.', 'src': 'game'},
                                   {'text': 'Cheap pies.', 'src': 'ref', 'source': 'a test report'}]}}}


class Services(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.nodes = {n.addr: n for n in ids.shops('shops', DOC, {})}

    def test_a_place_gets_its_services_with_their_sources(self):
        p = self.nodes['place:%s' % ids.ident('test-town')]
        self.assertEqual(p.data['notes'], ['One clinic. [game]', 'Cheap pies. [ref: a test report]'])
        self.assertEqual((p.data['hangar'], p.data['pad'], p.data['amenities']), ('M', None, ['Clinic', 'Hangar M']))

    def test_a_shop_says_where_and_how_its_goods_are_known(self):
        pie = self.nodes['shop:%s' % ids.ident('SCShop_Pie')]
        bar = self.nodes['shop:%s' % ids.ident('SCShop_Bar')]
        self.assertEqual(pie.data['where'], ['the cellar'])
        self.assertTrue(pie.data['sells_src'].startswith('ref: '))
        self.assertTrue(bar.data['sells_src'].startswith('verify: '))
        self.assertIn('Pie Hut', pie.words)
        self.assertEqual(DOC['shops']['SCShop_Pie']['where'], {'test-town': 'the cellar'}, 'the table is not changed')

    def test_the_extension_is_declared(self):
        self.assertEqual(sections.problems(), [])
        self.assertIn(('shops', 'services', 'place', 'locations'),
                      [(e['table'], e['part'], e['kind'], e['base']) for e in sections.EXTENDS])


if __name__ == '__main__':
    unittest.main()
