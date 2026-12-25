#!/usr/bin/env python3
"""Tests for tools/guide_catalog.py, on the invented records in tools/guide_catalog_fixture/
(no real item, place, contract or player; keep it that way, the repo is public).

Run from the project root:  python -m unittest discover -s tools -p "test_guide_catalog.py"
"""
import ast
import contextlib
import copy
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import guide_catalog as gc  # noqa: E402

FIX = HERE / 'guide_catalog_fixture'
RECORDS = FIX / 'records.json'
ORES = FIX / 'ores.json'


def build(records_doc=None, scmdb=None):
    """The catalog built from the fixture (or from a changed copy of it)."""
    if records_doc is None:
        src = gc.FixtureSource(RECORDS)
    else:
        tmp = Path(tempfile.mkdtemp())
        try:
            p = tmp / 'records.json'
            p.write_text(json.dumps(records_doc), encoding='utf-8')
            src = gc.FixtureSource(p)
        finally:
            shutil.rmtree(tmp)
    ores = json.loads(ORES.read_text(encoding='utf-8'))['ores']
    return gc.Builder(src, ores, scmdb).build()


def fixture_doc():
    return json.loads(RECORDS.read_text(encoding='utf-8'))


def find(doc, name):
    for r in doc['records']:
        if r['name'] == name:
            return r['data']
    raise KeyError(name)


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = gc.main(argv)
    return code, out.getvalue()


class Table(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = build()
        cls.bp = cls.doc['blueprints']

    def test_one_entry_per_blueprint_record_and_classes(self):
        n = sum(1 for r in fixture_doc()['records'] if r['struct'] == 'CraftingBlueprintRecord')
        self.assertEqual(len(self.bp), n)
        self.assertEqual(self.doc['_meta']['counts']['by_class'], {'internal': 1, 'mission': 1, 'other': 2, 'player': 23})
        self.assertEqual(self.bp['Dismantle_All']['class'], 'internal')
        self.assertEqual(self.bp['BP_CRAFT_Mission']['class'], 'mission')
        self.assertEqual(self.bp['BP_CRAFT_Tmpl']['class'], 'other')
        self.assertEqual(self.bp['BP_CRAFT_Ghost']['class'], 'other')

    def test_template_in_a_pool_is_a_player_item(self):
        d = fixture_doc()
        find(d, 'BlueprintPoolRecord.Pool_Main')['blueprintRewards'].append(
            {'_type': 'BlueprintReward', 'weight': 1.0, 'blueprintRecord': 'CraftingBlueprintRecord.BP_CRAFT_Tmpl'})
        self.assertEqual(build(d)['blueprints']['BP_CRAFT_Tmpl']['class'], 'player')

    def test_resource_slot(self):
        t = self.bp['BP_CRAFT_Widget']['tiers'][0]
        self.assertEqual(t['craft_s'], 200)
        self.assertEqual(t['choose'], 2)
        self.assertEqual(t['composition'], 'Include')
        s = t['slots'][0]
        self.assertEqual((s['slot'], s['name']), ('FRAME', 'Frame'))
        o = s['options'][0]
        self.assertEqual(o, {'kind': 'resource', 'resource': 'Testium', 'name': 'Testium', 'ore': 'Testium',
                             'amount': 0.04, 'unit': 'SCU', 'min_quality': 1})

    def test_two_ranges_kept_in_order(self):
        e = self.bp['BP_CRAFT_Widget']['tiers'][0]['slots'][0]['effects'][0]
        self.assertEqual(e['stat'], 'GPP_Test_Strength')
        self.assertEqual(e['label'], 'Strength')
        self.assertEqual(e['ranges'], [{'kind': 'linear', 'q0': 0, 'q1': 500, 'm0': 0.8, 'm1': 1},
                                       {'kind': 'linear', 'q0': 501, 'q1': 1000, 'm0': 1, 'm1': 1.2}])

    def test_null_range_is_no_effect_and_no_modifier_is_empty(self):
        stone = self.bp['BP_CRAFT_Widget']['tiers'][0]['slots'][1]
        self.assertEqual(stone['effects'], [{'stat': 'GPP_Test_Weight', 'label': 'Weight', 'ranges': None}])
        self.assertEqual(self.bp['BP_CRAFT_Gated']['tiers'][0]['slots'][0]['effects'], [])

    def test_item_cost_counts_and_names_its_ore(self):
        o = self.bp['BP_CRAFT_Widget']['tiers'][0]['slots'][1]['options'][0]
        self.assertEqual(o, {'kind': 'item', 'entity': 'Harvestable_Gemstone', 'name': 'Gemstone', 'resource': 'Gemstone',
                             'ore': 'Gemstone', 'amount': 3, 'unit': 'count', 'min_quality': 0})

    def test_item_facts(self):
        it = self.bp['BP_CRAFT_Widget']['item']
        self.assertEqual(it['name'], 'Widget Rifle')
        self.assertEqual(it['manufacturer'], {'code': 'ACME', 'name': 'Acme Works'})
        self.assertEqual(it['header'], {'Item Type': 'Rifle', 'Manufacturer': 'Acme Works', 'Class': 'Civilian'})
        self.assertEqual(it['description'], 'A rifle that exists only in this fixture.')

    def test_contract_award(self):
        p = self.doc['pools']['Pool_Main']
        self.assertEqual((p['pool_size'], p['pool_weight'], p['null_entries']), (2, 2, 1))
        a = p['awards'][0]
        self.assertEqual((a['kind'], a['generator'], a['contract'], a['src']), ('contract', 'TestGen', 'Test_Main', 'game'))
        self.assertEqual(a['title'], 'Clear ~mission(Location) of pests')
        self.assertEqual(a['giver'], 'The Test Guild')
        self.assertEqual(a['faction'], {'record': 'TestFaction', 'name': 'Test Guild'})
        self.assertEqual(a['standing']['min'], {'rank': 'Rank1', 'name': 'Junior', 'value': 100})
        self.assertEqual((a['scope'], a['illegal']), ('TestScope', False))
        self.assertEqual(a['regions'], ['RegionX'])
        self.assertEqual(a['systems'], ['Alpha', 'Beta'])
        self.assertEqual(a['variants'], [{'regions': ['RegionY'], 'systems': ['Alpha', 'Beta'], 'requires': [], 'title': None}])
        self.assertIn({'kind': 'crimestat', 'min': 0, 'max': 2, 'at': 'handler'}, a['requires'])
        self.assertIn({'kind': 'completed_tags', 'tags': ['Introduction'], 'count': 1, 'at': 'contract'}, a['requires'])
        self.assertEqual(a['description'], 'Pests again.\nBring a friend.')

    def test_blueprint_lists_its_pools(self):
        self.assertEqual(self.bp['BP_CRAFT_Widget']['pools'],
                         [{'pool': 'Pool_Main', 'weight': 1.0, 'pool_weight': 2, 'pool_size': 2}])

    def test_source_words(self):
        got = {k[len('BP_CRAFT_'):]: v['source'] for k, v in self.bp.items() if v['class'] == 'player'}
        self.assertEqual(got, {
            'Widget': 'contract', 'TwinA': 'contract', 'Broker': 'contract', 'EvContract': 'contract',
            'Gadget': 'default', 'Event': 'event',
            'Gated': 'gated', 'EvGated': 'gated', 'EvWip': 'gated', 'Plant': 'gated', 'Partial': 'gated',
            'PoolOnly': 'pool-only', 'TwinB': 'pool-only', 'Nfr': 'pool-only', 'Hnfr': 'pool-only', 'Hwip': 'pool-only',
            'Tflag': 'pool-only', 'Zero': 'pool-only', 'TempOff': 'pool-only', 'Temp': 'pool-only',
            'Orphan': 'none', 'Zthing': 'none', 'Noname_SCItem': 'none'})
        self.assertTrue(self.bp['BP_CRAFT_Gadget']['default'])

    def test_an_open_contract_outranks_a_gated_one(self):
        d = fixture_doc()
        gen = find(d, 'ContractGenerator.TestGen')
        main = [c for c in gen['generators'][0]['contracts'] if c['debugName'] == 'Test_Main'][0]
        main['contractResults']['contractResults'].append(
            {'_type': 'BlueprintRewards', 'missionResults': [True, False, False, False, False], 'chance': 1.0,
             'blueprintPool': 'BlueprintPoolRecord.Pool_Gated'})
        self.assertEqual(build(d)['blueprints']['BP_CRAFT_Gated']['source'], 'contract')

    def test_event_is_gated_when_its_feeding_contracts_are(self):
        d = fixture_doc()
        gen = find(d, 'ContractGenerator.TestGen')
        feed = [c for c in gen['generators'][0]['contracts'] if c['debugName'] == 'Test_Feed'][0]
        feed['required_active_scenarios'] = ['MissionScenario.Scen_Off']
        doc = build(d)
        self.assertEqual(doc['blueprints']['BP_CRAFT_Event']['source'], 'gated')
        self.assertEqual(doc['pools']['Pool_Event']['awards'][0]['fed_by']['ungated'], 0)

    def test_not_for_release_award_is_kept_and_flagged(self):
        a = self.doc['pools']['Pool_Nfr']['awards']
        self.assertEqual(len(a), 1)
        self.assertTrue(a[0]['not_for_release'])

    def test_scenario_gate_carries_enabled(self):
        a = self.doc['pools']['Pool_Gated']['awards'][0]
        self.assertEqual(a['scenarios'], [{'scenario': 'Scen_Off', 'name': 'Holiday_Scenario', 'enabled': False}])

    def test_resource_index(self):
        r = self.doc['resources']['Testium']
        self.assertEqual(r['ore'], 'Testium')
        self.assertEqual([(u['blueprint'], u['slot']) for u in r['uses']],
                         [('BP_CRAFT_Gadget', 'SHELL'), ('BP_CRAFT_Partial', 'SHELL'), ('BP_CRAFT_Plant', 'CORE'),
                          ('BP_CRAFT_Plant', 'PAIR'), ('BP_CRAFT_Widget', 'FRAME')])
        w = [u for u in r['uses'] if u['blueprint'] == 'BP_CRAFT_Widget'][0]
        self.assertEqual((w['amount'], w['unit'], w['stats'], w['no_effect']), (0.04, 'SCU', ['Strength'], []))
        g = [u for u in self.doc['resources']['Gemstone']['uses'] if u['blueprint'] == 'BP_CRAFT_Widget'][0]
        self.assertEqual((g['stats'], g['no_effect'], g['entity']), ([], ['Weight'], 'Harvestable_Gemstone'))
        self.assertIsNone(self.doc['resources']['Plainium']['ore'])

    def test_name_index(self):
        n = self.doc['names']
        self.assertEqual(n['Widget Rifle'], {'records': ['BP_CRAFT_Widget'], 'unique': True})
        self.assertEqual(n['Twin Core'], {'records': ['BP_CRAFT_TwinA', 'BP_CRAFT_TwinB'], 'unique': False})

    def test_ids(self):
        ids = [e['id'] for e in self.bp.values()]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(re.fullmatch(r'[a-z0-9_]+', i) for i in ids))
        self.assertEqual(self.bp['BP_CRAFT_Widget']['id'], 'widget')
        self.assertEqual(gc.make_ids({'BP_CRAFT_A': 0, 'a': 0}), {'BP_CRAFT_A': 'bp_craft_a', 'a': 'a'})

    def test_categories_keep_the_database_order(self):
        c = self.doc['categories']
        self.assertEqual([k for k, v in sorted(c.items(), key=lambda kv: kv[1]['order'])],
                         ['MissionItem', 'FPSWeapons', 'FPSArmours', 'VehicleComponentS1'])
        n = sum(1 for r in fixture_doc()['records'] if r['struct'] == 'CraftingBlueprintRecord'
                and (r['data']['blueprint'].get('category') or '').endswith('.FPSArmours'))
        self.assertEqual(c['FPSArmours']['blueprints'], n)

    def test_unknown_shape_is_reported(self):
        d = fixture_doc()
        slot = find(d, 'CraftingBlueprintRecord.BP_CRAFT_Orphan')['blueprint']['tiers'][0]['recipe']['costs']['mandatoryCost']['options'][0]
        slot['options'][0] = {'_type': 'CraftingCost_Mystery', 'context': []}
        doc = build(d)
        self.assertIn('BP_CRAFT_Orphan option: CraftingCost_Mystery', doc['_meta']['unhandled'])

    def test_split_description(self):
        self.assertEqual(gc.split_description('Size: 3\\nGrade: B\\n\\nText here.'), ({'Size': '3', 'Grade': 'B'}, 'Text here.'))
        self.assertEqual(gc.split_description('Just text: with a colon later.'), ({}, 'Just text: with a colon later.'))
        self.assertEqual(gc.split_description(''), ({}, ''))


