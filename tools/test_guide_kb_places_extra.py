"""Tests of SC Guide's `places_extra` table (plan T854, stage K9): tools/scguide/kb/places_extra.py.

    python -m unittest discover -s tools -p "test_guide_kb_places_extra.py"

Every test but the last class builds on a folder holding only this stage's invented records
(tools/scguide_fixture/game/places_extra.json) and the fixture's stand-in locations.json, with
`kb build --only places_extra` (both read through tools/guide_test_support.py, whose docstring has the rule).
`InstalledBuild` reads the table the real build wrote
(guide/data/game/live/places_extra.json, after `python tools/guide.py kb build --only places_extra` with the
game closed) and dashboard/reference/locations.json; it skips when that table is not there.
"""
import contextlib
import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import guide                                          # noqa: E402
from scguide.kb import common, places_extra          # noqa: E402
from guide_test_support import stage_doc, source_of, REFERENCE   # noqa: E402  (the stage's own records alone)

NO_GAME = ['System', 'explorer.exe', 'python.exe']
TABLE = 'places_extra'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_px_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fix = stage_doc('places_extra')
        self.locs = json.loads((REFERENCE / 'locations.json').read_text(encoding='utf-8'))

    def data(self, short):
        return next(r for r in self.fix['records'] if r['name'].split('.', 1)[1] == short)['data']

    def build(self, fix=None, locs=True):
        folder = self.tmp / 'fx'
        shutil.rmtree(folder, True)
        (folder / 'game').mkdir(parents=True)
        (folder / 'reference').mkdir()
        (folder / 'game' / 'places_extra.json').write_text(json.dumps(fix or self.fix), encoding='utf-8')
        if locs:
            (folder / 'reference' / 'locations.json').write_text(json.dumps(self.locs), encoding='utf-8')
        data = self.tmp / 'data'
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = guide.main(['kb', 'build', '--fixture', str(folder), '--data', str(data), '--only', TABLE],
                              names=NO_GAME)
        p = data / 'game' / 'live' / (TABLE + '.json')
        return code, out.getvalue(), (json.loads(p.read_text(encoding='utf-8')) if p.exists() else None)

    def table(self, fix=None):
        code, text, doc = self.build(fix)
        self.assertEqual(code, 0, text)
        return doc


class Census(Base):
    def test_census(self):
        """R-K2, with the paint-logo maker an internal part and the template and placeholder star-map records."""
        self.assertEqual(self.table()['_meta']['census'], {
            'SCItemManufacturer': {'db': 3, 'kept': 1, 'left_out': {'internal_part': 1, 'placeholder': 1}},
            'ShopFranchise': {'db': 2, 'kept': 1, 'left_out': {'no_name': 1}},
            'StarMapAmenityTypeEntry': {'db': 3, 'kept': 3, 'left_out': {}},
            'StarMapObject': {'db': 7, 'kept': 2, 'left_out': {'no_name': 1, 'placeholder': 2, 'template': 2}}})

    def test_no_locations_table_fails_by_name(self):
        code, text, doc = self.build(locs=False)
        self.assertEqual(code, 2)
        self.assertIn('locations', text)
        self.assertIsNone(doc)


class Places(Base):
    """Plan 7, K9: every place id that a star-map object maps to carries its amenities."""

    def test_every_place_with_a_star_map_object_carries_its_amenities(self):
        places = self.table()['places']
        self.assertEqual(places['fx-station'], {'place': 'fx-station', 'amenities': ['Docking', 'Refinery'],
                                                'jurisdiction': 'jurisdiction:fxlaw', 'starmap': ['fx_station']})
        self.assertEqual(places['fx-planet']['amenities'], [])          # the record lists none: [] is its answer
        self.assertEqual(places['fx-hidden'], {'place': 'fx-hidden', 'amenities': ['Hangar (XL)']})   # its object left out
        self.assertNotIn('fx-other', places)                           # a code that is no star-map object
        self.assertEqual(sorted(places), ['fx-hidden', 'fx-planet', 'fx-station'])

    def test_two_jurisdictions_on_one_place_fail(self):
        self.locs['locations']['Fx_Unnamed']['place'] = 'fx-station'
        fix = copy.deepcopy(self.fix)
        self.data_of(fix, 'Fx_Unnamed')['jurisdiction'] = 'Jurisdiction.FxOtherLaw'
        code, text, _ = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('fx-station', text)

    def test_an_amenity_that_is_no_record_fails_by_name(self):
        fix = copy.deepcopy(self.fix)
        self.data_of(fix, 'Fx_Station')['amenities'].append('StarMapAmenityTypeEntry.nothing')
        code, text, doc = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('StarMapObject.Fx_Station', text)
        self.assertIn('amenities', text)

    @staticmethod
    def data_of(fix, short):
        return next(r for r in fix['records'] if r['name'].split('.', 1)[1] == short)['data']


