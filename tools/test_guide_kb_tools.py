"""Tests of SC Guide's `tools` table (plan T854, stage K7): tools/scguide/kb/tools.py, with the item helpers the
three K7 tables share (their first part).

    python -m unittest discover -s tools -p "test_guide_kb_tools.py"

Every test builds on a fixture folder holding only stage K7's invented records
(tools/scguide_fixture/game/tools_consumables.json, shared with test_guide_kb_consumables.py and
test_guide_kb_misc_items.py) with `kb build --only <table>`, so another stage's file cannot move a count (the
records read through tools/guide_test_support.py, whose docstring has the rule).
`InstalledBuild` reads the table the real build wrote (guide/data/game/live/tools.json, after
`python tools/guide.py kb build --only tools,consumables,misc_items` with the game closed); it skips when
that table is not there.
"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import guide                                         # noqa: E402
from scguide.kb import tools                 # noqa: E402
from guide_test_support import stage_file, stage_doc   # noqa: E402  (stage K7's own records alone)

FIX_FILE = stage_file('tools_consumables')
NO_GAME = ['System', 'explorer.exe', 'python.exe']
REAL = HERE.parent / 'guide' / 'data' / 'game' / 'live'


class K7Base(unittest.TestCase):
    """Builds one K7 table on the stage's own fixture file (or a changed copy of it)."""
    TABLE = 'tools'

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_k7_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fix = stage_doc('tools_consumables')

    def rec(self, name):
        return next(r for r in self.fix['records'] if r['name'].split('.', 1)[1] == name)

    def comp(self, name, ctype):
        return next(c for c in self.rec(name)['data']['Components'] if c and c.get('_type') == ctype)

    def build(self, fix=None, check=False, table=None):
        """(exit code, printed text, the table or None) of `kb build --only <table>` on the fixture."""
        table = table or self.TABLE
        folder = self.tmp / 'fx'
        shutil.rmtree(folder, True)
        (folder / 'game').mkdir(parents=True)
        (folder / 'reference').mkdir()
        (folder / 'game' / FIX_FILE.name).write_text(json.dumps(fix or self.fix), encoding='utf-8')
        data = self.tmp / 'data'
        out = io.StringIO()
        args = ['kb', 'build', '--fixture', str(folder), '--data', str(data), '--only', table]
        with contextlib.redirect_stdout(out):
            code = guide.main(args + (['--check'] if check else []), names=NO_GAME)
        p = data / 'game' / 'live' / ('%s.json' % table)
        return code, out.getvalue(), (json.loads(p.read_text(encoding='utf-8')) if p.exists() else None)

    def table(self, fix=None):
        code, text, doc = self.build(fix)
        self.assertEqual(code, 0, text)
        return doc


class Census(K7Base):
    """R-K2: every record of the tools types counted, kept or left out by a named reason."""

    def test_census(self):
        self.assertEqual(self.table()['_meta']['census'], {
            'FPS_Deployable.Small': {'db': 1, 'kept': 0, 'left_out': {'no_name': 1}},
            'Gadget.Gadget': {'db': 1, 'kept': 1, 'left_out': {}},
            'Gadget.UNDEFINED': {'db': 1, 'kept': 0, 'left_out': {'placeholder': 1}},
            'Misc.Gadget': {'db': 1, 'kept': 0, 'left_out': {'template': 1}},
            'MobiGlas.Personal': {'db': 1, 'kept': 1, 'left_out': {}},
            'RemovableChip.SystemAccess': {'db': 1, 'kept': 0, 'left_out': {'no_name': 1}},
            'Suit.ThrusterPack': {'db': 1, 'kept': 1, 'left_out': {}},
            'WeaponPersonal.Gadget': {'db': 3, 'kept': 1, 'left_out': {'ai_only': 1, 'placeholder': 1}}})

    def test_other_types_are_not_this_tables(self):
        """A WeaponPersonal.Small (fps_weapons') and the food and drink (consumables') are not counted here."""
        census = self.table()['_meta']['census']
        self.assertNotIn('WeaponPersonal.Small', census)
        self.assertFalse([k for k in census if k.split('.')[0] in ('Food', 'Drink', 'Misc.Utility')])

    def test_a_new_sub_type_is_counted(self):
        """A patch's new Gadget sub-type shows in the census, kept, rather than going unread."""
        fix = json.loads(json.dumps(self.fix))
        r = json.loads(json.dumps(self.rec('fx_glas_01')))
        r['name'], r['guid'] = 'EntityClassDefinition.fx_new_01', '00000000-0000-0000-0007-0000000000f1'
        r['data']['Components'][0]['AttachDef'].update(Type='Gadget', SubType='Brand_New')
        fix['records'].append(r)
        self.assertEqual(self.table(fix)['_meta']['census']['Gadget.Brand_New'], {'db': 1, 'kept': 1, 'left_out': {}})