class MoreShapes(unittest.TestCase):
    """The shapes the review of 2026-11-30 (T120) found untested."""

    @classmethod
    def setUpClass(cls):
        cls.doc = build()
        cls.bp = cls.doc['blueprints']
        cls.pools = cls.doc['pools']

    def award(self, pool, i=0):
        return self.pools[pool]['awards'][i]

    def test_additive_ranges(self):
        e = self.bp['BP_CRAFT_Plant']['tiers'][0]['slots'][0]['effects'][0]
        self.assertEqual(e['ranges'], [{'kind': 'additive', 'q0': 0, 'q1': 499, 'a0': -1, 'a1': -1},
                                       {'kind': 'additive', 'q0': 500, 'q1': 1000, 'a0': 0, 'a1': 1}])

    def test_multiplier_and_option_effects(self):
        o = self.bp['BP_CRAFT_Plant']['tiers'][0]['slots'][1]['options'][0]
        self.assertEqual(o['multiplier'], 1.15)
        self.assertEqual(o['effects'], [{'stat': 'GPP_Test_Weight', 'label': 'Weight', 'ranges': None}])
        u = [u for u in self.doc['resources']['Plainium']['uses'] if u['blueprint'] == 'BP_CRAFT_Plant' and u['slot'] == 'MIX']
        self.assertEqual(u[0]['no_effect'], ['Weight'])

    def test_choose_fewer_than_all_slots(self):
        t = self.bp['BP_CRAFT_Partial']['tiers'][0]
        self.assertEqual((t['choose'], len(t['slots'])), (2, 3))
        self.assertEqual(self.doc['_meta']['fill_some'], ['BP_CRAFT_Partial'])
        pair = self.bp['BP_CRAFT_Plant']['tiers'][0]['slots'][2]
        self.assertEqual((pair['choose'], len(pair['options'])), (2, 2))

    def test_craft_time_with_days_and_hours(self):
        self.assertEqual(self.bp['BP_CRAFT_Plant']['tiers'][0]['craft_s'], 86400 + 2 * 3600 + 3 * 60 + 4)

    def test_intro_contract_award(self):
        a = self.award('Pool_Weighted')
        self.assertEqual((a['list'], a['contract'], a['chance'], a['on'], a['once']),
                         ('introContracts', 'Test_Intro', 0.25, ['InProgress'], True))
        self.assertEqual(a['standing']['max'], {'rank': 'Rank1', 'name': 'Junior', 'value': 100})
        self.assertEqual(a['systems'], ['Beta'])                       # from the location tag only
        rep = [r for r in a['requires'] if r['kind'] == 'reputation'][0]
        self.assertEqual((rep['exclude'], rep['faction'], rep['min']['value']), (True, 'Test Guild', 0))
        self.assertEqual([s['scenario'] for s in a['scenarios']], ['Scen_On2', 'Scen_Off2'])   # generator, handler

    def test_on_names_and_enum(self):
        self.assertEqual(self.award('Pool_Main')['on'], ['Completed'])
        self.assertEqual(self.doc['_meta']['enums']['EMissionResult'][:2], ['Completed', 'InProgress'])

    def test_handler_flags_are_carried(self):
        self.assertTrue(self.award('Pool_Hnfr')['not_for_release'])
        self.assertTrue(self.award('Pool_Hwip')['work_in_progress'])
        t = self.award('Pool_Temp')
        self.assertEqual((t['kind'], t['contract'], t['not_for_release']), ('temporary', 'Test_HNfr', True))

    def test_readings_close_a_source(self):
        self.assertTrue(self.award('Pool_Tflag')['template_not_for_release'])
        self.assertEqual(self.award('Pool_Tflag')['template'], 'FlaggedTmpl')
        self.assertEqual(self.award('Pool_Zero')['max_instances'], 0)
        self.assertIs(self.award('Pool_TempOff')['enabled'], False)
        for n in ('Tflag', 'Zero', 'TempOff'):
            self.assertEqual(self.bp['BP_CRAFT_' + n]['source'], 'pool-only', n)
        self.assertFalse(self.award('Pool_Main')['template_not_for_release'])

    def contracts_of(self, d, gen, handler_index=None):
        g = find(d, 'ContractGenerator.' + gen)['generators']
        hs = g if handler_index is None else [g[handler_index]]
        return {c['debugName']: c for h in hs for key in ('contracts', 'introContracts') for c in h.get(key) or []}

    def test_temporary_award_carries_the_handler_wip_flag(self):
        d = fixture_doc()
        c = self.contracts_of(d, 'TestGen2')['Test_HWip']
        c['paramOverrides']['modifierOverrides'] = [{'_type': 'MissionModifier_TemporaryBlueprint', 'modifierName': 't',
                                                     'enabled': True, 'blueprintPool': 'BlueprintPoolRecord.Pool_Empty'}]
        doc = build(d)
        t = [a for a in doc['pools']['Pool_Empty']['awards'] if a['kind'] == 'temporary'][0]
        self.assertTrue(t['work_in_progress'])
        self.assertEqual(doc['blueprints']['BP_CRAFT_PoolOnly']['source'], 'pool-only')

    def test_temporary_award_waits_on_its_scenarios(self):
        d = fixture_doc()
        c = self.contracts_of(d, 'TestGen2')['Test_Intro']
        c['paramOverrides']['modifierOverrides'] = [{'_type': 'MissionModifier_TemporaryBlueprint', 'modifierName': 't',
                                                     'enabled': True, 'blueprintPool': 'BlueprintPoolRecord.Pool_Empty'}]
        doc = build(d)
        t = [a for a in doc['pools']['Pool_Empty']['awards'] if a['kind'] == 'temporary'][0]
        self.assertIn('Scen_Off2', [s['scenario'] for s in t['scenarios']])
        self.assertEqual(doc['blueprints']['BP_CRAFT_PoolOnly']['source'], 'gated')

    def test_an_event_fed_only_by_a_flagged_template_is_gated(self):
        d = fixture_doc()
        self.contracts_of(d, 'TestGen')['Test_Feed']['template'] = 'ContractTemplate.FlaggedTmpl'
        doc = build(d)
        self.assertEqual(doc['pools']['Pool_Event']['awards'][0]['fed_by']['released'], 0)
        self.assertEqual(doc['blueprints']['BP_CRAFT_Event']['source'], 'gated')

    def test_broker_title(self):
        self.assertEqual(self.award('Pool_Broker')['title'], 'Broker job')

    def test_location_requirement(self):
        """A ContractPrerequisite_Location is a `location` entry in `requires`, with its place's name and
        level, and adds its place's system (review T120: no test held the entry)."""
        d = fixture_doc()
        self.assertEqual((self.award('Pool_Broker')['requires'], self.award('Pool_Broker')['systems']), ([], []))
        d['labels']['loc_planety'] = 'Planet Y'
        find(d, 'StarMapObject.PlanetY')['name'] = '@loc_planety'
        self.contracts_of(d, 'TestGen2')['Test_Broker']['additionalPrerequisites'] = [{'_type': 'ContractPrerequisite_Location',
                                         'locationAvailable': 'StarMapObject.PlanetY'}]
        a = build(d)['pools']['Pool_Broker']['awards'][0]
        self.assertEqual(a['requires'], [{'kind': 'location', 'location': 'PlanetY', 'name': 'Planet Y', 'at': 'contract'}])
        self.assertEqual(a['systems'], ['Beta'])

    def test_missing_title_is_null(self):
        d = fixture_doc()
        gen = find(d, 'ContractGenerator.TestGen')
        g = [c for c in gen['generators'][0]['contracts'] if c['debugName'] == 'Test_Gated'][0]
        g['paramOverrides']['stringParamOverrides'][0]['value'] = '@no_such_key'
        self.assertIsNone(build(d)['pools']['Pool_Gated']['awards'][0]['title'])

    def test_event_tiers(self):
        tiers = sorted((a['tier'], a['min_points']) for p in ('Pool_Event', 'Pool_EvContract')
                       for a in self.pools[p]['awards'] if a['kind'] == 'event_tier')
        self.assertEqual(tiers, [(1, 500), (2, 900)])
        self.assertEqual(self.award('Pool_EvGated')['scenario']['enabled'], False)
        self.assertEqual(self.award('Pool_EvWip')['fed_by']['released'], 0)

    def test_pool_weights(self):
        p = self.pools['Pool_Weighted']
        self.assertEqual((p['pool_weight'], p['pool_size']), (3, 2))
        self.assertEqual(self.bp['BP_CRAFT_Plant']['pools'], [{'pool': 'Pool_Weighted', 'weight': 2.5, 'pool_weight': 3,
                                                               'pool_size': 2}])

    def test_missing_entity_and_missing_name(self):
        g = self.bp['BP_CRAFT_Ghost']['item']
        self.assertEqual((g['missing'], g['name'], g['name_src']), (True, 'Ghost', 'record'))
        n = self.bp['BP_CRAFT_Noname_SCItem']
        self.assertEqual((n['class'], n['item']['name'], n['item']['name_src']), ('player', 'Noname', 'record'))
        self.assertEqual(self.bp['BP_CRAFT_Widget']['item']['name_src'], 'game')
        self.assertNotIn('Noname', self.doc['names'])
        self.assertNotIn('Ghost', self.doc['names'])
        self.assertTrue(all(e['item']['name'] for e in self.bp.values() if e['item']))

    def test_names_put_player_items_first(self):
        self.assertEqual(self.doc['names']['Template Thing'], {'records': ['BP_CRAFT_Zthing', 'BP_CRAFT_Tmpl'], 'unique': False})

    def test_player_blueprint_count(self):
        r = self.doc['resources']['Plainium']
        players = {u['blueprint'] for u in r['uses'] if self.bp[u['blueprint']]['class'] == 'player'}
        self.assertEqual(r['player_blueprints'], len(players))
        self.assertLess(r['player_blueprints'], r['blueprints'])

    def test_scmdb_awards_only_where_the_game_has_none(self):
        doc = build(scmdb={'source': 'S', 'awards': {'Pool_Main': [{'kind': 'contract', 'contract': 'X'}]}})
        self.assertEqual({a['src'] for a in doc['pools']['Pool_Main']['awards']}, {'game'})

    def test_generator_hash_is_the_script(self):
        self.assertEqual(gc.GENERATOR_HASH, hashlib.sha256(gc.text_bytes(gc.__file__)).hexdigest()[:12])

    def test_read_enums(self):
        buf = bytearray(160)
        counts = [0] * 26
        counts[2], counts[23] = 1, 2                     # one enum, two enum options
        struct.pack_into('<26i', buf, 16, *counts)
        struct.pack_into('<iHH', buf, 120, 5, 2, 0)      # name at blob 5, 2 values from option 0
        struct.pack_into('<ii', buf, 132, 10, 20)        # options end where the text table starts (140)
        names = {5: 'EMissionResult', 10: 'Completed', 20: 'InProgress'}

        class Dc:
            B, text0 = bytes(buf), 140

            @staticmethod
            def blob(off):
                return names[off]
        self.assertEqual(gc.read_enums(Dc), {'EMissionResult': ['Completed', 'InProgress']})


