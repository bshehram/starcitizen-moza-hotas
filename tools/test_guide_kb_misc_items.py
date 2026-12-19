"""Tests of SC Guide's `misc_items` table (plan T854, stage K7, the lead's ruling of 2026-12-15):
tools/scguide/kb/misc_items.py.

    python -m unittest discover -s tools -p "test_guide_kb_misc_items.py"

Built on stage K7's own fixture file (tools/scguide_fixture/game/tools_consumables.json) through the base of
test_guide_kb_tools.py. `InstalledBuild` reads guide/data/game/live/misc_items.json when the installed build
wrote it (skips otherwise).
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_guide_kb_tools import K7Base, REAL           # noqa: E402


class Base(K7Base):
    TABLE = 'misc_items'


class Table(Base):
    def test_census(self):
        self.assertEqual(self.table()['_meta']['census'], {
            'Bottle.Default': {'db': 1, 'kept': 1, 'left_out': {}},
            'Misc.Utility': {'db': 3, 'kept': 1, 'left_out': {'no_name': 1, 'template': 1}}})

    def test_records(self):
        recs = self.table()['records']
        self.assertEqual(sorted(recs), ['fx_bottle_01', 'fx_coin_01'])
        coin = recs['fx_coin_01']
        self.assertEqual((coin['kind'], coin['name'], coin['health'], coin['maker']), ('item', 'Sample Coin', 5.0, 'fxwk'))
        self.assertEqual(coin['resource'], {'capacity_uscu': 750, 'contents': [{'resource': 'fxmetal', 'weight': 1.0}]})
        self.assertEqual(sorted(recs['fx_bottle_01']), ['guid', 'id', 'kind', 'name', 'src', 'type'])   # R-K5

    def test_a_resource_entry_of_another_kind_fails(self):
        self.comp('fx_coin_01', 'ResourceContainer')['defaultComposition'][0]['entry'] = 'GasParams.Air'
        code, text, doc = self.build()
        self.assertEqual(code, 2, text)
        self.assertIn('fx_coin_01, field ResourceContainer.defaultComposition.entry', text)


@unittest.skipUnless((REAL / 'misc_items.json').exists(), 'no misc_items table from the installed build')
class InstalledBuild(unittest.TestCase):
    def test_the_real_table(self):
        c = json.loads((REAL / 'misc_items.json').read_text(encoding='utf-8'))['_meta']['census']
        self.assertEqual((c['Misc.Utility']['db'], c['Bottle.Default']['db']), (84, 13))     # 5.0.205.33738


if __name__ == '__main__':
    unittest.main()
