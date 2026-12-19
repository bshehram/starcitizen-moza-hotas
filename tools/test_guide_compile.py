"""Tests of SC Guide's compile (plan T854, stage C1; R-C1 to R-C7): tools/scguide/compile.py, ids.py,
sections.py and `guide.py build` / `check`.

Run: python -m unittest discover -s tools -p "test_guide_compile.py"
On invented tables only: tools/scguide_fixture/compile/ (made by the T860 notes' make_fixture.py), the
K1 fixture's records (built into a temporary folder by `guide.py kb build --fixture`), and J1's fixture
store tools/scguide_fixture/user/. Every run works in a temporary folder; nothing under guide/data/ or
dashboard/ is read or written.
"""
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
from scguide import compile as C, ids, sections  # noqa: E402
from guide_test_support import stage_fixture     # noqa: E402  (K1's own fixture records alone)

FIX = TOOLS / 'scguide_fixture'
CFIX = FIX / 'compile'
# a small chunk limit for the tests that need several chunks: since stage C3 every detail carries its
# `page` beside its data, and the fixture's largest record alone (contract:old_job_1) is about 1,800 bytes
SMALL_CHUNK = 2600
PUT = re.compile(r'SCG\.put\(("[^"]*"), JSON\.parse\((".*")\)\);\n\Z', re.S)


def load_script(data):
    m = PUT.match(data.decode('ascii'))
    assert m, data[:80]
    return json.loads(m.group(1)), json.loads(json.loads(m.group(2)))


# every link the fixture states, as "relation source target" (ruling T876, 8: R-C3 is checked against a
# table written here, never only against the links the compile made); tools/scguide_fixture/compile/ is
# made by .claude/scbot/notes/T882/make_fixture.py
EXPECTED_LINKS = """
items ship:exmp_hauler ship_item:powr_exmp_s01_spark
items ship:exmp_hauler ship_item:cool_exmp_s01_chill
maker ship:exmp_hauler maker:exmp
maker ship:exmp_powersuit maker:exmp
maker ship_item:exmp_hauler_paint_red maker:exmp
maker ship_item:exmp_hauler_blade maker:exmp
maker ship_item:powr_exmp_s01_spark maker:exmp
maker ship_item:cool_exmp_s01_chill maker:exmp
maker gear:exmp_rifle_01 maker:exmp
maker gear:exmp_rifle_01_mag maker:exmp
stock_parts gear:exmp_rifle_01 gear:exmp_rifle_01_mag
ladder org:test_guild ladder:guild_standing
enemy org:test_guild org:other_guild
ladder org:other_guild ladder:other_standing
org faction:exmp_pirates org:test_guild
enemy_faction faction:exmp_pirates faction:exmp_police
org faction:exmp_police org:other_guild
reward ladder:guild_standing gear:exmp_rifle_01
org giver:shady_giver org:test_guild
giver contract:old_job_1 giver:shady_giver
requires contract:old_job_1 contract:old_job_2
rep_org contract:old_job_1 org:test_guild
rep_ladder contract:old_job_1 ladder:guild_standing
giver contract:old_job_2 org:test_guild
archetype loot:exmp_crate loot:exmp_weapons
item loot:exmp_crate gear:exmp_rifle_01
item loot:exmp_crate ship_item:powr_exmp_s01_spark
item loot:exmp_weapons gear:exmp_rifle_01
jurisdiction place:home_port jurisdiction:exsyslaw
parent place:home_port place:exmo
parent place:far_station place:exmo
system place:home_port place:exsys
system place:far_station place:exsys
system place:field_one place:exsys
system place:exmo place:exsys
pool bp:bp_craft_exmp_rifle_01 pool:pool_guild
pool bp:bp_craft_exmp_plate_01 pool:pool_guild
ore bp:bp_craft_exmp_rifle_01 ore:glimmer
resource bp:bp_craft_exmp_rifle_01 resource:dustweed
resource bp:bp_craft_exmp_rifle_01 resource:ferrite_ore
makes bp:bp_craft_exmp_rifle_01 gear:exmp_rifle_01
pool contract:guild_job_01 pool:pool_guild
set contract:guild_job_01 set:shady_giver_haul_space_lawful
giver contract:guild_job_01 giver:shady_giver
ladder contract:guild_job_01 ladder:guild_standing
system contract:guild_job_01 place:exsys
set contract:test_main set:shady_giver_haul_space_lawful
giver contract:test_main org:test_guild
ladder contract:test_main ladder:guild_standing
giver pool:pool_guild giver:shady_giver
giver pool:pool_guild org:test_guild
resource ore:ferrite resource:ferrite_ore
found ore:ferrite place:field_one
found ore:ferrite place:far_station
resource ore:glimmer resource:glimmer
resource ore:testium resource:ore_testium
resource ore:gemstone resource:gemstone
place shop:scshop_exmp_rifles place:home_port
place shop:scshop_exmp_rifles place:far_station
place shop:scshop_exmp_rifles place:field_one
place refinery:far_station_refinery place:far_station
parent jurisdiction:exsyslaw jurisdiction:uee
enforces jurisdiction:exsyslaw crime:loitering
"""


class Base(unittest.TestCase):
    store = False

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        self.data = self.root / 'data'
        shutil.copytree(CFIX / 'game', self.data / 'game')
        shutil.copytree(CFIX / 'ref', self.data / 'ref')
        self.ref = self.root / 'reference'
        shutil.copytree(CFIX / 'reference', self.ref)
        self.plan = self.root / 'plan.json'
        if self.store:
            shutil.copytree(FIX / 'user', self.data / 'user')

    def tearDown(self):
        self.td.cleanup()

    def run_cmd(self, cmd, store=None, extra=()):
        lines = []
        argv = [cmd, '--data', str(self.data), '--ref', str(self.ref), '--plan-out', str(self.plan),
                '--lock-wait', '0.5'] + list(extra)
        rc = C.main(argv, store=store if store is not None else (C.store_module() if self.store else None),
                    out=lines.append)
        return rc, lines

    @property
    def app(self):
        return self.data / 'app' / 'live'

    def files(self):
        return {p.name: p.read_bytes() for p in sorted(self.app.iterdir())}

    def details(self):
        out = {}
        for name, data in self.files().items():
            if re.match(r'.*\.d\d+\.js\Z', name):
                out.update(load_script(data)[1]['records'])
        return out

    def game_json(self, table):
        return self.data / 'game' / 'live' / ('%s.json' % table)

    def search(self):
        """The search parts, concatenated in the manifest's order (ruling T876, 5)."""
        man = load_script((self.app / 'manifest.js').read_bytes())[1]
        out = {k: [] for k in ('kind', 'id', 'name', 'words')}
        for name in man['search']['files']:
            part = load_script((self.app / name).read_bytes())[1]
            for k in out:
                out[k] += part[k]
        return out

    def manifest(self):
        return load_script((self.app / 'manifest.js').read_bytes())[1]

    def edit(self, path, fn):
        doc = json.loads(Path(path).read_text(encoding='utf-8'))
        fn(doc)
        Path(path).write_text(json.dumps(doc), encoding='utf-8')