class Records(K7Base):
    def test_the_tractor_beam(self):
        r = self.table()['records']['fx_lifter_01']
        self.assertEqual((r['kind'], r['name'], r['class'], r['type'], r['maker']),
                         ('gear', 'Sample Lifter', 'Gadget', 'WeaponPersonal.Gadget', 'fxwk'))
        self.assertEqual((r['size'], r['grade'], r['volume_uscu'], r['health']), (2, 1, 16000, 50.0))
        self.assertEqual(r['links'], {'maker': ['maker:fxwk']})
        self.assertEqual(r['src'], {'record': 'EntityClassDefinition.fx_lifter_01',
                                    'file': 'libs/foundry/records/entities/scitem/weapons/fx_lifter_01.xml'})

    def test_the_card_takes_every_opening_block(self):
        """The second block ('Rate of Fire: N / A (Beam)', 'Max. Effective: 50m') is card, not prose."""
        r = self.table()['records']['fx_lifter_01']
        self.assertEqual(r['card'], {'Manufacturer': 'Fixture Works', 'Item Type': 'Tractor Beam',
                                     'Rate of Fire': 'N / A (Beam)', 'Max. Effective': '50m'})
        self.assertEqual(r['desc'], 'A sample lifter for tests.')

    def test_modes(self):
        m = self.table()['records']['fx_lifter_01']['modes']
        self.assertEqual(m[0], {'name': 'Lift', 'kind': 'TractorBeam', 'figures': {
            'maxDistance': 100.0, 'maxForce': 200000.0, 'minDistance': 0.0, 'rangeParams.maxBeamDistance': 10.0}})
        self.assertEqual(m[1], {'name': 'Both', 'kind': 'Parallel'})
        self.assertEqual(m[2], {'name': 'Heal', 'kind': 'HealingBeam', 'part_of': 'Both', 'figures': {'mSCUPerSec': 8.0}})
        self.assertEqual(len(m), 3)

    def test_loadout_skips_empty_ports(self):
        self.assertEqual(self.table()['records']['fx_lifter_01']['loadout'], {'magazine_attach': 'fx_lifter_01_mag'})

    def test_mining_gadget_and_thruster_pack(self):
        recs = self.table()['records']
        g = recs['fx_mining_gadget_01']
        self.assertEqual((g['mods'], g['charges']), ({'clusterFactor': 40.0, 'resistance': -20.0}, -1))
        p = recs['fx_pack_01']
        self.assertEqual((p['eva_speed'], p['eva_speed_boost'], p['legacy_speed']), (7.0, 12.0, 6.0))

    def test_missing_figures_are_absent(self):
        """R-K5: a record with no description, maker, health or weapon has none of those keys."""
        r = self.table()['records']['fx_glas_01']
        self.assertEqual(sorted(r), ['guid', 'id', 'kind', 'name', 'src', 'type'])


class Makers(K7Base):
    """The one maker rule (ruling T876 section 7; T886) in base_record, which tools, consumables and misc_items share:
    ship_specs.Makers, which imports places_extra.maker_reason. The fixture's makers FXWK, FXFD, FXMD are kept ones."""

    def maker_of(self, ref, *extra, table='tools', item='fx_lifter_01'):
        for name, folder, key in extra:
            self.fix['records'].append({'name': name if '-' in name else 'SCItemManufacturer.' + name,
                                        'struct': 'SCItemManufacturer', 'guid': '00000000-0000-0000-0007-0000000009%02d' % (10 + len(extra)),
                                        'file': 'libs/foundry/records/scitemmanufacturer/%s%s.xml' % (folder, name.lower()),
                                        'data': {'_type': 'SCItemManufacturer', 'Code': '',
                                                 'Localization': {'_type': 'SCItemLocalization', 'Name': key}}})
        if ref is not None:
            self.comp(item, 'SAttachableComponentParams')['AttachDef']['Manufacturer'] = ref
        r = self.table()['records'] if table == 'tools' else self.build(table=table)[2]['records']
        r = r[item]
        return {f: r[f] for f in ('maker', 'maker_name') if f in r}, (r.get('links') or {}).get('maker')

    def test_a_kept_maker_is_written_and_linked(self):
        self.assertEqual(self.maker_of(None), ({'maker': 'fxwk'}, ['maker:fxwk']))

    def test_a_left_out_maker_named_as_one_kept_maker_links_that_maker(self):
        self.assertEqual(self.maker_of('SCItemManufacturer.FXWK_Logo', ('FXWK_Logo', 'paintcolorlogos/', '@manufacturer_NameFXWK')),
                         ({'maker': 'fxwk'}, ['maker:fxwk']))

    def test_a_left_out_maker_with_a_name_no_kept_maker_has_is_words_only(self):
        self.assertEqual(self.maker_of('SCItemManufacturer.FXWK_Other', ('FXWK_Other', 'paintcolorlogos/', '@fx_lifter')),
                         ({'maker_name': 'Sample Lifter'}, None))

    def test_a_reference_to_no_record_or_by_a_guid_is_none(self):
        for ref in ('SCItemManufacturer.FXWK_Gone', 'ab12cd34-0000-4000-8000-000000000001'):
            self.fix = stage_doc('tools_consumables')
            self.assertEqual(self.maker_of(ref), ({}, None), ref)

    def test_the_tables_on_base_record_follow_it_too(self):
        found = {}
        for table in ('consumables', 'misc_items'):
            doc = self.build(table=table)[2]
            found[table] = sorted({x for r in doc['records'].values() for x in (r.get('links') or {}).get('maker', [])})
        self.assertEqual(found, {'consumables': ['maker:fxfd', 'maker:fxmd'], 'misc_items': ['maker:fxwk']})
        self.fix = stage_doc('tools_consumables')
        for r in self.fix['records']:
            if r['name'].startswith('SCItemManufacturer.'):
                r['file'] = r['file'].replace('scitemmanufacturer/', 'scitemmanufacturer/paintcolorlogos/')
        doc = self.build(table='consumables')[2]           # no maker kept: none linked, none written
        self.assertFalse([k for k, r in doc['records'].items() if 'maker' in r or 'maker' in (r.get('links') or {})])

    def test_the_rule_it_imports_moves_its_generator(self):
        from scguide.kb import consumables, misc_items
        self.assertEqual({Path(f).name for f in tools.GENERATOR_EXTRA}, {'ship_specs.py', 'places_extra.py'})
        for m in (consumables, misc_items):                  # they build on base_record, so the rule moves theirs too
            self.assertEqual({Path(f).name for f in m.GENERATOR_EXTRA}, {'tools.py', 'ship_specs.py', 'places_extra.py'})