class ScmdbMerge(unittest.TestCase):
    def test_extract_keeps_pools_without_game_award_and_build_marks_them_ref(self):
        game = build()
        merged = {'version': 'x.y-live.1',
                  'blueprintPools': {'g1': {'name': 'Pool_Empty'}},
                  'contracts': [{'debugName': 'Scm_A', 'debugNames': ['Scm_A', 'Scm_B'], 'title': 'Fetch it',
                                 'contractorName': 'Someone', 'systems': ['Alpha'],
                                 'minStanding': {'name': 'Junior', 'minReputation': 100},
                                 'blueprintRewards': [{'blueprintPool': 'g1', 'chance': 1, 'trigger': 'complete'}]},
                                {'debugName': 'Test_Main', 'title': 'x',
                                 'blueprintRewards': [{'poolName': 'Pool_Main', 'chance': 1}]}]}
        extract, _all = gc.scmdb_extract(merged, game, 'SCMDB x.y-live.1, fetched 2000-01-01', '2000-01-01')
        self.assertEqual(sorted(extract['awards']), ['Pool_Empty'])          # Pool_Main has a game award
        self.assertEqual([a['contract'] for a in extract['awards']['Pool_Empty']], ['Scm_A', 'Scm_B'])
        doc = build(scmdb=extract)
        aw = doc['pools']['Pool_Empty']['awards']
        self.assertEqual({(a['src'], a['ref']) for a in aw}, {('ref', 'SCMDB x.y-live.1, fetched 2000-01-01')})
        self.assertEqual(doc['blueprints']['BP_CRAFT_PoolOnly']['source'], 'contract')
        self.assertTrue(doc['blueprints']['BP_CRAFT_PoolOnly']['source_ref'])
        self.assertNotIn('source_ref', doc['blueprints']['BP_CRAFT_Widget'])

    DIFFER = re.compile(r'awarding contracts differ: (\S+): game-only released (\[.*?\]); '
                        r'game-only not released (\[.*?\]); SCMDB-only (\[.*?\])$')

    def test_compare_sorts_game_only_contracts_by_the_release_rule(self):
        """`compare` files a contract SCMDB does not name as released or not by award_open's rule: a
        flagged template, max_instances 0 and a work-in-progress handler are not released (review T120:
        the old rule looked at not_for_release alone, and no test held it)."""
        game = build()
        scmdb = {'Pool_Main': [{'contract': 'Test_Main'}],          # matched: no line
                 'Pool_Broker': [{'contract': 'Test_Broker_2'}],    # a sub-contract, folded into its parent
                 'Pool_Empty': [{'contract': 'Scm_Only'}]}
        lines = gc.compare(game, {}, None, scmdb)
        got = {}
        for ln in lines:
            m = self.DIFFER.match(ln)
            if m:
                got[m.group(1)] = tuple(ast.literal_eval(g) for g in m.groups()[1:])
        self.assertEqual(got, {
            'Pool_EvContract': (['Test_Main'], [], []),
            'Pool_Gated': (['Test_Gated'], [], []),                 # gated is still released
            'Pool_Weighted': (['Test_Intro'], [], []),
            'Pool_Nfr': ([], ['Test_Nfr'], []),
            'Pool_Hnfr': ([], ['Test_HNfr'], []),
            'Pool_Hwip': ([], ['Test_HWip'], []),
            'Pool_Tflag': ([], ['Test_TFlag'], []),
            'Pool_Zero': ([], ['Test_Zero'], []),
            'Pool_Empty': ([], [], ['Scm_Only'])})
        self.assertIn('awarding contracts compared per pool (sub-contracts folded into their parent): %d pools, '
                      'differing: 9' % len(game['pools']), lines)


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / 'ref' / 'blueprints.json'
        self.recs = self.tmp / 'records.json'
        shutil.copy(RECORDS, self.recs)
        self.args = ['build', '--fixture', str(self.recs), '--ores', str(ORES), '--scmdb', str(self.tmp / 'none.json'),
                     '--out', str(self.out)]

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_build_twice_is_byte_identical_and_check_says_current(self):
        self.assertEqual(run(self.args)[0], 0)
        first = self.out.read_bytes()
        self.assertEqual(run(self.args)[0], 0)
        self.assertEqual(self.out.read_bytes(), first)
        self.assertEqual(run(self.args + ['--check'])[0], 0)
        self.assertFalse(list(self.out.parent.glob('.*.tmp')))

    def test_check_fails_and_writes_nothing_when_the_table_would_change(self):
        run(self.args)
        before = self.out.read_bytes()
        d = json.loads(self.recs.read_text(encoding='utf-8'))
        opt = find(d, 'CraftingBlueprintRecord.BP_CRAFT_Gated')['blueprint']['tiers'][0]['recipe']['costs']['mandatoryCost']['options'][0]['options'][0]
        opt['quantity']['standardCargoUnits'] = 0.05
        self.recs.write_text(json.dumps(d), encoding='utf-8')
        code, text = run(self.args + ['--check'])
        self.assertEqual(code, 1)
        self.assertIn('would change', text)
        self.assertEqual(self.out.read_bytes(), before)

    def test_check_fails_when_the_file_is_missing(self):
        self.assertEqual(run(self.args + ['--check'])[0], 1)
        self.assertFalse(self.out.exists())

    def test_an_unchanged_rebuild_keeps_the_old_date(self):
        run(self.args)
        text = self.out.read_text(encoding='utf-8').replace('"generated": "%s"' % gc.TODAY, '"generated": "2000-01-02"')
        self.out.write_text(text, encoding='utf-8', newline='\n')
        self.assertEqual(run(self.args + ['--check'])[0], 0)
        run(self.args)
        self.assertIn('"generated": "2000-01-02"', self.out.read_text(encoding='utf-8'))

    def test_check_follows_the_scmdb_extract(self):
        ext = self.tmp / 'scmdb.json'
        ext.write_text(json.dumps({'source': 'S', 'awards': {'Pool_Main': [{'contract': 'A'}]}}), encoding='utf-8')
        args = self.args[:]
        args[args.index('--scmdb') + 1] = str(ext)
        self.assertEqual(run(args)[0], 0)
        self.assertEqual(run(args + ['--check'])[0], 0)
        # awards for a pool the game already covers are not used; only the extract's text changed
        ext.write_text(json.dumps({'source': 'S', 'awards': {'Pool_Main': [{'contract': 'B'}]}}), encoding='utf-8')
        self.assertEqual(run(args + ['--check'])[0], 1)

    def test_a_leftover_temporary_file_is_swept(self):
        run(self.args)
        left = self.out.parent / ('.%s.99999.tmp' % self.out.name)
        left.write_text('half', encoding='utf-8')
        odd = self.out.parent / ('.%s.x1.tmp' % self.out.name)
        odd.write_text('not a name write_atomic makes', encoding='utf-8')
        run(self.args + ['--check'])
        self.assertTrue(left.exists())                 # --check writes and removes nothing
        run(self.args)
        self.assertFalse(left.exists())
        self.assertTrue(odd.exists())

    def test_a_live_runs_temporary_file_survives_another_runs_sweep(self):
        """Two runs at once (review T120): a temporary file whose pid is a running process may be that
        run's write in progress, so another run's sweep leaves it; once that process has ended it goes."""
        run(self.args)
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        try:
            live = self.out.parent / ('.%s.%d.tmp' % (self.out.name, child.pid))
            live.write_text('a write in progress', encoding='utf-8')
            run(self.args)
            self.assertTrue(live.exists())
        finally:
            child.kill()                               # the test's own child, through its own handle
            child.wait(30)
        run(self.args)
        self.assertFalse(live.exists())

    def test_a_process_table_that_cannot_be_read_sweeps_nothing(self):
        if os.name == 'nt':
            run(self.args)
            left = self.out.parent / ('.%s.99999.tmp' % self.out.name)
            left.write_text('half', encoding='utf-8')
            with mock.patch.object(gc, 'process_ids', return_value=None):
                run(self.args)
            self.assertTrue(left.exists())
        with mock.patch.object(gc.os, 'name', 'nt'):
            self.assertTrue(gc.pid_running(99999, None))
            self.assertFalse(gc.pid_running(99999, {4, 8}))
            self.assertTrue(gc.pid_running(8, {4, 8}))

    def test_pid_running_off_windows_asks_with_signal_0(self):
        with mock.patch.object(gc.os, 'name', 'posix'):
            for effect, alive in ((ProcessLookupError, False), (PermissionError, True), (None, True)):
                with mock.patch.object(gc.os, 'kill', side_effect=effect) as kill:
                    self.assertIs(gc.pid_running(99999), alive, effect)
                    kill.assert_called_once_with(99999, 0)

    def test_write_keeps_the_old_file_when_the_rename_fails(self):
        self.out.parent.mkdir(parents=True)
        self.out.write_text('old', encoding='utf-8')
        with mock.patch.object(gc.os, 'replace', side_effect=PermissionError('held')), \
                mock.patch.object(gc.time, 'sleep'):
            with self.assertRaises(PermissionError):
                gc.write_atomic(self.out, 'new')
        self.assertEqual(self.out.read_text(encoding='utf-8'), 'old')
        self.assertFalse(list(self.out.parent.glob('.*.tmp')))

    def test_a_failed_temporary_write_leaves_nothing(self):
        real = Path.write_bytes

        def half(path, data):
            real(path, data[:3])
            raise OSError('disk full')
        with mock.patch.object(Path, 'write_bytes', half):
            with self.assertRaises(OSError):
                gc.write_atomic(self.out, 'new text')
        self.assertFalse(list(self.out.parent.glob('.*.tmp')))
        self.assertFalse(self.out.exists())

    def test_a_wrong_p4k_is_one_line(self):
        args = ['build', '--p4k', str(self.tmp / 'nope' / 'Data.p4k'), '--ores', str(ORES), '--out', str(self.out)]
        with self.assertRaises(SystemExit) as cm:
            run(args)
        self.assertIn('Data.p4k not found', str(cm.exception.code))
        self.assertIn(str(self.tmp / 'nope' / 'Data.p4k'), str(cm.exception.code))
        self.assertIn('SCDASH_LIVE', str(cm.exception.code), 'the other way to name the game')

    def test_a_missing_ores_table_stops_the_run(self):
        args = self.args[:]
        args[args.index('--ores') + 1] = str(self.tmp / 'no_ores.json')
        with self.assertRaises(SystemExit) as cm:
            run(args)
        self.assertIn('ores table not found', str(cm.exception.code))
        with self.assertRaises(SystemExit):
            run(args + ['--check'])
        self.assertFalse(self.out.exists())

    def test_output_layout(self):
        run(self.args)
        lines = self.out.read_text(encoding='utf-8').split('\n')
        self.assertEqual(lines[0], '{')
        self.assertIn('  "blueprints": {', lines)
        start = lines.index('  "blueprints": {')
        self.assertTrue(lines[start + 1].startswith('    "BP_CRAFT_Broker": {"id": "broker"'))
        json.loads('\n'.join(lines))