class Build(Base):
    def test_build_then_check_pass(self):
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 0, lines)
        self.assertEqual(self.run_cmd('check')[0], 0)
        self.assertIn('manifest.js', self.files())

    def test_rc1_rebuild_from_nothing_gives_the_same_bytes(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        first = self.files()
        shutil.rmtree(self.data / 'app')
        self.assertEqual(self.run_cmd('build')[0], 0)
        self.assertEqual(self.files(), first)

    def test_rc2_hard_link_to_no_record_fails_and_names_it(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        before = self.files()
        self.edit(self.game_json('ship_specs'),           # a hard relation (ruling T876, 2.1)
                  lambda d: d['records']['exmp_hauler']['links']['items'].append('ship_item:nobody'))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        text = '\n'.join(lines)
        self.assertIn('exmp_hauler', text)
        self.assertIn('ship_item:nobody', text)
        self.assertEqual({k: v for k, v in self.files().items()}, before)    # the last good data stays
        _n, status = load_script((self.data / 'app' / 'build-status.js').read_bytes())
        self.assertFalse(status['ok'])
        self.assertIn('ship_item:nobody', status['fault'])

    def test_rc2_a_hard_link_of_a_reused_table_fails_too(self):
        self.edit(self.game_json('blueprints'),
                  lambda d: d['pools']['Pool_Guild']['blueprints'].append({'blueprint': 'BP_CRAFT_Gone'}))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        self.assertIn('bp:bp_craft_gone', '\n'.join(lines))

    def test_soft_links_are_counted_not_failed(self):
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 0)
        man = load_script((self.app / 'manifest.js').read_bytes())[1]
        unj = {k: v['unjoined'] for k, v in man['relations'].items() if v['unjoined']}
        self.assertEqual(unj, {'bp resource resource': 1, 'bp makes gear': 1, 'contract giver giver': 2,
                               'contract pool pool': 1, 'pool giver giver': 1, 'place parent place': 1})
        self.assertEqual(set(man['relations']), {sections.rel_key(t) for t in sections.RELATIONS})
        self.assertTrue(any(l.startswith('UNJOINED  bp resource resource: 1 of 3 ') for l in lines), lines)
        det = self.details()
        self.assertEqual(det['bp:bp_craft_exmp_rifle_01']['unlinked'], {'resource': ['Unknownium']})
        self.assertNotIn('unlinked', det['ship:exmp_hauler'])

    def test_rc3_every_link_walks_both_ways(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        made, backs = set(), set()
        for a, d in det.items():
            for rel, pairs in d['links'].items():
                for e in pairs:
                    made.add((rel, a, e[0]))
            for back, pairs in d['back'].items():
                for e in pairs:
                    backs.add((back, e[0], a))
        expected = {tuple(line.split()) for line in EXPECTED_LINKS.strip().splitlines()}
        self.assertEqual(made, expected)
        # every link is on its target's back-list under the registry's back name, and nothing more
        want = {(sections.RELATIONS[(det[a]['kind'], rel, det[t]['kind'])]['back'], a, t) for rel, a, t in expected}
        self.assertEqual(backs, want)

    def test_rc4_every_link_carries_its_targets_name(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        n = 0
        for d in det.values():
            for part in ('links', 'back'):
                for pairs in d[part].values():
                    for e in pairs:
                        self.assertEqual(e[1], det[e[0]]['name'])
                        n += 1
        self.assertGreater(n, 25)

    def test_rc5_chunks_stay_under_the_limit_and_check_flags_a_big_file(self):
        old = C.CHUNK_LIMIT
        C.CHUNK_LIMIT = SMALL_CHUNK
        try:
            rc, lines = self.run_cmd('build')
            self.assertEqual(rc, 0, lines)
            man = load_script((self.app / 'manifest.js').read_bytes())[1]
            self.assertGreater(max(t.get('chunks', 0) for t in man['tables'].values()), 1)
            for name, data in self.files().items():
                if re.match(r'.*\.d\d+\.js\Z', name):
                    self.assertLessEqual(len(data), SMALL_CHUNK, name)
        finally:
            C.CHUNK_LIMIT = old
        (self.app / 'extra.json').write_bytes(b' ' * (C.MAX_FILE + 1))
        rc, lines = self.run_cmd('check')
        self.assertEqual(rc, 1)
        self.assertTrue(any(l.startswith('SIZE   extra.json') for l in lines), lines)

    def chunk_map(self):
        """{addr: chunk} from every rows file, after checking each record is in the chunk its row names."""
        files, out = self.files(), {}
        for name, data in files.items():
            if name.endswith('.rows.js'):
                table = name[:-len('.rows.js')]
                for kind, id_, _name, chunk, *_cols in load_script(data)[1]['rows']:
                    addr = '%s:%s' % (kind, id_)
                    self.assertIn(addr, load_script(files[C.chunk_name(table, chunk)])[1]['records'], addr)
                    out[addr] = chunk
        return out

    def test_rc5_a_record_keeps_its_chunk_when_another_is_added(self):
        old = C.CHUNK_LIMIT
        C.CHUNK_LIMIT = SMALL_CHUNK
        try:
            self.assertEqual(self.run_cmd('build')[0], 0)
            before = self.chunk_map()
            k_before = {t: m.get('chunks') for t, m in load_script((self.app / 'manifest.js').read_bytes())[1]['tables'].items()}
            self.edit(self.ref / 'locations.json', lambda d: d['locations'].update(
                {'AAA Point': {'name': 'AAA Point', 'kind': 'outpost', 'place': 'aaa-point', 'src': 'game'}}))
            self.assertEqual(self.run_cmd('build')[0], 0)
            after = self.chunk_map()
            k_after = {t: m.get('chunks') for t, m in load_script((self.app / 'manifest.js').read_bytes())[1]['tables'].items()}
        finally:
            C.CHUNK_LIMIT = old
        self.assertGreater(k_before['locations'], 1)
        self.assertEqual(k_before, k_after)
        self.assertIn('place:aaa_point', after)
        self.assertEqual({a: after[a] for a in before}, before)

    def test_rc6_ref_values_carry_source_and_day_game_values_none(self):
        self.edit(self.data / 'ref' / 'prices_fixture.json', lambda d: d['values'].update(glimmer={'sell': 9}))
        self.assertEqual(self.run_cmd('build')[0], 0)      # an exact name only: 'glimmer' joins nothing
        det = self.details()
        self.assertEqual(det['ore:glimmer']['ref'], [{'source': 'UEX', 'day': '2026-12-01', 'value': {'sell': 1234}}])
        for a, d in det.items():
            if a != 'ore:glimmer':
                self.assertNotIn('ref', d, a)
            self.assertNotIn('day', d['data'], a)
            self.assertNotIn({'sell': 1234}, list(d['data'].values()), a)

    def test_rc6_a_layer_without_source_or_day_fails(self):
        self.edit(self.data / 'ref' / 'prices_fixture.json', lambda d: d['_meta'].pop('day'))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        self.assertIn('prices_fixture.json', '\n'.join(lines))

    def test_rc7_reads_no_archive_and_is_light(self):
        for f in ('compile.py', 'ids.py', 'sections.py'):
            text = (TOOLS / 'scguide' / f).read_text(encoding='utf-8')
            for word in ('p4k', 'GameSource', 'Game2.dcb', 'guide_catalog'):
                self.assertNotIn(word, text.replace('--p4k', ''), (f, word))
        t0 = time.monotonic()
        self.assertEqual(self.run_cmd('build')[0], 0)
        self.assertLess(time.monotonic() - t0, 10)

    def test_manifest_hashes_and_written_last(self):
        order = []
        real = C.write_file
        C.write_file = lambda p, d: (order.append(Path(p).name), real(p, d))[1]
        try:
            self.assertEqual(self.run_cmd('build')[0], 0)
        finally:
            C.write_file = real
        app_order = [n for n in order if n != 'build-status.js']
        self.assertEqual(app_order.index('manifest.js'), len(app_order) - 1, app_order)
        man = load_script((self.app / 'manifest.js').read_bytes())[1]
        on_disk = self.files()
        for name, h in man['files'].items():
            self.assertEqual(h, C.sha(on_disk[name]), name)
        self.assertEqual(set(man['files']) | {'manifest.js'}, set(on_disk))
        self.assertEqual([s['route'] for s in man['sections']], sections.ROUTES)
        self.assertEqual(man['tables']['ships']['extended_by'], ['ship_specs'])
        self.assertEqual(man['tables']['ship_specs']['label'], 'Flight blades and paints')
        self.assertEqual(man['search']['files'], ['search.00.js'])

    def test_a_stale_chunk_goes_after_the_manifest_and_check_names_one(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        (self.app / 'ores.d07.js').write_bytes(b'old')
        rc, lines = self.run_cmd('check')
        self.assertEqual(rc, 1)
        self.assertIn('APP    ores.d07.js is named by no manifest (run build)', lines)
        self.assertEqual(self.run_cmd('build')[0], 0)
        self.assertFalse((self.app / 'ores.d07.js').exists())

    def test_check_names_a_changed_file_and_a_changed_input(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        (self.app / 'ships.rows.js').write_bytes(b'x')
        rc, lines = self.run_cmd('check')
        self.assertEqual(rc, 1)
        self.assertIn('APP    ships.rows.js is out of date (run build)', lines)
        self.assertEqual(self.run_cmd('build')[0], 0)
        self.edit(self.ref / 'ships.json', lambda d: d['ships']['EXMP_Hauler'].update(crew=3))
        rc, lines = self.run_cmd('check')
        self.assertEqual(rc, 1)
        self.assertTrue(any('ships' in l for l in lines))

    def test_check_names_tables_of_two_builds(self):
        self.edit(self.game_json('reputation'), lambda d: d['_meta'].update(build={'version': '0.0.2.2'}))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 1)
        self.assertTrue(any(l.startswith('BUILD  the tables are of 2 builds') and 'reputation' in l for l in lines))

    def test_one_address_in_two_tables_fails_naming_both(self):
        self.edit(self.game_json('mission_extras'), lambda d: d['records'].update(
            exmp=dict(d['records']['shady_giver'], id='exmp', kind='maker', name='Twin')))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        text = '\n'.join(lines)
        self.assertIn('maker:exmp', text)
        self.assertIn('places_extra', text)
        self.assertIn('mission_extras', text)

    def test_an_undeclared_table_fails(self):
        shutil.copy(self.game_json('mission_extras'), self.game_json('mystery'))
        self.edit(self.game_json('mystery'), lambda d: d.update(records={}))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        self.assertIn('mystery', '\n'.join(lines))

    def test_an_extension_of_no_record_fails(self):
        # places_extra's places: orphans 'fail' (ruling T876, M7; case 15's key that is no place)
        self.edit(self.game_json('places_extra'), lambda d: d['places'].update(
            {'no-such-place': {'place': 'no-such-place', 'amenities': [], 'starmap': []}}))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        self.assertIn('place:no_such_place', '\n'.join(lines))
        self.assertIn('places_extra', '\n'.join(lines))

    def test_an_uppercase_link_is_no_address(self):
        self.edit(self.game_json('fps_weapons'),
                  lambda d: d['records']['exmp_rifle_01']['links'].update(maker=['maker:EXMP']))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        self.assertIn('exmp_rifle_01', '\n'.join(lines))

    def test_extension_and_entries(self):
        self.edit(self.game_json('fps_weapons'), lambda d: d.update(
            entries={'rifle_set': {'id': 'rifle_set', 'name': 'Rifle Set',
                                   'pieces': [{'piece': 'rifle', 'records': ['exmp_rifle_01', 'not_here']}]}}))
        self.assertEqual(self.run_cmd('build')[0], 0)
        rows = load_script((self.app / 'fps_weapons.rows.js').read_bytes())[1]
        self.assertEqual(rows['entries'], [['rifle_set', 'Rifle Set', ['gear:exmp_rifle_01']]])
        det = self.details()
        self.assertEqual(det['ship:exmp_hauler']['data']['ship_specs']['flight'], {'scm': 200, 'max': 1000})
        self.assertEqual(det['ship:exmp_hauler']['data']['crew'], 2)

    def test_search_holds_every_record_with_its_words(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        s = self.search()
        n = len(s['kind'])
        self.assertTrue(all(len(s[k]) == n for k in ('id', 'name', 'words')))
        self.assertEqual(n, len(self.details()))
        i = s['id'].index('exmp_hauler')
        self.assertIn('EXMP_Hauler', s['words'][i])

    def test_rows_carry_the_declared_columns(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        rows = load_script((self.app / 'ships.rows.js').read_bytes())[1]
        self.assertEqual(rows['columns'], sections.TABLES['ships']['columns'] + [['_cat', 'Category']])   # C3's _cat
        row = next(r for r in rows['rows'] if r[1] == 'exmp_hauler')
        self.assertEqual(row[:4], ['ship', 'exmp_hauler', 'Example Hauler', 0])
        self.assertEqual(row[4:6], ['Example Hauler', 'Example Works'])

    def test_loose_ranks_are_records_and_ladders_carry_their_owner(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['rank:applicant_rank']['name'], 'Applicant')
        rows = load_script((self.app / 'reputation.rows.js').read_bytes())[1]
        col = 4 + [c[0] for c in rows['columns']].index('_owner')
        owners = {r[1]: r[col] for r in rows['rows'] if r[0] == 'faction'}
        # the owner is the first target of an OWNER_RELS relation: a faction's organization
        self.assertEqual(owners, {'exmp_pirates': 'Test Guild', 'exmp_police': 'Other Guild'})
        s = self.search()
        self.assertIn('Other Guild', s['words'][s['id'].index('exmp_police')])
        self.assertIn('rank', s['kind'])

    def test_lock_held_exits_4(self):
        from scguide.kb import common
        with common.Lock(self.data, wait=0.1):
            rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 4, lines)


class Store(Base):
    """With J1's store module (tools/scguide/user.py) and its fixture store."""
    store = True

    def test_ids_index_answers_every_address_the_store_uses(self):
        tables, files, missing = C.load_tables(self.data / 'game' / 'live', self.ref)
        index = C.compile_game(tables, files, missing, [], 'live')[3]
        want = json.loads((FIX / 'user_ids.json').read_text(encoding='utf-8'))
        want.pop('_about', None)
        for addr, name in want.items():
            self.assertEqual(index.get(addr), name, addr)

    def test_build_with_the_store(self):
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 0, lines)
        man = load_script((self.app / 'manifest.js').read_bytes())[1]
        self.assertIn('user.js', man['files'])
        self.assertIn('user.js', man['user']['files'])
        self.assertEqual(man['files']['user.js'], C.sha((self.app / 'user.js').read_bytes()))
        self.assertTrue(man['user']['updated'])
        s = self.search()
        self.assertIn('entry', s['kind'])
        self.assertTrue(self.plan.exists())
        self.assertTrue(list((self.data / 'user-history').glob('*.zip')))
        self.assertEqual(self.run_cmd('check')[0], 0)

    def test_a_store_fault_stops_before_anything_is_written(self):
        p = next((self.data / 'user' / 'notes').glob('*.json'))
        p.write_text(p.read_text(encoding='utf-8').replace('[[', '[[ore:no_such_ore|x]] [[', 1), encoding='utf-8')
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 1, lines)
        self.assertFalse(self.app.exists())
        self.assertFalse(self.plan.exists())
        _n, status = load_script((self.data / 'app' / 'build-status.js').read_bytes())
        self.assertFalse(status['ok'])


class Declarations(unittest.TestCase):
    def test_sections_are_sound(self):
        self.assertEqual(sections.problems(), [])

    def test_ids_follow_the_rule(self):
        self.assertEqual(ids.ident('BP_CRAFT_Broker'), 'bp_craft_broker')
        self.assertEqual(ids.ident('home-port'), 'home_port')
        self.assertEqual(ids.split_addr('ship_item:powr_x'), ('ship_item', 'powr_x'))
        for bad in ('ship:EXMP', 'ship', 'ship:a b', 3):
            with self.assertRaises(ids.IdError):
                ids.split_addr(bad)

    def test_script_is_the_stores_form(self):
        from scguide import user
        self.assertEqual(C.script('x', {'a': '<b>"é'}), user.script('x', {'a': '<b>"é'}))
        self.assertEqual(C.status_bytes(), user.status_bytes([]))


class PlanDefault(unittest.TestCase):
    """X1-R3 (the cutover, 2026-12-15): `build` and `check` write and check dashboard/data/plan.json by default, but
    only from the default data folder; another --data touches no plan.json unless --plan-out names one, and
    --no-plan wins over both. Only Run is constructed here, which writes nothing: no test runs a real build
    without --data."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_plan_default_'))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def plan_out(self, *argv):
        return C.Run(C.parse_args(list(argv))).plan_out

    def test_the_default_data_folder_gets_the_plan(self):
        for cmd in ('build', 'check'):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.plan_out(cmd), C.PLAN_OUT)
                self.assertEqual(self.plan_out(cmd, '--data', str(C.common.DATA)), C.PLAN_OUT)

    def test_another_data_folder_gets_none(self):
        for cmd in ('build', 'check'):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.plan_out(cmd, '--data', str(self.tmp)))
                self.assertIsNone(self.plan_out(cmd, '--data', str(self.tmp), '--channel', 'ptu'))

    def test_plan_out_names_one_with_either_data_folder(self):
        for cmd in ('build', 'check'):
            for data in ((), ('--data', str(self.tmp))):
                with self.subTest(cmd=cmd, data=data):
                    self.assertEqual(self.plan_out(cmd, '--plan-out', 'x.json', *data), Path('x.json'))

    def test_no_plan_gives_none_also_beside_plan_out(self):
        for cmd in ('build', 'check'):
            for data in ((), ('--data', str(self.tmp))):
                for extra in ((), ('--plan-out', 'x.json')):
                    with self.subTest(cmd=cmd, data=data, extra=extra):
                        self.assertIsNone(self.plan_out(cmd, '--no-plan', *extra, *data))

    def test_constructing_a_run_writes_nothing(self):
        before = C.PLAN_OUT.stat().st_mtime_ns if C.PLAN_OUT.exists() else None
        for cmd in ('build', 'check'):
            self.plan_out(cmd)
            self.plan_out(cmd, '--data', str(self.tmp))
        self.assertEqual(C.PLAN_OUT.stat().st_mtime_ns if C.PLAN_OUT.exists() else None, before)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_ptu_status_stays_in_its_channel(self):
        """R-T1: a ptu build's build-status.js is under app/ptu/; live's stays at app/build-status.js."""
        live = C.Run(C.parse_args(['build', '--data', 'd']))
        ptu = C.Run(C.parse_args(['build', '--data', 'd', '--channel', 'ptu']))
        self.assertEqual(live.status, Path('d') / 'app' / 'build-status.js')
        self.assertEqual(ptu.status, Path('d') / 'app' / 'ptu' / 'build-status.js')


class OnK1Catalog(unittest.TestCase):
    """The blueprint adapter on the table K1 really writes (kb build of K1's fixture file alone, so another stage's
    file cannot change what it joins: tools/guide_test_support.py)."""

    def test_catalog_shape(self):
        with tempfile.TemporaryDirectory() as td:
            data = Path(td) / 'data'
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                import guide
                fx = stage_fixture('blueprints', Path(td) / 'fx')
                self.assertEqual(guide.main(['kb', 'build', '--fixture', str(fx), '--data', str(data), '--only', 'blueprints'], names=[]), 0)
            lines = []
            rc = C.main(['build', '--data', str(data), '--ref', str(CFIX / 'reference'), '--no-plan'],
                        store=None, out=lines.append)
            self.assertEqual(rc, 0, lines)
            det = {}
            for p in (data / 'app' / 'live').glob('blueprints.d*.js'):
                det.update(load_script(p.read_bytes())[1]['records'])
            self.assertIn('bp:bp_craft_broker', det)
            self.assertIn(['pool:pool_broker', 'Pool_Broker'], det['bp:bp_craft_broker']['links']['pool'])
            self.assertIn(['bp:bp_craft_broker', 'Broker Piece'], det['pool:pool_broker']['back']['blueprints'])
            # no contracts table here: every award stays as words on its pool, under the back name
            self.assertTrue(any(l.startswith('UNJOINED  contract pool pool') for l in lines), lines)


class CommandLine(Base):
    """`python tools/guide.py build` and `check` as the user runs them (the lead's ask, T860)."""

    def test_guide_py_build_and_check(self):
        args = ['--data', str(self.data), '--ref', str(self.ref), '--no-plan']
        r = subprocess.run([sys.executable, str(TOOLS / 'guide.py'), 'build'] + args,
                           capture_output=True, text=True, cwd=str(TOOLS.parent))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('check: app data current', r.stdout)
        r = subprocess.run([sys.executable, str(TOOLS / 'guide.py'), 'check'] + args,
                           capture_output=True, text=True, cwd=str(TOOLS.parent))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (self.app / 'search.00.js').write_bytes(b'x')
        r = subprocess.run([sys.executable, str(TOOLS / 'guide.py'), 'check'] + args,
                           capture_output=True, text=True, cwd=str(TOOLS.parent))
        self.assertEqual(r.returncode, 1)
        self.assertIn('search.00.js is out of date', r.stdout)


class StubStore:
    """J1's store module with its build or its check answered otherwise (review T873 findings 9, 12)."""

    def __init__(self, real, build_rc=None, check_rc=None, fault=None):
        self.real, self.build_rc, self.check_rc, self.fault = real, build_rc, check_rc, fault

    def __getattr__(self, name):
        return getattr(self.real, name)

    def build(self, paths, index, out=print):
        rc = self.real.build(paths, index, out=out)        # every file of the store written, as in life
        if self.fault:                                      # and then its status naming a fault, as user.build's
            paths.status.write_bytes(self.real.status_bytes([self.real.Fault('build', '', self.fault)]))
        return rc if self.build_rc is None else self.build_rc

    def check(self, paths, index, out=print):
        return self.real.check(paths, index, out=out) if self.check_rc is None else self.check_rc


class FixRoundT873(Base):
    """Review T873's findings 6 and 9 to 13 (the fix round T877): each test fails on 942268d's compile."""
    store = True

    def status(self):
        return load_script((self.data / 'app' / 'build-status.js').read_bytes())[1]

    def add_record(self, key, **fields):
        def fn(doc):
            doc['records'][key] = dict({'id': key, 'kind': 'org', 'name': 'Added Org'}, **fields)
        self.edit(self.game_json('reputation'), fn)

    # finding 6: an unreadable table is a fault, never an empty table
    def test_f6_an_unreadable_game_table_fails_naming_it(self):
        p = self.game_json('fps_weapons')
        p.unlink()
        p.mkdir()                                       # read_bytes() fails as on a locked or denied file
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2, lines)
        self.assertTrue(any('fps_weapons.json could not be read' in l for l in lines), lines)
        self.assertFalse(self.app.exists())
        self.assertFalse(self.status()['ok'])
        gone = self.root / 'gone.json'                  # a file gone since the folder was listed
        with self.assertRaises(C.BuildError):
            C.read_json(gone)
        self.assertIsNone(C.read_json(gone, missing_ok=True))

    def test_f6_a_table_that_is_no_object_and_an_unreadable_reused_one_fail(self):
        self.game_json('fps_weapons').write_text('null', encoding='utf-8')
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2, lines)
        self.assertTrue(any('fps_weapons.json is no JSON object' in l for l in lines), lines)
        self.game_json('fps_weapons').unlink()
        (self.ref / 'ships.json').unlink()
        (self.ref / 'ships.json').mkdir()
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2, lines)
        self.assertTrue(any('ships.json could not be read' in l for l in lines), lines)
        (self.ref / 'ships.json').rmdir()               # a reused table that is not there is only missing
        self.game_json('ship_specs').unlink()            # it extends ships
        shutil.rmtree(self.data / 'user')               # the store links ships
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 0, lines)
        man = load_script((self.app / 'manifest.js').read_bytes())[1]
        self.assertTrue(man['tables']['ships'].get('missing'))

    # finding 9: a build is all or nothing, the store's part included
    def snapshot_after_a_change(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        before = self.files()
        self.assertEqual([n for n in before if re.match(r'.*\.d01\.js\Z', n)], [])
        self.add_record('added_org')                     # the game files change
        p = next((self.data / 'user' / 'notes').glob('*.json'))
        doc = json.loads(p.read_text(encoding='utf-8'))
        doc['title'] += ' changed'
        p.write_text(json.dumps(doc), encoding='utf-8')  # and so may the store's
        return before

    def failing_build(self, store=None):
        old = C.CHUNK_LIMIT
        C.CHUNK_LIMIT = SMALL_CHUNK                              # more chunks: the build adds files of its own
        try:
            return self.run_cmd('build', store=store)
        finally:
            C.CHUNK_LIMIT = old

    def test_f9_a_store_build_that_fails_late_puts_every_file_back(self):
        before = self.snapshot_after_a_change()
        store = StubStore(C.store_module(), build_rc=1, fault='could not write user.js (held)')
        rc, lines = self.failing_build(store=store)
        self.assertEqual(rc, 1, lines)
        self.assertEqual(self.files(), before)          # game files, the store's files, the files it added
        self.assertFalse(self.status()['ok'])
        self.assertIn("the store's build failed (exit 1)", self.status()['fault'])
        self.assertIn('could not write user.js (held)', self.status()['fault'])
        self.assertEqual(self.run_cmd('build')[0], 0)    # and the next build writes the change
        self.assertNotEqual(self.files(), before)

    def test_f9_a_manifest_that_cannot_be_written_puts_every_file_back(self):
        before = self.snapshot_after_a_change()
        real, calls = C.write_file, []

        def write_file(path, data):
            if Path(path).name == 'manifest.js' and not calls:
                calls.append(path)
                raise PermissionError(13, 'held by a reader', str(path))
            return real(path, data)
        C.write_file = write_file
        try:
            rc, lines = self.failing_build()
        finally:
            C.write_file = real
        self.assertEqual(rc, 1, lines)
        self.assertEqual(calls and Path(calls[0]).name, 'manifest.js')
        self.assertEqual(self.files(), before)
        self.assertFalse(self.status()['ok'])
        self.assertIn('manifest.js', self.status()['fault'])

    # finding 10: no NaN reaches app data
    def test_f10_a_nan_in_an_input_fails_naming_the_table_and_record(self):
        for bad in ('NaN', '-Infinity', '1e999'):
            def fn(doc):
                doc['ships']['EXMP_Hauler']['mass'] = '@@'
            self.edit(self.ref / 'ships.json', fn)
            p = self.ref / 'ships.json'
            p.write_text(p.read_text(encoding='utf-8').replace('"@@"', bad), encoding='utf-8')
            rc, lines = self.run_cmd('build')
            self.assertEqual(rc, 2, (bad, lines))
            self.assertTrue(any('ships.json: ships.EXMP_Hauler.mass is %s' % bad in l for l in lines), lines)
            self.assertFalse(self.app.exists())
            p.write_text(p.read_text(encoding='utf-8').replace(bad, '1', 1), encoding='utf-8')

    def test_f10_the_writer_refuses_nan(self):
        for v in (float('nan'), float('inf')):
            with self.assertRaises(C.BuildError):
                C.script('ships.d00', {'records': {'ship:x': {'mass': v}}})

    # finding 11: a new table's ids follow the id rule
    def test_f11_a_new_tables_id_outside_the_rule_fails(self):
        self.add_record('Exmp-Bad')
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2, lines)
        self.assertTrue(any("'Exmp-Bad' is no id of the id rule" in l and 'reputation' in l for l in lines), lines)
        self.assertFalse(self.app.exists())

    def test_f11_a_side_maps_id_outside_the_rule_fails(self):
        def fn(doc):
            doc['loose_ranks']['Bad Rank'] = {'name': 'Bad Rank'}
        self.edit(self.game_json('reputation'), fn)
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2, lines)
        self.assertTrue(any("loose_ranks key 'Bad Rank'" in l for l in lines), lines)

    # finding 12: the three rules the review's mutations left uncaught
    def test_f12_a_back_link_is_listed_once(self):
        def fn(doc):
            r = doc['records']['test_guild']
            r['links']['ladder'] = r['links']['ladder'] * 2      # the same link twice
        self.edit(self.game_json('reputation'), fn)
        self.assertEqual(self.run_cmd('build')[0], 0)
        d = self.details()
        backs = [v for det in d.values() for rel in det['back'].values() for v in [[e[0] for e in rel]]]
        self.assertTrue(backs)
        for b in backs:
            self.assertEqual(len(b), len(set(b)), b)
        self.assertEqual(d['org:test_guild']['links']['ladder'], [['ladder:guild_standing', 'Guild Standing']])
        self.assertEqual(d['ladder:guild_standing']['back']['orgs'], [['org:test_guild', 'Test Guild']])

    def test_f12_a_build_refuses_a_file_over_the_limit_and_writes_nothing(self):
        old = C.MAX_FILE
        C.MAX_FILE = 4000
        try:
            rc, lines = self.run_cmd('build')
        finally:
            C.MAX_FILE = old
        self.assertEqual(rc, 2, lines)
        self.assertTrue(any('over 4000 (R-C5)' in l for l in lines), lines)
        self.assertFalse(self.app.exists())

    def test_f12_check_holds_the_stores_files_to_the_manifests_hash(self):
        store = StubStore(C.store_module(), check_rc=0)       # a store whose own check sees nothing
        self.assertEqual(self.run_cmd('build', store=store)[0], 0)
        user_js = self.app / 'user.js'
        user_js.write_bytes(user_js.read_bytes() + b'\n')
        rc, lines = self.run_cmd('check', store=store)
        self.assertEqual(rc, 1, lines)
        self.assertIn("APP    user.js differs from the manifest's hash (run build)", lines)

    # finding 13
    def test_f13_game_markup_leaves_app_text(self):
        # keys the org's page declares (C3, R-C8: an undeclared key fails the build)
        self.add_record('marked_org', name='<EM4>Marked</EM4> Org',
                        lore={'description': 'A <EM4>bold</EM4>  word; <= 5 => \n<EM4>next</EM4> line',
                              'focus': ' two  spaces, no markup '})
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()['org:marked_org']
        self.assertEqual(det['name'], 'Marked Org')
        self.assertEqual(det['data']['lore']['description'], 'A bold word; <= 5 =>\nnext line')   # line breaks kept
        self.assertEqual(det['data']['lore']['focus'], ' two  spaces, no markup ')       # no markup: as it is
        s = self.search()
        self.assertIn('Marked Org', s['name'])
        rows = load_script((self.app / 'reputation.rows.js').read_bytes())[1]['rows']
        self.assertIn('Marked Org', [r[2] for r in rows])
        self.assertNotIn('<EM4>', ''.join(f.decode('ascii') for f in self.files().values()))
        det = self.details()['ladder:guild_standing']           # a string without markup stays as it is
        self.assertEqual(det['name'], 'Guild Standing')

    def test_f13_a_record_too_big_for_any_chunk_is_named(self):
        self.add_record('huge_org', lore={'description': 'x' * 5000})
        old = C.CHUNK_LIMIT
        C.CHUNK_LIMIT = SMALL_CHUNK
        try:
            rc, lines = self.run_cmd('build')
        finally:
            C.CHUNK_LIMIT = old
        self.assertEqual(rc, 2, lines)
        self.assertTrue(any('record org:huge_org is' in l and 'over %d' % SMALL_CHUNK in l for l in lines), lines)

    def test_f13_check_flags_a_stray_script(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        (self.app / 'evil.js').write_text('alert(1)', encoding='ascii')
        (self.app / 'notes.txt').write_text('a note', encoding='ascii')
        rc, lines = self.run_cmd('check')
        self.assertEqual(rc, 1, lines)
        self.assertEqual([l for l in lines if l.startswith('APP')],
                         ['APP    evil.js is a script no manifest names; no build wrote it (remove it)'])


class RulingT876(Base):
    """The 18 fixture cases of ruling T876, section 8 (`.claude/scbot/notes/T876/RULING.md`), each named
    c<NN>; every one fails on the compile of 875b7bf."""

    def rel(self, key):
        return self.manifest()['relations'][key]

    def gear(self, n, maker='maker:exmp'):
        """n more gear records with a maker link (a relation needs 50 links before its ceiling counts)."""
        def fn(doc):
            for i in range(n):
                doc['records']['exmp_gear_%03d' % i] = {'id': 'exmp_gear_%03d' % i, 'kind': 'gear',
                                                        'name': 'Gear %03d' % i, 'links': {'maker': [maker]}}
        self.edit(self.game_json('fps_weapons'), fn)

    def test_c01_ships_merge_orphan_bare_and_items(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        hauler = det['ship:exmp_hauler']
        self.assertEqual(hauler['table'], 'ships')
        self.assertEqual(hauler['data']['ship_specs']['flight'], {'scm': 200, 'max': 1000})
        self.assertEqual(hauler['data']['career'], 'Transport')                  # ships.json's data kept
        self.assertEqual([e[0] for e in hauler['links']['maker']], ['maker:exmp'])
        self.assertEqual(len(hauler['links']['items']), 2)
        orphan = det['ship:exmp_powersuit']
        self.assertEqual((orphan['table'], orphan['section']), ('ships', 'ships'))
        self.assertEqual({k: orphan['data'][k] for k in ('name', 'kind', 'no_base', 'maker')},
                         {'name': 'Example Power Suit', 'kind': 'suit', 'no_base': True, 'maker': 'Example Works'})
        self.assertEqual(orphan['data']['ship_specs']['class'], 'EXMP_PowerSuit')
        self.assertNotIn('ship_specs', det['ship:exmp_digger']['data'])             # the bare row builds
        rows = load_script((self.app / 'ships.rows.js').read_bytes())[1]['rows']
        self.assertEqual(sorted(r[1] for r in rows), ['exmp_digger', 'exmp_hauler', 'exmp_powersuit'])
        for item in ('exmp_hauler_paint_red', 'exmp_hauler_blade'):
            d = det['ship_item:' + item]
            self.assertEqual((d['table'], d['section']), ('ship_specs', 'ship-items'))
        rows = load_script((self.app / 'ship_specs.rows.js').read_bytes())[1]
        self.assertEqual({r[1]: r[5:8] for r in rows['rows']},      # the declared columns; C3's _cat after them
                         {'exmp_hauler_paint_red': ['paint', 1, 'Example Works'],
                          'exmp_hauler_blade': ['flight blade', 1, 'Example Works']})
        man = self.manifest()['tables']
        self.assertEqual(man['ship_specs']['extends'],
                         [{'table': 'ships', 'kind': 'ship', 'merged': 1, 'orphans': 1, 'bare': 1}])
        self.assertEqual(man['ship_specs']['count'], 2)

    def test_c02_the_specs_variant_wins(self):
        def ships(doc):
            doc['ships']['EXMP_Teach'] = {'name': 'Example Teach', 'kind': 'ship', 'maker': 'Example Works',
                                          'variant': 'npc or special', 'src': 'game'}
            doc['ships']['EXMP_Drone'] = {'name': 'Example Drone', 'kind': 'ship', 'src': 'game'}
            doc['ships']['EXMP_Hauler_Template'] = {'name': 'Example Hauler', 'kind': 'ship',
                                                    'variant': 'npc or special', 'src': 'game'}

        def specs(doc):
            doc['records']['exmp_teach'] = {'id': 'exmp_teach', 'kind': 'ship', 'name': 'Example Teach'}
            doc['records']['exmp_drone'] = {'id': 'exmp_drone', 'kind': 'ship', 'name': 'Example Drone',
                                            'variant': 'ai'}
        self.edit(self.ref / 'ships.json', ships)
        self.edit(self.game_json('ship_specs'), specs)
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertNotIn('_variant', det['ship:exmp_teach']['data'])
        self.assertEqual(det['ship:exmp_teach']['data']['variant'], 'npc or special')   # ships.json not edited
        self.assertEqual(det['ship:exmp_drone']['data']['_variant'], 'ai')
        self.assertEqual(det['ship:exmp_hauler_template']['data']['_variant'], 'npc or special')
        rows = load_script((self.app / 'ships.rows.js').read_bytes())[1]
        col = 4 + [c[0] for c in rows['columns']].index('_variant')
        self.assertEqual({r[1]: r[col] for r in rows['rows'] if r[1] != 'exmp_powersuit'},
                         {'exmp_hauler': None, 'exmp_digger': None, 'exmp_teach': None, 'exmp_drone': 'ai',
                          'exmp_hauler_template': 'npc or special'})
        self.assertIn('_variant', sections.TABLES['ships']['facets'])
        self.assertEqual(self.manifest()['tables']['ship_specs']['extends'][0]['bare'], 2)

    def test_c03_a_ships_items_read_back_as_fitted_on(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        for item in ('powr_exmp_s01_spark', 'cool_exmp_s01_chill'):
            back = det['ship_item:' + item]['back']
            self.assertEqual(back['fitted_on'], [['ship:exmp_hauler', 'Example Hauler']])
            self.assertNotIn('carried_by', back)
            self.assertNotIn('items_of', back)

    def test_c04_org_ladder_and_faction_read_back_by_the_registry(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['ladder:guild_standing']['back']['orgs'], [['org:test_guild', 'Test Guild']])
        self.assertEqual(det['org:test_guild']['back']['factions'], [['faction:exmp_pirates', 'Example Pirates']])
        for a in ('ladder:guild_standing', 'org:test_guild'):
            self.assertNotIn('ladders', det[a]['back'])
        self.assertNotIn('orgs', det['ladder:guild_standing']['back'].get('contracts', []))
        self.assertEqual([e[0] for e in det['ladder:guild_standing']['back']['contracts']],
                         ['contract:guild_job_01', 'contract:test_main'])        # only contracts, by their ladder link

    def test_c05_a_resources_ores_and_blueprints_apart(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        back = self.details()['resource:ferrite_ore']['back']
        self.assertEqual(back['ores'], [['ore:ferrite', 'Ferrite']])
        self.assertEqual(back['blueprints'], [['bp:bp_craft_exmp_rifle_01', 'Example Rifle']])

    def test_c06_an_undeclared_relation_fails_naming_record_and_triple(self):
        self.edit(self.game_json('fps_weapons'), lambda d: d['records']['exmp_rifle_01']['links'].update(
            items=['ship_item:powr_exmp_s01_spark']))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        text = '\n'.join(lines)
        self.assertIn('exmp_rifle_01', text)
        self.assertIn('gear -items-> ship_item is not declared', text)
        self.assertFalse(self.app.exists())

    def test_c07_a_hard_link_to_no_record_and_one_in_another_case_fail(self):
        for target in ('ship_item:nobody', 'ship_item:POWR_exmp_s01_spark'):
            self.edit(self.game_json('ship_specs'), lambda d: d['records']['exmp_hauler']['links'].update(
                items=[target]))
            rc, lines = self.run_cmd('build')
            self.assertEqual(rc, 2, lines)
            self.assertIn(target, '\n'.join(lines))
            self.assertIn('exmp_hauler', '\n'.join(lines))

    def test_c08_a_soft_link_to_no_record_is_kept_as_words_then_fails_past_the_ceiling(self):
        # gear -maker-> maker has a ceiling of 1 %: 120 links (the ruling's 60 cannot hold one miss under 1 %):
        # 118 here, and the fixture's rifle and its magazine (T886)
        self.gear(118)
        self.edit(self.game_json('fps_weapons'), lambda d: d['records']['exmp_gear_000']['links'].update(
            maker=['maker:nobody_one']))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 0, lines)
        det = self.details()
        self.assertEqual(det['gear:exmp_gear_000']['unlinked'], {'maker': ['maker:nobody_one']})
        self.assertEqual({k: self.rel('gear maker maker')[k] for k in ('links', 'unjoined', 'ceiling', 'mode')},
                         {'links': 120, 'unjoined': 1, 'ceiling': 1, 'mode': 'soft'})
        self.assertTrue(any(l.startswith('UNJOINED  gear maker maker: 1 of 120') for l in lines), lines)
        self.edit(self.game_json('fps_weapons'), lambda d: d['records']['exmp_gear_001']['links'].update(
            maker=['maker:nobody_two']))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        text = '\n'.join(lines)
        self.assertIn('relation gear -maker-> maker: 2 of 120 links join no record (1.7 %, ceiling 1 %)', text)
        self.assertIn('maker:nobody_one', text)
        self.assertIn('maker:nobody_two', text)

    def test_c09_under_fifty_links_no_ceiling_applies(self):
        def fn(doc):
            opts = doc['blueprints']['BP_CRAFT_EXMP_Rifle_01']['tiers'][0]['slots'][0]['options']
            for r in ('Plainium', 'Gemstone', 'Testium (Ore)', 'Nada1', 'Nada2', 'Nada3', 'Nada4'):
                opts.append({'kind': 'resource', 'resource': r, 'ore': None, 'amount': 0.1})
        self.edit(self.game_json('blueprints'), fn)
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 0, lines)
        r = self.rel('bp resource resource')
        self.assertEqual((r['links'], r['unjoined'], r['ceiling']), (10, 5, 5))

    def test_c10_a_pool_that_lists_a_blueprint_links_it_once(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['bp:bp_craft_exmp_plate_01']['links']['pool'], [['pool:pool_guild', 'Pool_Guild']])
        self.assertEqual(det['bp:bp_craft_exmp_rifle_01']['links']['pool'], [['pool:pool_guild', 'Pool_Guild']])
        self.assertEqual([e[0] for e in det['pool:pool_guild']['back']['blueprints']],
                         ['bp:bp_craft_exmp_plate_01', 'bp:bp_craft_exmp_rifle_01'])
        self.assertNotIn('pool', det['pool:pool_guild']['links'])
        self.assertEqual(self.rel('bp pool pool')['links'], 3)                # stated three times, two pairs

    def test_c11_a_pools_awards_joined_cut_or_kept_as_words(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['contract:guild_job_01']['links']['pool'], [['pool:pool_guild', 'Pool_Guild']])
        self.assertEqual(det['pool:pool_guild']['unlinked'], {'contracts': ['Ghost_Job_Easy'],
                                                             'giver': ['Nobody Known']})
        self.assertEqual(det['pool:pool_guild']['back']['contracts'], [['contract:guild_job_01', 'Guild Job']])
        r = self.rel('contract pool pool')
        self.assertEqual((r['links'], r['unjoined']), (4, 1))   # briefs 1, the awards 3 (one cut of its ending)

    def test_c12_a_contracts_giver_by_a_unique_name(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['contract:guild_job_01']['links']['giver'], [['giver:shady_giver', 'Shady Giver']])
        self.assertEqual(det['contract:test_main']['links']['giver'], [['org:test_guild', 'Test Guild']])
        self.assertEqual(det['contract:test_broker']['unlinked'], {'giver': ['Twin Guild']})   # two orgs share it
        self.assertEqual(det['contract:odd_job']['unlinked'], {'giver': ['Nobody Known']})
        self.assertNotIn('giver', det['contract:test_broker']['links'])

    def test_c13_a_contracts_ladder_carries_its_rank_band(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['contract:guild_job_01']['links']['ladder'],
                         [['ladder:guild_standing', 'Guild Standing', [2, 4]]])
        self.assertIn(['contract:guild_job_01', 'Guild Job', [2, 4]], det['ladder:guild_standing']['back']['contracts'])
        self.assertIn(['ladder:guild_standing', 'Guild Standing', 'Member'], det['gear:exmp_rifle_01']['back']['rank_reward_of'])

    def test_c14_mission_extras_plain_fields_are_links(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['giver:shady_giver']['links']['org'], [['org:test_guild', 'Test Guild']])
        self.assertIn(['giver:shady_giver', 'Shady Giver'], det['org:test_guild']['back']['givers'])
        old = det['contract:old_job_1']['links']
        self.assertEqual(old['giver'], [['giver:shady_giver', 'Shady Giver']])
        self.assertEqual(old['requires'], [['contract:old_job_2', 'Old Job Two']])
        self.assertEqual(old['rep_org'], [['org:test_guild', 'Test Guild']])        # once per contract
        self.assertEqual(old['rep_ladder'], [['ladder:guild_standing', 'Guild Standing']])
        self.assertEqual(det['contract:old_job_2']['back']['required_by'], [['contract:old_job_1', 'Old Job One']])
        self.assertIn(['contract:old_job_1', 'Old Job One'], det['ladder:guild_standing']['back']['rep_contracts'])
        self.assertEqual(self.rel('contract rep_org org')['links'], 1)

    def test_c15_places_extra_makers_and_places(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['maker:exmp']['table'], 'places_extra')
        rows = load_script((self.app / 'places_extra.rows.js').read_bytes())[1]['rows']
        self.assertEqual([r[:3] for r in rows], [['maker', 'exmp', 'Example Works']])
        home = det['place:home_port']
        self.assertEqual(home['table'], 'locations')
        self.assertEqual(home['data']['places_extra']['amenities'], ['refinery'])
        self.assertEqual(home['links']['jurisdiction'], [['jurisdiction:exsyslaw', 'Exsys Law']])
        self.assertEqual(home['links']['parent'], [['place:exmo', 'Exmo']])     # the star map's parent
        self.assertEqual(self.manifest()['tables']['places_extra']['extends'],
                         [{'table': 'locations', 'kind': 'place', 'merged': 3, 'orphans': 0, 'bare': 2}])
        self.edit(self.game_json('places_extra'), lambda d: d['places'].update(
            {'not-a-place': {'place': 'not-a-place', 'starmap': []}}))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        self.assertIn('place:not_a_place', '\n'.join(lines))

    def test_c16_an_ores_spots_and_a_shops_places(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual([e[0] for e in det['ore:ferrite']['links']['found']], ['place:far_station', 'place:field_one'])
        self.assertEqual([e[0] for e in det['shop:scshop_exmp_rifles']['links']['place']],
                         ['place:far_station', 'place:field_one', 'place:home_port'])
        self.assertIn(['ore:ferrite', 'Ferrite'], det['place:field_one']['back']['ores'])
        self.assertIn(['shop:scshop_exmp_rifles', 'Example Rifles'], det['place:field_one']['back']['shops'])

    def test_c17_the_search_index_in_parts(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        whole = load_script((self.app / 'search.00.js').read_bytes())[1]
        self.assertEqual(self.manifest()['search'], {'files': ['search.00.js'], 'count': len(whole['kind'])})
        (self.app / 'search.js').write_bytes(b'SCG.put("search", JSON.parse("{}"));\n')   # a leftover of before
        real = C.SEARCH_PART
        C.SEARCH_PART = 1500
        try:
            rc, lines = self.run_cmd('build')
            self.assertEqual(rc, 0, lines)
            first = self.files()
            man = self.manifest()
            self.assertGreaterEqual(len(man['search']['files']), 2)
            self.assertEqual(man['search']['count'], len(whole['kind']))
            for name in man['search']['files']:
                self.assertLessEqual(len(first[name]), 1500, name)
                self.assertEqual(man['files'][name], C.sha(first[name]))
            self.assertEqual(self.search(), whole)
            self.assertNotIn('search.js', first)
            self.assertIn('gone   search.js', lines)
            shutil.rmtree(self.data / 'app')
            self.assertEqual(self.run_cmd('build')[0], 0)
            self.assertEqual(self.files(), first)
        finally:
            C.SEARCH_PART = real

    def test_c18_a_name_with_odd_whitespace_is_clean_everywhere(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        self.assertEqual(self.details()['ship:exmp_digger']['name'], 'Example Digger')
        rows = load_script((self.app / 'ships.rows.js').read_bytes())[1]['rows']
        self.assertIn('Example Digger', [r[2] for r in rows])
        s = self.search()
        self.assertEqual(s['name'][s['id'].index('exmp_digger')], 'Example Digger')
        tables, files, missing = C.load_tables(self.data / 'game' / 'live', self.ref)
        index = C.compile_game(tables, files, missing, [], 'live')[3]
        self.assertEqual(index['ship:exmp_digger'], 'Example Digger')

    def test_an_undeclared_alternative_kind_fails_though_another_joins(self):
        saved = sections.RELATIONS.pop(('bp', 'makes', 'item'))
        try:
            rc, lines = self.run_cmd('build')
        finally:
            sections.RELATIONS[('bp', 'makes', 'item')] = saved
        self.assertEqual(rc, 2)
        self.assertIn('bp -makes-> item is not declared', '\n'.join(lines))

    def test_the_star_maps_parent_wins_over_the_body(self):
        def fn(doc):
            doc['places']['field-one'] = {'place': 'field-one', 'starmap': ['exmp_field']}
            doc['starmap']['exmp_field'] = {'id': 'exmp_field', 'name': 'Field One', 'parent': 'exmp_homeport'}
        self.edit(self.game_json('places_extra'), fn)
        self.assertEqual(self.run_cmd('build')[0], 0)
        d = self.details()['place:field_one']
        self.assertEqual(d['links']['parent'], [['place:home_port', 'Home Port']])
        self.assertNotIn('unlinked', d)                  # the body word 'Nowhere Moon' is not joined
        self.assertEqual(d['data']['body'], 'Nowhere Moon')

    def test_an_older_contracts_giver_link_wins_over_its_text(self):
        self.edit(self.game_json('mission_extras'), lambda d: d['records']['old_job_1'].update(
            giver='~mission(Contractor|ExmpFrom)'))
        self.assertEqual(self.run_cmd('build')[0], 0)
        self.assertEqual(self.details()['contract:old_job_1']['links']['giver'], [['giver:shady_giver', 'Shady Giver']])

    def test_a_weapons_stock_parts_read_back_as_stock_part_of(self):
        """K5's `links.stock_parts` (T886, the lead's ruling): declared hard, gear to gear, read back on the part
        as `stock_part_of`, with the words "Stock parts" / "Stock part of"; a link to no record fails by name."""
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['gear:exmp_rifle_01']['links']['stock_parts'],
                         [['gear:exmp_rifle_01_mag', 'Example Rifle Magazine']])
        self.assertEqual(det['gear:exmp_rifle_01_mag']['back']['stock_part_of'],
                         [['gear:exmp_rifle_01', 'Example Rifle']])
        spec = sections.RELATIONS[('gear', 'stock_parts', 'gear')]
        self.assertEqual((spec['mode'], spec['ceiling'], spec['back'], spec['label'], spec['back_label']),
                         ('hard', None, 'stock_part_of', 'Stock parts', 'Stock part of'))
        rel = self.rel('gear stock_parts gear')
        self.assertEqual((rel['links'], rel['unjoined'], rel['mode']), (1, 0, 'hard'), rel)
        self.edit(self.game_json('fps_weapons'), lambda d: d['records']['exmp_rifle_01']['links'].update(
            stock_parts=['gear:exmp_rifle_01_gone']))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2, lines)
        self.assertIn('gear:exmp_rifle_01_gone', '\n'.join(lines))
        self.assertIn('exmp_rifle_01', '\n'.join(lines))

    def test_the_registry_holds_the_rulings_rows_and_is_sound(self):
        self.assertEqual(sections.problems(), [])
        # 39 rows, contract giver twice, and T886's stock parts (the lead's ruling, after the ruling's 39), and the
        # five of the contract boards and guilds (T1077)
        self.assertEqual(len({(s, r) for s, r, _d in sections.RELATIONS}), 39 + 5)
        self.assertEqual(sections.RELATIONS[('ship_item', 'maker', 'maker')]['ceiling'], 1)
        self.assertEqual(sections.RELATIONS[('contract', 'giver', 'org')]['ceiling'], None)
        # a second relation onto `set` with the back name `contracts` but other words
        sections.RELATIONS[('shop', 'set', 'set')] = dict(sections.RELATIONS[('contract', 'set', 'set')],
                                                         back_label='Something else')
        try:
            self.assertTrue(any('two labels' in p for p in sections.problems()))
        finally:
            del sections.RELATIONS[('shop', 'set', 'set')]
        saved = dict(sections.RELATIONS[('pool', 'giver', 'org')])
        try:
            sections.RELATIONS[('pool', 'giver', 'org')]['ceiling'] = 50
            self.assertTrue(any('differ in mode or ceiling' in p for p in sections.problems()))
        finally:
            sections.RELATIONS[('pool', 'giver', 'org')] = saved
        self.assertEqual(sections.problems(), [])
        self.assertTrue(all(d.get('label') for d in sections.TABLES.values()))


if __name__ == '__main__':
    unittest.main()