class Shape(K7Base):
    def test_every_field_is_described(self):
        """R-K6: the build refuses a table with a field _meta.fields does not describe."""
        saved = tools.FIELDS.pop('mods.*')
        try:
            code, text, doc = self.build()
        finally:
            tools.FIELDS['mods.*'] = saved
        self.assertEqual(code, 2, text)
        self.assertIn('mods.clusterFactor is not described', text)
        self.assertIsNone(doc)

    def test_same_bytes_and_check(self):
        """R-K3: two runs give the same bytes; --check exits 0, then 1 once the fixture changes."""
        code, text, _ = self.build()
        self.assertEqual(code, 0, text)
        p = self.tmp / 'data' / 'game' / 'live' / 'tools.json'
        first = p.read_bytes()
        folder, data = self.tmp / 'fx', self.tmp / 'data'
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(guide.main(['kb', 'build', '--fixture', str(folder), '--data', str(data),
                                         '--only', 'tools'], names=NO_GAME), 0)
            self.assertEqual(p.read_bytes(), first)
            self.assertEqual(guide.main(['kb', 'build', '--fixture', str(folder), '--data', str(data),
                                         '--only', 'tools', '--check'], names=NO_GAME), 0)
        self.comp('fx_pack_01', 'SCItemSuitThrusterPackParams')['LegacyThrustParams']['MaxLinearVelocity'] = 6.5
        (folder / 'game' / FIX_FILE.name).write_text(json.dumps(self.fix), encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(guide.main(['kb', 'build', '--fixture', str(folder), '--data', str(data),
                                         '--only', 'tools', '--check'], names=NO_GAME), 1)

    def test_reasons_in_order(self):
        """template before placeholder before ai_only before no_name; and a placeholder label key."""
        src = type('S', (), {'label': staticmethod(lambda k: {'@n': 'Named'}.get(k, ''))})()
        cases = {'x_TEMPLATE_test': ('@n', 'template'), 'x_test_AI': ('@n', 'placeholder'),
                 'x_placeholder': ('@n', 'placeholder'), 'x_AI': ('@n', 'ai_only'), 'x_ok': ('@nope', 'no_name'),
                 'x_ph': ('@LOC_PLACEHOLDER', 'placeholder'), 'x_named': ('@n', None)}
        for short, (key, why) in cases.items():
            ad = {'Localization': {'Name': key}}
            self.assertEqual(tools.name_and_reason(src, {'name': 'EntityClassDefinition.' + short}, ad)[1], why, short)


@unittest.skipUnless((REAL / 'tools.json').exists(), 'no tools table from the installed build')
class InstalledBuild(unittest.TestCase):
    """On the table the installed build wrote: the census adds up (the writer refuses otherwise) and holds
    the types of plan 4.3's K7 row, and the tools the user looks for are there."""

    def test_the_real_table(self):
        doc = json.loads((REAL / 'tools.json').read_text(encoding='utf-8'))
        census = doc['_meta']['census']
        for t in ('WeaponPersonal.Gadget', 'Gadget.Gadget', 'MobiGlas.Personal', 'RemovableChip.SystemAccess',
                  'Suit.ThrusterPack'):
            self.assertIn(t, census)
        names = {r['name'] for r in doc['records'].values()}
        for n in ('MaxLift Tractor Beam', 'Pyro RYT Multi-Tool', 'Cambio SRT', 'OptiMax'):
            self.assertIn(n, names)


if __name__ == '__main__':
    unittest.main()