# =========================================================================== the dashboard's crafting table
def fixture_ores(**more):
    ores = json.loads(ORES.read_text(encoding='utf-8'))['ores']
    ores.update(more)
    return ores


def build_with(ores, records_doc=None):
    """The catalog built from the fixture's records (or a changed copy) with another ores table."""
    tmp = Path(tempfile.mkdtemp())
    try:
        p = RECORDS
        if records_doc is not None:
            p = tmp / 'records.json'
            p.write_text(json.dumps(records_doc), encoding='utf-8')
        return gc.Builder(gc.FixtureSource(p), ores, None).build()
    finally:
        shutil.rmtree(tmp)


def use(bp, item, slot, amount, stats=(), cls='player', unit='SCU'):
    return {'blueprint': bp, 'item': item, 'class': cls, 'slot': slot, 'amount': amount, 'unit': unit,
            'min_quality': 0, 'stats': list(stats), 'no_effect': []}


def set_resource(node, slot, old, new, inside=False):
    """In a copy of a fixture record, point the options of recipe slot `slot` that take `old` at `new`."""
    if isinstance(node, dict):
        inside = inside or (node.get('nameInfo') or {}).get('debugName') == slot
        if inside and node.get('resource') == old:
            node['resource'] = new
        for v in node.values():
            set_resource(v, slot, old, new, inside)
    elif isinstance(node, list):
        for v in node:
            set_resource(v, slot, old, new, inside)


def tiny_catalog(uses, categories, ore='Xite'):
    """A hand-made catalog with one resource, for the rules the fixture does not reach."""
    return {'_meta': {'build': '0.0.0.1', 'change': '1'},
            'blueprints': {bp: {'category': cat} for bp, cat in categories.items()},
            'resources': {'Ore_X': {'ore': ore, 'uses': uses}}}


