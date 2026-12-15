"""Tests of SC Guide's `loot` table (plan T854, stage K10): tools/scguide/kb/loot.py.

    python -m unittest discover -s tools -p "test_guide_kb_loot.py"

Every test but the last class builds on a fixture folder holding only this stage's invented records
(tools/scguide_fixture/game/loot.json) with `kb build --only loot`, so another stage's file cannot move a
count here (the records read through tools/guide_test_support.py, whose docstring has the rule). `InstalledBuild` reads the table the real build wrote (guide/data/game/live/loot.json, after
`python tools/guide.py kb build --only loot` with the game closed); it skips when that table is not there.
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
import guide                                         # noqa: E402
from scguide.kb import common, loot                  # noqa: E402
from guide_test_support import stage_doc             # noqa: E402  (the stage's own records alone)

NO_GAME = ['System', 'explorer.exe', 'python.exe']
ARCH, TABLE = 'LootArchetypeV3Record.V3LootArchetype_LfxClothing', 'LootTableV3Record.V3LootTable_LfxCrate'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_loot_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fix = stage_doc('loot')

    def rec(self, name, fix=None):
        return next(r for r in (fix or self.fix)['records'] if r['name'] == name)

    def build(self, fix=None, check=False):
        """(exit code, printed text, the table or None) of `kb build --only loot` on the fixture."""
        folder = self.tmp / 'fx'
        if not check:
            shutil.rmtree(folder, True)
            (folder / 'game').mkdir(parents=True)
            (folder / 'reference').mkdir()
            (folder / 'game' / 'loot.json').write_text(json.dumps(fix or self.fix), encoding='utf-8')
        data = self.tmp / 'data'
        out = io.StringIO()
        args = ['kb', 'build', '--fixture', str(folder), '--data', str(data), '--only', 'loot'] + (['--check'] if check else [])
        with contextlib.redirect_stdout(out):
            code = guide.main(args, names=NO_GAME)
        p = data / 'game' / 'live' / 'loot.json'
        return code, out.getvalue(), (json.loads(p.read_text(encoding='utf-8')) if p.exists() else None)

    def table(self, fix=None):
        code, text, doc = self.build(fix)
        self.assertEqual(code, 0, text)
        return doc

    def pick(self, doc, rid, label):
        return next(p for p in doc['records'][rid]['picks'] if p['label'] == label)


class Census(Base):
    def test_every_record_type_adds_up_with_named_reasons(self):
        c = self.table()['_meta']['census']
        self.assertEqual(c['LootTableV3Record'], {'db': 2, 'kept': 1, 'left_out': {'template': 1}})
        self.assertEqual(c['LootArchetypeV3Record'], {'db': 2, 'kept': 2, 'left_out': {}})
        self.assertEqual(c['LootV3SecondaryChoicesSingleLayerRecord'], {'db': 2, 'kept': 1, 'left_out': {'template': 1}})
        self.assertEqual(c['LootV3SecondaryChoicesMultiLayerRecord'], {'db': 1, 'kept': 1, 'left_out': {}})

    def test_tags_kept_are_those_a_kept_selector_names(self):
        # 13 tags: the six named by kept records' selectors are kept; the template-only tag and the six
        # others are not_joined (written nowhere)
        doc = self.table()
        self.assertEqual(doc['_meta']['census']['Tag'], {'db': 13, 'kept': 6, 'left_out': {'not_joined': 7}})
        text = json.dumps(doc['records'])
        self.assertNotIn('LfxTemplateOnly', text)

    def test_a_template_is_not_a_record(self):
        doc = self.table()
        self.assertNotIn('v3loottable_lfx_template', doc['records'])
        self.assertNotIn('v3manufacturerweights_lfx_template', doc['records'])

    def test_the_table_passes_the_writer_checks(self):
        doc = self.table()
        self.assertEqual(common.record_problems('loot', doc), [])
        self.assertEqual(common.census_problems(doc['_meta']['census']), [])


class Names(Base):
    def test_named_from_the_record_with_its_prefix_cut(self):
        r = self.table()['records']
        self.assertEqual(r['v3loottable_lfxcrate']['name'], 'LfxCrate')
        self.assertEqual(r['v3lootarchetype_lfxclothing']['name'], 'LfxClothing')
        self.assertEqual(r['v3secondarychoices_lfxrarity']['name'], 'LfxRarity')
        self.assertEqual(r['v3multichoice_lfx_common']['name'], 'MultiChoice Lfx Common')
        self.assertTrue(all(x['name_from'] == 'record' and x['kind'] == 'loot' for x in r.values()))

    def test_types(self):
        r = self.table()['records']
        self.assertEqual({k: v['type'] for k, v in r.items()},
                         {'v3loottable_lfxcrate': 'table', 'v3lootarchetype_lfxclothing': 'archetype',
                          'v3lootarchetype_lfxmodules': 'archetype', 'v3secondarychoices_lfxrarity': 'choices',
                          'v3multichoice_lfx_common': 'choice_layers'})

    def test_name_rule(self):
        self.assertEqual(loot.name_of_record('V3LootTable_Weapons_Small'), 'Weapons Small')
        self.assertEqual(loot.name_of_record('V3ManufacturerWeights_Military'), 'ManufacturerWeights Military')
        self.assertEqual(loot.name_of_record('V3LootTable_'), 'LootTable')


class TagJoin(Base):
    def test_a_tag_below_the_selector_tag_counts(self):
        # "All clothing" asks for LfxGear; the items carry Shirt or Pants, tags below it
        p = self.pick(self.table(), 'v3lootarchetype_lfxclothing', 'All clothing')
        self.assertEqual(p['select'], {'tags': ['LfxItem/LfxGear'], 'not_tags': ['Rare']})
        self.assertEqual(p['items'], ['gear:lfx_pants_01', 'gear:lfx_shirt_01'])
        self.assertEqual(p['matches'], 5)

    def test_a_negative_tag_excludes(self):
        p = self.pick(self.table(), 'v3lootarchetype_lfxclothing', 'All clothing')
        self.assertNotIn('gear:lfx_shirt_02_rare', p['items'])
        q = self.pick(self.table(), 'v3lootarchetype_lfxclothing', 'Rare shirts')
        self.assertEqual(q['items'], ['gear:lfx_shirt_02_rare'])

    def test_every_positive_tag_is_needed(self):
        doc = self.table()
        q = self.pick(doc, 'v3lootarchetype_lfxclothing', 'Rare shirts')
        self.assertEqual(q['matches'], 1)

    def test_a_tag_is_written_as_its_path_and_two_of_one_name_stay_apart(self):
        p = self.pick(self.table(), 'v3lootarchetype_lfxmodules', 'Active modules')
        self.assertEqual(p['select'], {'tags': ['LfxItem/Module/Active']})
        self.assertEqual(p['items'], ['ship_item:lfx_module_active'])      # not the UI widget's "Active"
        self.assertEqual(p['matches'], 1)

    def test_closure_and_match_directly(self):
        b = loot.Builder(common.Context(_source(self.fix), 'live', self.tmp))
        self.assertEqual(b.join.closure(['Tag.lootfx_shirt']),
                         {'Tag.lootfx_shirt', 'Tag.lootfx_gear', 'Tag.lootfx_item'})
        self.assertEqual(b.join.match(['Tag.lootfx_mod'], []), {'EntityClassDefinition.lfx_module_active'})


class Items(Base):
    def test_kinds_by_item_type(self):
        doc = self.table()
        self.assertIn('ship_item:lfx_module_active', doc['records']['v3lootarchetype_lfxmodules']['links']['item'])
        self.assertIn('gear:lfx_shirt_01', doc['records']['v3lootarchetype_lfxclothing']['links']['item'])

    def test_no_name_test_text_and_template_are_counted_not_linked(self):
        p = self.pick(self.table(), 'v3lootarchetype_lfxclothing', 'All clothing')
        self.assertEqual(p['not_listed'], 3)
        self.assertFalse(any(w in x.lower() for x in p['items'] for w in ('template', 'noname', 'teststring')))

    def test_an_item_of_no_guide_table_is_kept_by_its_name(self):
        e = self.table()['records']['v3loottable_lfxcrate']['entries'][1]
        self.assertEqual(e['picks'][0]['other_items'], ['Sample Vase'])
        self.assertEqual(e['picks'][0]['items'], ['ship_item:lfx_module_active'])

    def test_a_class_list_names_its_items_and_counts_only_classes_in_the_files(self):
        e = self.table()['records']['v3loottable_lfxcrate']['entries'][1]
        self.assertEqual(e['picks'][0]['select'],
                         {'classes': ['lfx_antique_vase', 'lfx_module_active', 'lfx_not_in_the_files']})
        self.assertEqual(e['picks'][0]['matches'], 2)

    def test_spawn_with_is_counted_not_listed(self):
        p = self.pick(self.table(), 'v3lootarchetype_lfxclothing', 'All clothing')
        self.assertEqual(p['spawn_with'], [{'label': 'Matching pants', 'chance': 0.5, 'amount': {'min': 1, 'max': 1},
                                            'mode': 'MostSimilar', 'select': {'tags': ['LfxItem/LfxGear/Pants']},
                                            'matches': 1}])
        self.assertEqual(p['stack'], {'min': 1, 'max': 3})

    def test_a_table_drops_its_archetypes_items_too(self):
        r = self.table()['records']['v3loottable_lfxcrate']
        self.assertEqual(r['links']['item'], ['gear:lfx_pants_01', 'gear:lfx_shirt_01', 'gear:lfx_shirt_02_rare',
                                              'ship_item:lfx_module_active'])
        self.assertEqual(r['links']['archetype'], ['loot:v3lootarchetype_lfxclothing', 'loot:v3lootarchetype_lfxmodules'])


class Unresolved(Base):
    def test_a_selector_that_picks_nothing_keeps_its_words_and_is_counted(self):
        doc = self.table()
        p = self.pick(doc, 'v3lootarchetype_lfxclothing', 'Mission items')
        self.assertEqual(p, {'label': 'Mission items', 'weight': 0.05, 'select': {'tags': ['LfxMissionItem']}, 'matches': 0})
        s = doc['_meta']['selectors']
        self.assertEqual(s['total'], 8)
        self.assertEqual(s['unresolved'], 1)
        self.assertEqual(s['by_kind'], {'choice': {'total': 2, 'unresolved': 0}, 'pick': {'total': 5, 'unresolved': 1},
                                        'spawn_with': {'total': 1, 'unresolved': 0}})
        self.assertEqual(s['unresolved_terms'], {'+LfxMissionItem': 1})


class Records(Base):
    def test_table_entries_and_their_options(self):
        e = self.table()['records']['v3loottable_lfxcrate']['entries']
        self.assertEqual(e[0], {'label': 'Clothes', 'weight': 1.0, 'archetype': 'loot:v3lootarchetype_lfxclothing',
                                'choice_limit': 2, 'dupe_limit': 1})
        self.assertEqual((e[1]['priority'], e[1]['chance']), (1, 0.25))
        self.assertEqual(e[2], {'label': 'Modules', 'weight': 0.25, 'archetype': 'loot:v3lootarchetype_lfxmodules'})

    def test_choices_and_layers(self):
        r = self.table()['records']
        self.assertEqual(r['v3secondarychoices_lfxrarity']['choices'][1],
                         {'label': 'Common', 'weight': 1.0, 'select': {'not_tags': ['Rare']}, 'matches': 8})
        m = r['v3multichoice_lfx_common']
        self.assertEqual(m['layers'], ['loot:v3secondarychoices_lfxrarity'])
        self.assertEqual(m['layer_records'], ['LootV3SecondaryChoicesSingleLayerRecord.V3ManufacturerWeights_Lfx_TEMPLATE'])

    def test_a_figure_the_record_lacks_is_absent(self):
        fix = copy.deepcopy(self.fix)
        e = self.rec(ARCH, fix)['data']['lootArchetype']['entries'][1]
        del e['weight']
        p = self.pick(self.table(fix), 'v3lootarchetype_lfxclothing', 'Rare shirts')
        self.assertNotIn('weight', p)
        self.assertNotIn('stack', p)

    def test_src_and_guid(self):
        r = self.table()['records']['v3loottable_lfxcrate']
        self.assertEqual(r['src'], {'record': TABLE, 'file': self.rec(TABLE)['file']})
        self.assertEqual(r['guid'], self.rec(TABLE)['guid'])


class Shapes(Base):
    def refused(self, fix, *words):
        code, text, doc = self.build(fix)
        self.assertEqual(code, 2, text)
        self.assertIsNone(doc)
        for w in words:
            self.assertIn(w, text)

    def test_unknown_optional_data(self):
        fix = copy.deepcopy(self.fix)
        self.rec(TABLE, fix)['data']['lootTable']['lootArchetypes'][0]['optionalData'].append({'_type': 'LootTableOptionalDataV3_New'})
        self.refused(fix, TABLE, 'optionalData[2]')

    def test_an_empty_optional_data_entry_is_absent(self):
        """5.0's shape (T909): a null entry among a table entry's options (5.0 PTU 13441759:
        V3LootTable_Repair_Medium, lootArchetypes[6].optionalData[1]) or a pick's is read as absent: the table is
        written, and equal to the one without it."""
        want = self.table()
        fix = copy.deepcopy(self.fix)
        self.rec(TABLE, fix)['data']['lootTable']['lootArchetypes'][0]['optionalData'].insert(1, None)
        picks = [e for e in self.rec(ARCH, fix)['data']['lootArchetype']['entries'] if e.get('optionalData')]
        self.assertTrue(picks)
        for e in picks:
            e['optionalData'].insert(1, None)
        got = self.table(fix)
        self.assertEqual(got['records'], want['records'])
        self.assertEqual(got['_meta']['census'], want['_meta']['census'])

    def test_unknown_selector(self):
        fix = copy.deepcopy(self.fix)
        self.rec(ARCH, fix)['data']['lootArchetype']['entries'][0]['selector'] = {'_type': 'LootArchetypeV3Selector_New'}
        self.refused(fix, ARCH, 'entries[0].selector')

    def test_a_tag_that_is_no_tag_record(self):
        fix = copy.deepcopy(self.fix)
        self.rec(ARCH, fix)['data']['lootArchetype']['entries'][1]['selector']['tags']['positiveTags'].append('Tag.nope')
        self.refused(fix, ARCH, 'Tag.nope')

    def test_a_weight_that_is_no_number(self):
        fix = copy.deepcopy(self.fix)
        self.rec(ARCH, fix)['data']['lootArchetype']['entries'][1]['weight'] = 'heavy'
        self.refused(fix, ARCH, 'weight')


class Writer(Base):
    def test_two_builds_give_the_same_bytes_and_check_passes(self):
        self.table()
        p = self.tmp / 'data' / 'game' / 'live' / 'loot.json'
        first = p.read_bytes()
        code, text, _ = self.build(check=True)
        self.assertEqual(code, 0, text)
        self.table()
        self.assertEqual(p.read_bytes(), first)


def _source(fix):
    import gameplan_catalog as gc
    tmp = Path(tempfile.mkdtemp(prefix='guide_loot_src_'))
    p = tmp / 'f.json'
    p.write_text(json.dumps(fix), encoding='utf-8')
    try:
        return gc.FixtureSource(p)
    finally:
        shutil.rmtree(tmp, True)


class InstalledBuild(unittest.TestCase):
    """The table the installed build wrote (skipped when it is not there)."""
    LIVE = common.DATA / 'game' / 'live'

    def setUp(self):
        p = self.LIVE / 'loot.json'
        if not p.exists():
            self.skipTest('no %s (run `python tools/guide.py kb build --only loot` with the game closed)' % p)
        self.doc = json.loads(p.read_text(encoding='utf-8'))
        if self.doc['_meta']['build'].get('version') != '4.10.201.48085':
            self.skipTest('the table is of another build than 4.10.201.48085')

    def test_census_counts_equal_the_survey(self):
        c = self.doc['_meta']['census']
        self.assertEqual({k: v['db'] for k, v in c.items()},
                         {'LootTableV3Record': 59, 'LootArchetypeV3Record': 34,
                          'LootV3SecondaryChoicesSingleLayerRecord': 10, 'LootV3SecondaryChoicesMultiLayerRecord': 15,
                          'Tag': 18961})

    def test_unresolved_selectors(self):
        s = self.doc['_meta']['selectors']
        self.assertEqual(s['unresolved'], sum(v['unresolved'] for v in s['by_kind'].values()))
        self.assertTrue(all(t.startswith('+') for t in s['unresolved_terms']))

    def test_mining_modules_resolve_to_ship_weapons(self):
        w = self.LIVE / 'ship_weapons.json'
        if not w.exists():
            self.skipTest('no ship_weapons table')
        held = {'ship_item:' + k for k in json.loads(w.read_text(encoding='utf-8'))['records']}
        items = self.doc['records']['v3lootarchetype_miningmodules']['links']['item']
        self.assertGreater(len(items), 0)
        self.assertEqual([x for x in items if x not in held], [])


if __name__ == '__main__':
    unittest.main()