class Records(Base):
    def test_star_map_object(self):
        s = self.table()['starmap']['fx_station']
        self.assertEqual({k: v for k, v in s.items() if k not in ('src', 'guid')}, {
            'id': 'fx_station', 'name': 'Sample Station', 'desc': 'A station for tests.', 'type': 'Manmade',
            'parent': 'fx_planet', 'jurisdiction': 'jurisdiction:fxlaw', 'amenities': ['Docking', 'Refinery'],
            'respawn': 'Hospital', 'hidden': False, 'block_travel': False, 'scannable': True, 'qt_arrival': 20000.0,
            'place': 'fx-station'})

    def test_what_a_record_lacks_is_absent(self):
        """R-K5: no description text, no type, no parent, respawn None, no travel data, no amenities."""
        p = self.table()['starmap']['fx_planet']
        for k in ('desc', 'type', 'parent', 'respawn', 'qt_arrival', 'amenities'):
            self.assertNotIn(k, p)

    def test_maker(self):
        m = self.table()['records']['fxco']
        self.assertEqual({k: v for k, v in m.items() if k not in ('src', 'guid')}, {
            'id': 'fxco', 'kind': 'maker', 'name': 'Example Works', 'code': 'FXCO', 'short': 'ExWorks',
            'desc': 'Makes sample parts.'})

    def test_one_maker_rule(self):
        """K4b (ruling T876 section 7): maker_reason, which ship_specs imports, keeps exactly the table's records and
        gives the census's reasons; a paint logo is an internal part even with a maker's name (Paint_FxShip_Logo)."""
        doc = self.table()
        src = source_of(self.fix)
        why = {r['name']: places_extra.maker_reason(src, r) for r in src.records if r['struct'] == 'SCItemManufacturer'}
        self.assertEqual({common.make_id(n) for n, w in why.items() if w is None}, set(doc['records']))
        self.assertEqual(why['SCItemManufacturer.Paint_FxShip_Logo'], 'internal_part')
        self.assertEqual(places_extra.maker_name(src, places_extra.maker_data(src, src.by_name['SCItemManufacturer.Paint_FxShip_Logo'])),
                         ('Example Works', None))
        left = {}
        for w in why.values():
            if w:
                left[w] = left.get(w, 0) + 1
        self.assertEqual(doc['_meta']['census']['SCItemManufacturer']['left_out'], left)

    def test_the_logo_folder_is_commons(self):
        """The folder rule reads common.PAINT_LOGO_DIR (one constant for places_extra and ship_specs)."""
        from unittest import mock
        with mock.patch.object(common, 'PAINT_LOGO_DIR', 'scitemmanufacturer/no_such_folder'):
            doc = self.table()
        self.assertIn('paint_fxship_logo', doc['records'])
        self.assertNotIn('internal_part', doc['_meta']['census']['SCItemManufacturer']['left_out'])

    def test_other_maps(self):
        doc = self.table()
        self.assertEqual(doc['franchises']['fxsf_supply']['name'], 'Sample Supply')
        self.assertEqual(sorted(a['name'] for a in doc['amenity_types'].values()), ['Docking', 'Hangar (XL)', 'Refinery'])
        for part in ('starmap', 'amenity_types', 'franchises'):
            for v in doc[part].values():
                self.assertTrue(v['guid'] and v['src']['record'] and v['src']['file'])


class InstalledBuild(unittest.TestCase):
    def setUp(self):
        p = common.DATA / 'game' / 'live' / (TABLE + '.json')
        if not p.exists():
            self.skipTest('no %s: run python tools/guide.py kb build --only %s with the game closed' % (p, TABLE))
        self.doc = json.loads(p.read_text(encoding='utf-8'))
        self.locs = json.loads((common.ROOT / 'dashboard' / 'reference' / 'locations.json').read_text(encoding='utf-8'))

    def test_census_counts_equal_the_plan(self):
        c = self.doc['_meta']['census']
        self.assertEqual({k: v['db'] for k, v in c.items()}, {
            'StarMapObject': 2134, 'StarMapAmenityTypeEntry': 31, 'ShopFranchise': 37,       # build 5.0.205.33738
            'SCItemManufacturer': 1256})
        self.assertEqual(c['SCItemManufacturer']['left_out'].get('internal_part'), 1039)

    def test_every_place_with_a_star_map_object_carries_its_amenities(self):
        """Plan 7's done-when for K9, on the installed build: every place of locations.json whose code is a kept
        star-map object has an entry with an amenities list; on 4.10.201.48085 the places with any star-map
        object were counted from the database itself (T868: 1,516 of 1,517)."""
        codes = {v['src']['record'].split('.', 1)[1] for v in self.doc['starmap'].values()}
        want = {v['place'] for k, v in self.locs['locations'].items() if k in codes and v.get('place')}
        self.assertEqual(sorted(want - set(self.doc['places'])), [])
        for p in self.doc['places'].values():
            self.assertIsInstance(p['amenities'], list)
        self.assertGreater(sum(1 for p in self.doc['places'].values() if p['amenities']), 0)
        if self.doc['_meta']['build'].get('version') == '4.10.201.48085':
            self.assertEqual(len(self.doc['places']), 1516)


if __name__ == '__main__':
    unittest.main()