class CraftingTable(unittest.TestCase):
    """NP-R29, NP-R36: the per-ore figures, worked out by hand from the fixture's records."""

    @classmethod
    def setUpClass(cls):
        cls.cat = build()
        cls.t = gc.crafting_table(cls.cat, fixture_ores())

    def test_testium_by_hand(self):
        # Testium's uses, all of player blueprints: Gadget (VehicleComponentS1) SHELL 1.5 SCU, no stat;
        # Partial (FPSArmours) SHELL 0.01, no stat; Plant (VehicleComponentS1) CORE 0.3 Strength and
        # PAIR 0.01 no stat; Widget (FPSWeapons) FRAME 0.04 Strength. So 4 blueprints: ship components 2
        # (Gadget, Plant), then armor 1 and personal weapons 1 (a tie, by name); Strength moved in 2
        # (Plant, Widget); 3 take it in a slot where quality moves nothing (Gadget, Partial, Plant's PAIR);
        # top three by amount: Gadget 1.5, Plant once with its larger 0.3 (CORE), Widget 0.04; Partial
        # (0.01) is fourth and cut.
        self.assertEqual(self.t['ores']['Testium'], {
            'blueprints': 4,
            'kinds': [{'kind': 'ship components', 'count': 2}, {'kind': 'armor', 'count': 1},
                      {'kind': 'personal weapons', 'count': 1}],
            'stats': ['Strength'],
            'no_effect': 3,
            'top': [{'item': 'Gadget Drive', 'slot': 'SHELL', 'amount': 1.5, 'unit': 'SCU'},
                    {'item': 'Plant Piece', 'slot': 'CORE', 'amount': 0.3, 'unit': 'SCU'},
                    {'item': 'Widget Rifle', 'slot': 'FRAME', 'amount': 0.04, 'unit': 'SCU'}]})

    def test_gemstone_by_hand(self):
        # Gemstone: Partial (FPSArmours) SHELL 0.01 SCU; Widget (FPSWeapons) STONE 3, a count (an item
        # cost). Neither slot has a stat with a range (Widget's Weight is listed with a null range).
        self.assertEqual(self.t['ores']['Gemstone'], {
            'blueprints': 2,
            'kinds': [{'kind': 'armor', 'count': 1}, {'kind': 'personal weapons', 'count': 1}],
            'stats': [],
            'no_effect': 2,
            'top': [{'item': 'Widget Rifle', 'slot': 'STONE', 'amount': 3, 'unit': 'count'},
                    {'item': 'Partial Piece', 'slot': 'SHELL', 'amount': 0.01, 'unit': 'SCU'}]})

    def test_only_player_blueprints_count(self):
        # Named as an ore here, Plainium is taken by 24 blueprints in the fixture: BP_CRAFT_Mission
        # (mission, MissionItem, 2.0 SCU of it), BP_CRAFT_Ghost (other) and BP_CRAFT_Tmpl (other,
        # FPSWeapons) do not count. That leaves 21: 20 FPSArmours and Plant (VehicleComponentS1). No slot
        # of them has a stat. Top: Plant once with its larger 0.1 (MIX), then the 0.02s by item name.
        # Counted, the mission blueprint would head `top` and add a MissionItem kind; Tmpl a
        # "personal weapons" one.
        ores = fixture_ores(Plainium={'resource': 'Plainium'})
        cat = build_with(ores)
        self.assertEqual(cat['resources']['Plainium']['blueprints'], 24)
        t = gc.crafting_table(cat, ores)
        self.assertEqual(t['ores']['Plainium'], {
            'blueprints': 21,
            'kinds': [{'kind': 'armor', 'count': 20}, {'kind': 'ship components', 'count': 1}],
            'stats': [],
            'no_effect': 21,
            'top': [{'item': 'Plant Piece', 'slot': 'MIX', 'amount': 0.1, 'unit': 'SCU'},
                    {'item': 'Broker Piece', 'slot': 'SHELL', 'amount': 0.02, 'unit': 'SCU'},
                    {'item': 'EvContract Piece', 'slot': 'SHELL', 'amount': 0.02, 'unit': 'SCU'}]})
        self.assertEqual(t['_meta']['unmapped_kinds'], [])
        self.assertEqual(t['_meta']['not_ores'], [])
        self.assertEqual(t['ores']['Plainium']['blueprints'], cat['resources']['Plainium']['player_blueprints'])
        self.assertEqual(t['_meta']['counts'], {'ores': 3, 'uses': 29})     # 4 + 2 + 1 Testium/Gemstone, 22 here

    def test_top_names_an_item_once(self):
        # Two blueprints make "Twin Core" (TwinA, TwinB); given 0.5 and 0.4 SCU of Plainium, the item is
        # named once, with 0.5, and the next item moves up.
        d = fixture_doc()
        for name, q in (('BP_CRAFT_TwinA', 0.5), ('BP_CRAFT_TwinB', 0.4)):
            opt = find(d, 'CraftingBlueprintRecord.' + name)['blueprint']['tiers'][0]['recipe']['costs']['mandatoryCost']['options'][0]['options'][0]
            opt['quantity']['standardCargoUnits'] = q
        ores = fixture_ores(Plainium={'resource': 'Plainium'})
        t = gc.crafting_table(build_with(ores, d), ores)
        top = t['ores']['Plainium']['top']
        self.assertEqual([(x['item'], x['amount']) for x in top],
                         [('Twin Core', 0.5), ('Plant Piece', 0.1), ('Broker Piece', 0.02)])
        for ore, e in list(t['ores'].items()) + list(self.t['ores'].items()):
            items = [x['item'] for x in e['top']]
            self.assertEqual(len(items), len(set(items)), ore)

    def test_kind_words(self):
        self.assertEqual(gc.kind_word('FPSArmours'), ('armor', True))
        self.assertEqual(gc.kind_word('FPSWeapons'), ('personal weapons', True))
        self.assertEqual(gc.kind_word('Utility'), ('gadgets', True))      # new in 5.0: the MaxLift, the mining gadgets
        self.assertEqual(gc.kind_word('VehicleWeaponsS1'), ('ship weapons', True))
        self.assertEqual(gc.kind_word('VehicleWeaponsS12'), ('ship weapons', True))
        self.assertEqual(gc.kind_word('VehicleComponentS0'), ('ship components', True))
        self.assertEqual(gc.kind_word('VehicleComponentSX'), ('VehicleComponentSX', False))
        self.assertEqual(gc.kind_word('FPSGadgets'), ('FPSGadgets', False))

    def test_an_unmapped_category_keeps_its_name_and_is_listed(self):
        cat = tiny_catalog([use('A', 'Gizmo', 'S', 1), use('B', 'Gun', 'S', 1), use('C', 'Rack', 'S', 1)],
                           {'A': 'FPSGadgets', 'B': 'VehicleWeaponsS9', 'C': 'FPSGadgets'})
        t = gc.crafting_table(cat, {})
        self.assertEqual(t['ores']['Xite']['kinds'], [{'kind': 'FPSGadgets', 'count': 2}, {'kind': 'ship weapons', 'count': 1}])
        self.assertEqual(t['_meta']['unmapped_kinds'], ['FPSGadgets'])

    def test_an_item_with_no_name_is_never_in_top(self):
        # Plan T277 §4.10 round 4: the next item by amount takes its place; with none named, top is empty
        # (worded null). The catalog gives a player item with no English name one made from its record
        # (the fixture's 'Noname'), so an empty name comes only from a catalog made by hand, as here.
        cat = tiny_catalog([use('A', '', 'S', 9), use('B', None, 'S', 8), use('C', 'Named', 'S', 1)],
                           dict.fromkeys('ABC', 'FPSArmours'))
        e = gc.crafting_table(cat, {})['ores']['Xite']
        self.assertEqual([x['item'] for x in e['top']], ['Named'])
        self.assertEqual(e['blueprints'], 3, 'the blueprint still counts')
        cat = tiny_catalog([use('A', '', 'S', 9)], {'A': 'FPSArmours'})
        self.assertEqual(gc.crafting_table(cat, {})['ores']['Xite']['top'], [])

    def test_an_item_named_from_its_record_is_never_in_top(self):
        # The lead's ruling (2026-12-05): an item with no English name, which the catalog names from its
        # record (name_src 'record': the fixture's BP_CRAFT_Noname_SCItem, item 'Noname'), counts as no
        # name. In a copy of the fixture it takes 0.9 SCU of Plainium, the most of any: it stays out of
        # top, and still counts among the blueprints.
        d = fixture_doc()
        opt = find(d, 'CraftingBlueprintRecord.BP_CRAFT_Noname_SCItem')['blueprint']['tiers'][0]['recipe']['costs']['mandatoryCost']['options'][0]['options'][0]
        opt['quantity']['standardCargoUnits'] = 0.9
        ores = fixture_ores(Plainium={'resource': 'Plainium'})
        cat = build_with(ores, d)
        self.assertEqual(cat['blueprints']['BP_CRAFT_Noname_SCItem']['item']['name_src'], 'record')
        e = gc.crafting_table(cat, ores)['ores']['Plainium']
        self.assertEqual([x['item'] for x in e['top']], ['Plant Piece', 'Broker Piece', 'EvContract Piece'])
        self.assertEqual(e['blueprints'], 21)

    def test_an_ore_with_two_resources_counts_a_blueprint_once(self):
        # Plan T277 §4.10 round 4. In a copy of the fixture, Plant's PAIR slot takes Ore_Testium (the raw
        # resource ores.json names for Testium) instead of Testium, so Plant takes both of the ore's
        # resources: per resource 4 and 1 player blueprints, but 4 distinct blueprints, and Plant is
        # named once in top with its larger 0.3 (CORE).
        d = fixture_doc()
        set_resource(find(d, 'CraftingBlueprintRecord.BP_CRAFT_Plant'), 'PAIR', 'ResourceType.Testium',
                     'ResourceType.Ore_Testium')
        cat = build(d)
        self.assertEqual({k: r['player_blueprints'] for k, r in cat['resources'].items() if r['ore'] == 'Testium'},
                         {'Ore_Testium': 1, 'Testium': 4})
        e = gc.crafting_table(cat, fixture_ores())['ores']['Testium']
        self.assertEqual(e['blueprints'], 4)
        self.assertEqual(e['kinds'][0], {'kind': 'ship components', 'count': 2})
        self.assertEqual([(x['item'], x['amount']) for x in e['top']],
                         [('Gadget Drive', 1.5), ('Plant Piece', 0.3), ('Widget Rifle', 0.04)])

    def test_kinds_most_first_ties_by_name_whatever_the_order_they_come_in(self):
        # Review T288 F3: the blueprints arrive personal weapons (A), armor (B), then two ship components
        # (C, D); the table lists ship components 2 first, then the tie armor / personal weapons by name.
        cat = tiny_catalog([use('A', 'Gun', 'S', 1), use('B', 'Hat', 'S', 1), use('C', 'Fan', 'S', 1),
                            use('D', 'Pump', 'S', 1)],
                           {'A': 'FPSWeapons', 'B': 'FPSArmours', 'C': 'VehicleComponentS1', 'D': 'VehicleComponentS2'})
        self.assertEqual(gc.crafting_table(cat, {})['ores']['Xite']['kinds'],
                         [{'kind': 'ship components', 'count': 2}, {'kind': 'armor', 'count': 1},
                          {'kind': 'personal weapons', 'count': 1}])

    def test_stats_are_counted_per_blueprint_most_first_at_most_four(self):
        # per blueprint: A {a, b, c} (two uses, a in both: counted once), B {b, c, d}, C {c, d, e}, D {e}
        # -> c 3, then b, d and e 2 each (by name), a 1 is the fifth and cut
        cat = tiny_catalog([use('A', 'I1', 'S1', 1, 'abc'), use('A', 'I1', 'S2', 1, 'a'), use('B', 'I2', 'S', 1, 'bcd'),
                            use('C', 'I3', 'S', 1, 'cde'), use('D', 'I4', 'S', 1, 'e'), use('E', 'I5', 'S', 1)],
                           dict.fromkeys('ABCDE', 'FPSArmours'))
        e = gc.crafting_table(cat, {})['ores']['Xite']
        self.assertEqual(e['stats'], ['c', 'b', 'd', 'e'])
        self.assertEqual(e['no_effect'], 1)                     # E only: A's second slot moves a

    def test_top_ties_and_amounts_it_cannot_rank(self):
        # equal amounts go by item name; within one item the larger amount, then the slot name; an amount
        # that is no number is not ranked; the unit is carried as stored
        cat = tiny_catalog([use('A', 'Zed', 'S2', 2), use('A', 'Zed', 'S1', 2), use('B', 'Alpha', 'S', 2),
                            use('C', 'Nil', 'S', None), use('D', 'Gem', 'S', 7, unit='count')],
                           dict.fromkeys('ABCD', 'FPSArmours'))
        top = gc.crafting_table(cat, {})['ores']['Xite']['top']
        self.assertEqual([(x['item'], x['slot'], x['amount'], x['unit']) for x in top],
                         [('Gem', 'S', 7, 'count'), ('Alpha', 'S', 2, 'SCU'), ('Zed', 'S1', 2, 'SCU')])

    def test_an_ore_no_player_blueprint_takes_has_no_entry(self):
        cat = tiny_catalog([use('A', 'Crate', 'S', 1, cls='mission')], {'A': 'MissionItem'})
        t = gc.crafting_table(cat, {})
        self.assertEqual(t['ores'], {})
        self.assertEqual(t['_meta']['unmapped_kinds'], [])

    def test_meta(self):
        m = self.t['_meta']
        self.assertEqual(list(m), ['build', 'change', 'generated', 'generator', 'inputs', 'generated_by', 'lookup',
                                   'counts', 'unmapped_kinds', 'not_ores'])
        self.assertEqual((m['build'], m['change']), (self.cat['_meta']['build'], self.cat['_meta']['change']))
        self.assertEqual((m['generated'], m['generator']), (gc.TODAY, gc.GENERATOR_HASH))
        self.assertEqual(m['inputs'], gc.ore_names_hash(fixture_ores()))
        self.assertIn('guide_catalog.py dashboard', m['generated_by'])
        self.assertEqual(m['counts'], {'ores': 2, 'uses': 7})
        self.assertEqual(m['not_ores'], ['Plainium'])
        self.assertEqual(list(self.t), ['_meta', 'ores'])

    def test_inputs_follow_names_and_resources_only(self):
        ores = fixture_ores()
        h = gc.ore_names_hash(ores)
        more = copy.deepcopy(ores)
        more['Testium']['refined'] = 'Something else'
        self.assertEqual(gc.ore_names_hash(more), h, 'a field the table does not use')
        more['Testium']['resource'] = 'Ore_Other'
        self.assertNotEqual(gc.ore_names_hash(more), h)
        self.assertNotEqual(gc.ore_names_hash(fixture_ores(Newite={'resource': 'Newite'})), h)

    def test_the_catalog_is_not_changed(self):
        cat = build_with(fixture_ores(Plainium={'resource': 'Plainium'}))
        before = gc.dump(cat)
        gc.crafting_table(cat, fixture_ores(Plainium={'resource': 'Plainium'}))
        self.assertEqual(gc.dump(cat), before)


