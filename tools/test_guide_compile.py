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
PUT = re.compile(r'SCG\.put\(("[^"]*"), JSON\.parse\((".*")\)\);\n\Z', re.S)


def load_script(data):
    m = PUT.match(data.decode('ascii'))
    assert m, data[:80]
    return json.loads(m.group(1)), json.loads(json.loads(m.group(2)))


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
        self.edit(self.game_json('fps_weapons'),
                  lambda d: d['records']['exmp_rifle_01']['links'].update(maker=['maker:nobody']))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        text = '\n'.join(lines)
        self.assertIn('exmp_rifle_01', text)
        self.assertIn('maker:nobody', text)
        self.assertEqual({k: v for k, v in self.files().items()}, before)    # the last good data stays
        _n, status = load_script((self.data / 'app' / 'build-status.js').read_bytes())
        self.assertFalse(status['ok'])
        self.assertIn('maker:nobody', status['fault'])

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
        self.assertEqual(man['unjoined'], {'blueprints resource resource': 1, 'contracts set set': 1,
                                           'locations parent place': 1})
        self.assertTrue(any(l.startswith('UNJOINED  contracts set set: 1') for l in lines))

    def test_rc3_every_link_walks_both_ways(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        walked = 0
        for a, d in det.items():
            for rel, pairs in d['links'].items():
                for t, _name in pairs:
                    self.assertIn([a, d['name']], det[t]['back'].get(sections.inverse(rel), []), (a, rel, t))
                    walked += 1
            for inv, pairs in d['back'].items():
                for s, _name in pairs:
                    rels = [r for r in det[s]['links'] if sections.inverse(r) == inv]
                    self.assertTrue(any([a, d['name']] in det[s]['links'][r] for r in rels), (a, inv, s))
        self.assertGreater(walked, 12)
        # a relation one table declares shows on the other side (ship_specs -> ship_item)
        self.assertIn(['ship:exmp_hauler', 'Example Hauler'],
                      det['ship_item:powr_exmp_s01_spark']['back']['carried_by'])
        # bp <-> pool declared on both sides: each side has both directions
        self.assertIn(['pool:pool_guild', 'Pool_Guild'], det['bp:bp_craft_exmp_rifle_01']['back']['blueprint_of'])
        self.assertIn(['bp:bp_craft_exmp_rifle_01', 'Example Rifle'], det['pool:pool_guild']['back']['blueprints'])

    def test_rc4_every_link_carries_its_targets_name(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        n = 0
        for d in det.values():
            for part in ('links', 'back'):
                for pairs in d[part].values():
                    for t, name in pairs:
                        self.assertEqual(name, det[t]['name'])
                        n += 1
        self.assertGreater(n, 25)

    def test_rc5_chunks_stay_under_the_limit_and_check_flags_a_big_file(self):
        old = C.CHUNK_LIMIT
        C.CHUNK_LIMIT = 1600
        try:
            rc, lines = self.run_cmd('build')
            self.assertEqual(rc, 0, lines)
            man = load_script((self.app / 'manifest.js').read_bytes())[1]
            self.assertGreater(max(t.get('chunks', 0) for t in man['tables'].values()), 1)
            for name, data in self.files().items():
                if re.match(r'.*\.d\d+\.js\Z', name):
                    self.assertLessEqual(len(data), 1600, name)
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
        C.CHUNK_LIMIT = 1600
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
            for word in ('p4k', 'GameSource', 'Game2.dcb', 'gameplan_catalog'):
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
        self.assertNotIn('ship_specs', man['tables'])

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
        self.assertIn('ship_components', text)
        self.assertIn('mission_extras', text)

    def test_an_undeclared_table_fails(self):
        shutil.copy(self.game_json('mission_extras'), self.game_json('mystery'))
        self.edit(self.game_json('mystery'), lambda d: d.update(records={}))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        self.assertIn('mystery', '\n'.join(lines))

    def test_an_extension_of_no_record_fails(self):
        self.edit(self.game_json('ship_specs'), lambda d: d['records'].update(
            exmp_ghost=dict(d['records']['exmp_hauler'], id='exmp_ghost')))
        rc, lines = self.run_cmd('build')
        self.assertEqual(rc, 2)
        self.assertIn('ship:exmp_ghost', '\n'.join(lines))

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
        s = load_script((self.app / 'search.js').read_bytes())[1]
        n = len(s['kind'])
        self.assertTrue(all(len(s[k]) == n for k in ('id', 'name', 'words')))
        self.assertEqual(n, len(self.details()))
        i = s['id'].index('exmp_hauler')
        self.assertIn('EXMP_Hauler', s['words'][i])

    def test_rows_carry_the_declared_columns(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        rows = load_script((self.app / 'ships.rows.js').read_bytes())[1]
        self.assertEqual(rows['columns'], sections.TABLES['ships']['columns'])
        row = next(r for r in rows['rows'] if r[1] == 'exmp_hauler')
        self.assertEqual(row[:4], ['ship', 'exmp_hauler', 'Example Hauler', 0])
        self.assertEqual(row[4:6], ['Example Hauler', 'Example Works'])

    def test_loose_ranks_are_records_and_ladders_carry_their_owner(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()
        self.assertEqual(det['rank:applicant_rank']['name'], 'Applicant')
        self.assertIn(['giver:shady_giver', 'Shady Giver'], det['rank:applicant_rank']['back']['rank_of'])
        rows = load_script((self.app / 'reputation.rows.js').read_bytes())[1]
        col = 4 + [c[0] for c in rows['columns']].index('_owner')
        owners = {r[1]: r[col] for r in rows['rows'] if r[0] == 'ladder'}
        self.assertEqual(owners, {'guild_standing': 'Test Guild', 'other_standing': 'Other Guild'})
        s = load_script((self.app / 'search.js').read_bytes())[1]
        self.assertIn('Other Guild', s['words'][s['id'].index('other_standing')])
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
        s = load_script((self.app / 'search.js').read_bytes())[1]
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


class NoPlanBeforeTheCutover(unittest.TestCase):
    """R-D2 over section 4.7 until X1: a build given no --plan-out writes no dashboard/data/plan.json."""

    def test_default_is_no_plan(self):
        run = C.Run(C.parse_args(['build']))
        self.assertIsNone(run.plan_out)
        self.assertIsNone(C.Run(C.parse_args(['check'])).plan_out)

    def test_ptu_status_stays_in_its_channel(self):
        """R-T1: a ptu build's build-status.js is under app/ptu/; live's stays at app/build-status.js."""
        live = C.Run(C.parse_args(['build', '--data', 'd']))
        ptu = C.Run(C.parse_args(['build', '--data', 'd', '--channel', 'ptu']))
        self.assertEqual(live.status, Path('d') / 'app' / 'build-status.js')
        self.assertEqual(ptu.status, Path('d') / 'app' / 'ptu' / 'build-status.js')

    def test_plan_out_names_one(self):
        self.assertEqual(C.Run(C.parse_args(['build', '--plan-out', 'x.json'])).plan_out, Path('x.json'))
        self.assertIsNone(C.Run(C.parse_args(['build', '--plan-out', 'x.json', '--no-plan'])).plan_out)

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
            self.assertIn(['bp:bp_craft_broker', 'Broker Piece'], det['pool:pool_broker']['back']['pools_of']
                          if 'pools_of' in det['pool:pool_broker']['back'] else det['pool:pool_broker']['back']['blueprints'])
            self.assertTrue(any(l.startswith('UNJOINED  blueprints contract contract') for l in lines), lines)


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
        (self.app / 'search.js').write_bytes(b'x')
        r = subprocess.run([sys.executable, str(TOOLS / 'guide.py'), 'check'] + args,
                           capture_output=True, text=True, cwd=str(TOOLS.parent))
        self.assertEqual(r.returncode, 1)
        self.assertIn('search.js is out of date', r.stdout)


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
        C.CHUNK_LIMIT = 1600                              # more chunks: the build adds files of its own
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
            r = doc['records']['guild_standing']
            r['links']['org'] = r['links']['org'] * 2      # the same link twice
        self.edit(self.game_json('reputation'), fn)
        self.assertEqual(self.run_cmd('build')[0], 0)
        d = self.details()
        backs = [v for det in d.values() for rel in det['back'].values() for v in [[t for t, _n in rel]]]
        self.assertTrue(backs)
        for b in backs:
            self.assertEqual(len(b), len(set(b)), b)
        self.assertEqual(d['ladder:guild_standing']['links']['org'], [['org:test_guild', d['org:test_guild']['name']]])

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
        self.add_record('marked_org', name='<EM4>Marked</EM4> Org', description='A <EM4>bold</EM4>  word; <= 5 => \n<EM4>next</EM4> line',
                        note=' two  spaces, no markup ')
        self.assertEqual(self.run_cmd('build')[0], 0)
        det = self.details()['org:marked_org']
        self.assertEqual(det['name'], 'Marked Org')
        self.assertEqual(det['data']['description'], 'A bold word; <= 5 =>\nnext line')   # line breaks kept
        self.assertEqual(det['data']['note'], ' two  spaces, no markup ')       # no markup: as it is
        s = load_script((self.app / 'search.js').read_bytes())[1]
        self.assertIn('Marked Org', s['name'])
        rows = load_script((self.app / 'reputation.rows.js').read_bytes())[1]['rows']
        self.assertIn('Marked Org', [r[2] for r in rows])
        self.assertNotIn('<EM4>', ''.join(f.decode('ascii') for f in self.files().values()))
        det = self.details()['ladder:guild_standing']           # a string without markup stays as it is
        self.assertEqual(det['name'], 'Guild Standing')

    def test_f13_a_record_too_big_for_any_chunk_is_named(self):
        self.add_record('huge_org', description='x' * 5000)
        old = C.CHUNK_LIMIT
        C.CHUNK_LIMIT = 1600
        try:
            rc, lines = self.run_cmd('build')
        finally:
            C.CHUNK_LIMIT = old
        self.assertEqual(rc, 2, lines)
        self.assertTrue(any('record org:huge_org is' in l and 'over 1600' in l for l in lines), lines)

    def test_f13_check_flags_a_stray_script(self):
        self.assertEqual(self.run_cmd('build')[0], 0)
        (self.app / 'evil.js').write_text('alert(1)', encoding='ascii')
        (self.app / 'notes.txt').write_text('a note', encoding='ascii')
        rc, lines = self.run_cmd('check')
        self.assertEqual(rc, 1, lines)
        self.assertEqual([l for l in lines if l.startswith('APP')],
                         ['APP    evil.js is a script no manifest names; no build wrote it (remove it)'])


if __name__ == '__main__':
    unittest.main()