def masked(text):
    """A build's text with its two run-dependent fields fixed: `generated` (the date) and `generator` (the
    hash of this tool's own text, which moves with any edit to it, by design)."""
    text = re.sub(r'"generator": "[0-9a-f]{12}"', '"generator": "-"', text, count=1)
    return re.sub(r'"generated": "\d{4}-\d{2}-\d{2}"', '"generated": "-"', text, count=1)


class CraftingCli(unittest.TestCase):
    """NP-R28, NP-R31, NP-R36: the `dashboard` command, and `build` left as it was."""

    # sha256 of `build --fixture` on the fixture (no SCMDB extract), masked(), as the tool wrote it at
    # commit 47aa7a1, before the `dashboard` command existed (T284). Re-pin only on purpose, when a
    # change to `build` or to the fixture is meant to change what build writes. Re-pinned on 2026-12-15 at
    # the rename to guide_catalog.py: the only lines that moved are the two naming the tool (generated_by)
    # and the extract's path (sources.ref); every other byte as at 47aa7a1 (was bbd99663...ff00c6).
    BUILD_PIN = 'b98d0221c7f01e7346870f20215a60e127a27327c7bec03405d035b6a72b4db0'

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / 'reference' / 'crafting.json'
        self.recs = self.tmp / 'records.json'
        shutil.copy(RECORDS, self.recs)
        self.args = ['dashboard', '--fixture', str(self.recs), '--ores', str(ORES), '--out', str(self.out),
                     '--p4k', str(self.tmp / 'no game' / 'Data.p4k')]
        self.bp_out = self.tmp / 'ref' / 'blueprints.json'
        self.build_args = ['build', '--fixture', str(self.recs), '--ores', str(ORES),
                           '--scmdb', str(self.tmp / 'none.json'), '--out', str(self.bp_out)]

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_writes_twice_byte_identical_and_check_says_current(self):
        self.assertEqual(run(self.args)[0], 0)                   # --fixture: no Data.p4k needed
        first = self.out.read_bytes()
        self.assertEqual(run(self.args)[0], 0)
        self.assertEqual(self.out.read_bytes(), first)
        code, text = run(self.args + ['--check'])
        self.assertEqual(code, 0)
        self.assertIn('up to date', text)
        self.assertFalse(list(self.out.parent.glob('.*.tmp')))
        self.assertEqual(json.loads(first.decode('utf-8')), gc.crafting_table(build(), fixture_ores()))

    def test_check_fails_and_writes_nothing_when_a_figure_was_changed_by_hand(self):
        run(self.args)
        text = self.out.read_text(encoding='utf-8').replace('"blueprints": 4,', '"blueprints": 5,')
        self.out.write_text(text, encoding='utf-8', newline='\n')
        code, said = run(self.args + ['--check'])
        self.assertEqual(code, 1)
        self.assertIn('would change', said)
        self.assertEqual(self.out.read_text(encoding='utf-8'), text)

    def test_check_fails_and_writes_nothing_when_the_records_change(self):
        run(self.args)
        before = self.out.read_bytes()
        d = json.loads(self.recs.read_text(encoding='utf-8'))
        opt = find(d, 'CraftingBlueprintRecord.BP_CRAFT_Gadget')['blueprint']['tiers'][0]['recipe']['costs']['mandatoryCost']['options'][0]['options'][0]
        opt['quantity']['standardCargoUnits'] = 0.2
        self.recs.write_text(json.dumps(d), encoding='utf-8')
        self.assertEqual(run(self.args + ['--check'])[0], 1)
        self.assertEqual(self.out.read_bytes(), before)

    def test_check_fails_when_the_file_is_missing(self):
        self.assertEqual(run(self.args + ['--check'])[0], 1)
        self.assertFalse(self.out.exists())

    def test_an_unchanged_rebuild_keeps_the_old_date(self):
        run(self.args)
        text = self.out.read_text(encoding='utf-8').replace('"generated": "%s"' % gc.TODAY, '"generated": "2000-01-02"')
        self.out.write_text(text, encoding='utf-8', newline='\n')
        self.assertEqual(run(self.args + ['--check'])[0], 0)
        run(self.args)
        self.assertEqual(self.out.read_text(encoding='utf-8'), text)

    def test_the_scmdb_extract_is_never_read(self):
        """NP-R36: the same bytes with and without an SCMDB extract at the place `build` reads it from,
        while `build`'s own output does follow the extract; and the command takes no --scmdb."""
        ext = self.tmp / 'guide' / 'data' / 'scmdb.json'
        build_args = [a for a in self.build_args]
        i = build_args.index('--scmdb')
        del build_args[i:i + 2]                                   # build reads its default extract
        with mock.patch.object(gc, 'SCMDB_FILE', ext):
            run(self.args)
            run(build_args)
            without, b_without = self.out.read_bytes(), self.bp_out.read_bytes()
            ext.parent.mkdir(parents=True)
            ext.write_text(json.dumps({'source': 'S', 'version': 'v1', 'fetched': '2000-01-01',
                                       'awards': {'Pool_Main': [{'kind': 'contract', 'contract': 'X'}]}}),
                           encoding='utf-8')
            with mock.patch.object(gc, 'Builder', wraps=gc.Builder) as builder:
                self.assertEqual(run(self.args)[0], 0)
            self.assertEqual(builder.call_args[0][2], {})
            self.assertEqual(self.out.read_bytes(), without)
            self.assertEqual(run(self.args + ['--check'])[0], 0)
            run(build_args)
            self.assertNotEqual(self.bp_out.read_bytes(), b_without, 'the extract does move build')
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            gc.parse_args(['dashboard', '--scmdb', str(ext)])

    def test_build_writes_what_it_wrote_before_the_dashboard_command(self):
        """NP-R31: build's bytes on the fixture, but for the date and the tool's own hash, are those of
        the tool before `dashboard` was added (BUILD_PIN); running `dashboard` between two builds changes
        nothing either."""
        self.assertEqual(run(self.build_args)[0], 0)
        first = self.bp_out.read_text(encoding='utf-8')
        self.assertEqual(hashlib.sha256(masked(first).encode('utf-8')).hexdigest(), self.BUILD_PIN)
        self.assertIn('"generator": "%s"' % gc.GENERATOR_HASH, first)
        run(self.args)
        self.bp_out.unlink()
        run(self.build_args)
        self.assertEqual(self.bp_out.read_text(encoding='utf-8'), first)

    def test_a_missing_ores_table_stops_the_run(self):
        args = self.args[:]
        args[args.index('--ores') + 1] = str(self.tmp / 'no_ores.json')
        with self.assertRaises(SystemExit) as cm:
            run(args)
        self.assertIn('ores table not found', str(cm.exception.code))
        self.assertFalse(self.out.exists())

    def test_a_leftover_temporary_file_is_swept(self):
        """Review T288 F5: a run sweeps the temporary file an ended run left beside the table; --check
        removes nothing; a name write_atomic does not make is never touched."""
        run(self.args)
        left = self.out.parent / ('.%s.99999.tmp' % self.out.name)
        left.write_text('half', encoding='utf-8')
        odd = self.out.parent / ('.%s.x1.tmp' % self.out.name)
        odd.write_text('not a name write_atomic makes', encoding='utf-8')
        with mock.patch.object(gc, 'process_ids', return_value={os.getpid()}):    # 99999 has ended
            run(self.args + ['--check'])
            self.assertTrue(left.exists())
            run(self.args)
        self.assertFalse(left.exists())
        self.assertTrue(odd.exists())

    def test_a_wrong_p4k_is_one_line(self):
        args = ['dashboard','--p4k', str(self.tmp / 'nope' / 'Data.p4k'), '--ores', str(ORES), '--out', str(self.out)]
        with self.assertRaises(SystemExit) as cm:
            run(args)
        self.assertIn('Data.p4k not found', str(cm.exception.code))
        self.assertFalse(self.out.exists())

    def test_output_layout(self):
        run(self.args)
        lines = self.out.read_text(encoding='utf-8').split('\n')
        self.assertEqual(lines[0], '{')
        start = lines.index('  "ores": {')
        self.assertTrue(lines[start + 1].startswith('    "Gemstone": {"blueprints": 2, '))
        self.assertTrue(lines[start + 2].startswith('    "Testium": {"blueprints": 4, '))
        self.assertEqual(lines[start + 3:], ['  }', '}', ''])
        json.loads('\n'.join(lines))

    def test_the_default_output_is_the_dashboard_table(self):
        args = gc.parse_args(['dashboard'])
        self.assertEqual(Path(args.out), gc.ROOT / 'dashboard' / 'reference' / 'crafting.json')
        self.assertEqual(Path(args.ores), gc.ORES_FILE)


# =========================================================================== the dashboard's blueprint table
TABLE_RECORDS = FIX / 'blueprints_records.json'      # five invented player blueprints, two pools, a default list


def table_records_doc():
    """records.json with the blueprint table's invented records added (records.json itself stays as it
    is, so `build`'s pinned bytes and the crafting table's figures do not move)."""
    doc = fixture_doc()
    doc['records'] += json.loads(TABLE_RECORDS.read_text(encoding='utf-8'))['records']
    return doc


# Worked by hand from tools/guide_catalog_fixture/blueprints_records.json and the records it names in
# records.json (ResourceType.Testium is ore Testium, Plainium is no ore of ores.json; Gemstone is a hand-mined
# item of ore Gemstone; GPP_Test_Strength has a value range, GPP_Test_Weight only a null one).
TABLE_ROWS = {
    # a plain one: two resource slots, both filled
    'BP_CRAFT_TabPlain': {
        'key': 'BP_CRAFT_TabPlain', 'name': 'Tab Plain Helmet', 'name_src': 'game', 'kind': 'armor',
        'slot': 'Char_Armor_Helmet.Medium', 'size': 1, 'time_s': 1710,
        'needs': [{'resource': 'Testium', 'ore': 'Testium', 'amount': 4.28, 'unit': 'SCU', 'min_quality': 600,
                   'slot': 'Casing', 'alt': False},
                  {'resource': 'Plainium', 'ore': None, 'amount': 1.7, 'unit': 'SCU', 'min_quality': 0,
                   'slot': 'Lining', 'alt': False}],
        'stats': ['Strength'], 'pools': ['Pool_TabA'], 'start': False},
    # an item cost: unit count; its slot's only modifier has no range, so no stat
    'BP_CRAFT_TabItem': {
        'key': 'BP_CRAFT_TabItem', 'name': 'Tab Item Pistol', 'name_src': 'game', 'kind': 'personal weapons',
        'slot': 'WeaponPersonal.Small', 'size': 1, 'time_s': 90,
        'needs': [{'resource': 'Gemstone', 'ore': 'Gemstone', 'amount': 2, 'unit': 'count', 'min_quality': 0,
                   'slot': 'Gem', 'alt': False}],
        'stats': [], 'pools': ['Pool_TabB'], 'start': False},
    # in two pools; the slot has no display name (its record name stands in), the option's own modifier moves a stat
    'BP_CRAFT_TabTwoPools': {
        'key': 'BP_CRAFT_TabTwoPools', 'name': 'Tab Twin Cooler', 'name_src': 'game', 'kind': 'ship components',
        'slot': 'Cooler', 'size': 1, 'time_s': 4500,
        'needs': [{'resource': 'Testium', 'ore': 'Testium', 'amount': 0.5, 'unit': 'SCU', 'min_quality': 300,
                   'slot': 'CORE', 'alt': False}],
        'stats': ['Strength'], 'pools': ['Pool_TabA', 'Pool_TabB'], 'start': False},
    # a default with no pool, so everyone has it from the start; no subtype, no size, no craft time
    'BP_CRAFT_TabDefault': {
        'key': 'BP_CRAFT_TabDefault', 'name': 'Tab Default Legs', 'name_src': 'game', 'kind': 'armor',
        'slot': 'Char_Armor_Legs', 'size': None, 'time_s': None,
        'needs': [{'resource': 'Plainium', 'ore': None, 'amount': 0.25, 'unit': 'SCU', 'min_quality': 0,
                   'slot': 'Shell', 'alt': False}],
        'stats': [], 'pools': [], 'start': True},
    # two tiers (the first one counts); FRAME fills 1 of its 2 options, so both are a choice
    'BP_CRAFT_TabTiers': {
        'key': 'BP_CRAFT_TabTiers', 'name': 'Tab Tiered Drive', 'name_src': 'game', 'kind': 'ship components',
        'slot': 'QuantumDrive', 'size': 2, 'time_s': 600,
        'needs': [{'resource': 'Testium', 'ore': 'Testium', 'amount': 2.0, 'unit': 'SCU', 'min_quality': 500,
                   'slot': 'Frame', 'alt': True},
                  {'resource': 'Gemstone', 'ore': 'Gemstone', 'amount': 3, 'unit': 'count', 'min_quality': 0,
                   'slot': 'Frame', 'alt': True},
                  {'resource': 'Plainium', 'ore': None, 'amount': 1.0, 'unit': 'SCU', 'min_quality': 0,
                   'slot': 'Core', 'alt': False}],
        'stats': ['Strength'], 'pools': ['Pool_TabB'], 'start': False},
}
ROW_FIELDS = ['key', 'name', 'name_src', 'kind', 'slot', 'size', 'time_s', 'needs', 'stats', 'pools', 'start']


class BlueprintTable(unittest.TestCase):
    """Stage AC1: the `blueprints` rows, worked by hand from the fixture."""

    @classmethod
    def setUpClass(cls):
        cls.cat = build(table_records_doc())
        cls.t = gc.blueprints_table(cls.cat, fixture_ores())
        cls.rows = {r['key']: r for r in cls.t['rows']}

    def test_the_five_rows_by_hand(self):
        for key, want in TABLE_ROWS.items():
            with self.subTest(key=key):
                self.assertEqual(self.rows[key], want)
                self.assertEqual(list(self.rows[key]), ROW_FIELDS)

    def test_one_row_per_player_blueprint_only(self):
        players = sorted(k for k, e in self.cat['blueprints'].items() if e['class'] == 'player')
        self.assertEqual(sorted(self.rows), players)
        for key in ('BP_CRAFT_Mission', 'Dismantle_All', 'BP_CRAFT_Tmpl', 'BP_CRAFT_Ghost'):
            self.assertNotEqual(self.cat['blueprints'][key]['class'], 'player', key)
            self.assertNotIn(key, self.rows, 'a mission, internal or other blueprint has no row')

    def test_start_is_the_games_default_list_and_nothing_else(self):
        """Every player has these from the start (T1169): the union of the CraftingGlobalParams records' lists,
        read here from the records themselves; a mission or dismantle blueprint on a list has no row."""
        named = {n.split('.', 1)[1] for r in table_records_doc()['records'] if r['struct'] == 'CraftingGlobalParams'
                 for n in r['data']['defaultBlueprintSelection']['blueprintRecords']}
        self.assertEqual(named, {'BP_CRAFT_TabDefault', 'BP_CRAFT_Gadget', 'Dismantle_All'})
        self.assertEqual({k for k, r in self.rows.items() if r['start'] is True}, {'BP_CRAFT_TabDefault', 'BP_CRAFT_Gadget'})
        self.assertEqual({r['start'] for r in self.t['rows']}, {True, False}, 'a bool in every row')
        self.assertIn('start = true for a blueprint every player has from the start', self.t['_meta']['lookup'])
        none_named = {'category': 'FPSArmours', 'item': {}, 'tiers': [], 'pools': []}
        self.assertIs(gc.blueprint_row('k', none_named)['start'], False, 'an entry that does not say is not one')

    def test_sorted_by_key_lower_case_first(self):
        keys = [r['key'] for r in self.t['rows']]
        self.assertEqual(keys, sorted(keys, key=lambda k: (k.lower(), k)))
        self.assertEqual(len(keys), len(set(keys)))

    def test_meta_and_counts(self):
        m = self.t['_meta']
        self.assertEqual(list(m), ['build', 'change', 'generated', 'generator', 'inputs', 'generated_by', 'lookup',
                                   'counts', 'unmapped_kinds'])
        self.assertEqual((m['build'], m['change'], m['generator']), ('0.0.1.1', '1', gc.GENERATOR_HASH))
        self.assertEqual(m['inputs'], gc.ore_names_hash(fixture_ores()))
        self.assertIn('tools/guide_catalog.py blueprints', m['generated_by'])
        c = m['counts']
        rows = self.t['rows']
        self.assertEqual(c['blueprints'], len(rows))
        self.assertEqual(c['with_pools'], sum(1 for r in rows if r['pools']))
        self.assertEqual(c['pools'], len({p for r in rows for p in r['pools']}))
        self.assertEqual(c['multi_tier'], 1, 'BP_CRAFT_TabTiers alone has two tiers')
        self.assertEqual(c['with_alternatives'], sum(1 for r in rows if any(n['alt'] for n in r['needs'])))
        self.assertGreaterEqual(c['with_alternatives'], 1)
        self.assertEqual(c['named_by_record'], sum(1 for r in rows if r['name_src'] == 'record'))
        self.assertEqual(m['unmapped_kinds'], [])

    def test_the_catalog_is_only_read(self):
        before = copy.deepcopy(self.cat)
        gc.blueprints_table(self.cat, fixture_ores())
        self.assertEqual(self.cat, before)

    def test_a_tier_that_fills_fewer_slots_makes_every_need_a_choice(self):
        e = copy.deepcopy(self.cat['blueprints']['BP_CRAFT_TabPlain'])
        self.assertEqual([n['alt'] for n in gc.blueprint_row('k', e)['needs']], [False, False])
        e['tiers'][0]['choose'] = 1                               # 1 of its 2 slots
        self.assertEqual([n['alt'] for n in gc.blueprint_row('k', e)['needs']], [True, True])
        e['tiers'][0]['choose'] = None
        self.assertEqual([n['alt'] for n in gc.blueprint_row('k', e)['needs']], [False, False])

    def test_the_small_rules(self):
        item = {'type': 'Cooler', 'subtype': ''}
        self.assertEqual(gc._item_slot(item), 'Cooler')
        self.assertEqual(gc._item_slot({'type': 'Cooler', 'subtype': 'UNDEFINED'}), 'Cooler')
        self.assertEqual(gc._item_slot({'type': 'Cooler', 'subtype': 'Small'}), 'Cooler.Small')
        self.assertIsNone(gc._item_slot({'type': None, 'subtype': 'Small'}))
        e = {'category': 'FPSGadgets', 'item': {'name': 'X', 'name_src': 'record', 'type': 'T', 'size': True},
             'tiers': [{'craft_s': '9', 'choose': 1, 'slots': [
                 {'slot': None, 'name': '', 'choose': 1, 'effects': [], 'options': [
                     {'kind': 'item', 'entity': 'Rec_Thing', 'name': '', 'ore': None, 'amount': 1, 'unit': 'count',
                      'min_quality': None},
                     {'kind': 'CraftingCost_Unknown'}]}]}], 'pools': []}
        row = gc.blueprint_row('k', e)
        self.assertEqual((row['kind'], row['size'], row['time_s']), ('FPSGadgets', None, None))
        self.assertEqual(row['needs'], [{'resource': 'Rec_Thing', 'ore': None, 'amount': 1, 'unit': 'count',
                                         'min_quality': None, 'slot': None, 'alt': True}],
                         "the record's name stands in; 1 of 2 options is a choice; a kind not costed is no need")
        self.assertEqual(gc.blueprints_table({'_meta': {'build': 'b', 'change': 'c'}, 'blueprints': {'k': dict(e, **{'class': 'player'})}},
                                             {})['_meta']['unmapped_kinds'], ['FPSGadgets'])
        self.assertEqual(gc.blueprint_row('k', dict(e, tiers=[]))['needs'], [])


class BlueprintsCli(unittest.TestCase):
    """The `blueprints` command: --check, two runs byte for byte, and no SCMDB extract."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / 'reference' / 'blueprints.json'
        self.recs = self.tmp / 'records.json'
        self.recs.write_text(json.dumps(table_records_doc()), encoding='utf-8')
        self.args = ['blueprints', '--fixture', str(self.recs), '--ores', str(ORES), '--out', str(self.out),
                     '--p4k', str(self.tmp / 'no game' / 'Data.p4k')]

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_check_before_and_after_a_build_and_two_builds_are_one(self):
        code, said = run(self.args + ['--check'])
        self.assertEqual(code, 1)
        self.assertIn('would change', said)
        self.assertFalse(self.out.exists())
        self.assertEqual(run(self.args)[0], 0)
        first = self.out.read_bytes()
        self.assertEqual(run(self.args + ['--check'])[0], 0)
        self.assertEqual(run(self.args)[0], 0)
        self.assertEqual(self.out.read_bytes(), first)
        self.assertFalse(list(self.out.parent.glob('.*.tmp')))
        doc = json.loads(first.decode('utf-8'))
        self.assertEqual(doc, gc.blueprints_table(build(table_records_doc()), fixture_ores()))
        self.assertEqual({r['key']: r for r in doc['rows'] if r['key'] in TABLE_ROWS}, TABLE_ROWS)

    def test_one_line_per_row(self):
        run(self.args)
        lines = self.out.read_text(encoding='utf-8').split('\n')
        start = lines.index('  "rows": [')
        self.assertEqual(lines[-3:], ['  ]', '}', ''])
        rows = lines[start + 1:-3]
        self.assertEqual(len(rows), json.loads('\n'.join(lines))['_meta']['counts']['blueprints'])
        self.assertTrue(all(r.startswith('    {"key": ') for r in rows))
        self.assertEqual(gc.dump_rows({'_meta': {}, 'rows': []}), '{\n  "_meta": {},\n  "rows": []\n}\n')

    def test_check_fails_and_writes_nothing_when_a_row_was_changed_by_hand(self):
        run(self.args)
        text = self.out.read_text(encoding='utf-8').replace('"time_s": 1710', '"time_s": 1711')
        self.out.write_text(text, encoding='utf-8', newline='\n')
        self.assertEqual(run(self.args + ['--check'])[0], 1)
        self.assertEqual(self.out.read_text(encoding='utf-8'), text)

    def test_an_unchanged_rebuild_keeps_the_old_date(self):
        run(self.args)
        text = self.out.read_text(encoding='utf-8').replace('"generated": "%s"' % gc.TODAY, '"generated": "2000-01-02"')
        self.out.write_text(text, encoding='utf-8', newline='\n')
        self.assertEqual(run(self.args + ['--check'])[0], 0)
        run(self.args)
        self.assertEqual(self.out.read_text(encoding='utf-8'), text)

    def test_the_scmdb_extract_is_never_read_and_nothing_is_written_beside_it(self):
        ext = self.tmp / 'guide' / 'data' / 'scmdb.json'
        ext.parent.mkdir(parents=True)
        ext.write_text(json.dumps({'source': 'S', 'awards': {'Pool_TabA': [{'kind': 'contract', 'contract': 'X'}]}}),
                       encoding='utf-8')
        with mock.patch.object(gc, 'SCMDB_FILE', ext), mock.patch.object(gc, 'Builder', wraps=gc.Builder) as builder:
            self.assertEqual(run(self.args)[0], 0)
        self.assertEqual(builder.call_args[0][2], {})
        self.assertEqual(sorted(p.name for p in ext.parent.iterdir()), ['scmdb.json'])
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            gc.parse_args(['blueprints', '--scmdb', str(ext)])

    def test_two_records_with_one_key_stop_the_run(self):
        d = table_records_doc()
        twin = copy.deepcopy(next(r for r in d['records'] if r['name'] == 'CraftingBlueprintRecord.BP_CRAFT_TabPlain'))
        twin['name'] = 'OtherPrefix.BP_CRAFT_TabPlain'
        d['records'].append(twin)
        self.recs.write_text(json.dumps(d), encoding='utf-8')
        with self.assertRaises(SystemExit) as cm:
            run(self.args)
        self.assertIn('share a key: BP_CRAFT_TabPlain', str(cm.exception.code))
        self.assertFalse(self.out.exists())

    def test_the_default_output_and_the_other_tables(self):
        args = gc.parse_args(['blueprints'])
        self.assertEqual(Path(args.out), gc.ROOT / 'dashboard' / 'reference' / 'blueprints.json')
        self.assertEqual(Path(args.ores), gc.ORES_FILE)
        err = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(err):
            gc.parse_args(['build'])                              # build has no default file (cutover, 2026-12-15)
        self.assertEqual(cm.exception.code, 2)
        self.assertIn('--out', err.getvalue())
        extract = gc.ROOT / 'guide' / 'data' / 'scmdb.json'   # not in ref/: every .json there is a layer
        self.assertEqual((gc.SCMDB_FILE, Path(gc.parse_args(['build', '--out', 'x.json']).scmdb),
                          Path(gc.parse_args(['scmdb', '--from', 'd']).out_extract)), (extract, extract, extract))
        self.assertEqual(Path(gc.parse_args(['dashboard']).out), gc.ROOT / 'dashboard' / 'reference' / 'crafting.json')


if __name__ == '__main__':
    unittest.main()
