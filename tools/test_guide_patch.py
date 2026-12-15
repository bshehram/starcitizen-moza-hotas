"""Tests of SC Guide stage C2 (plan T854): `kb diff`, the PTU fence, the prev copy, `patch`, `ref fetch`,
`user relink`. Invented fixtures only (tools/scguide_fixture/patch/, and the K stages' fixture for the
fence); every child command of `patch` is a fake; nothing goes online; temporary folders only.

    python -B -m unittest discover -s tools -p "test_guide_patch.py"
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import guide  # noqa: E402
from scguide import diff as gdiff, ids, patch as gpatch, ref as gref, relink as grelink  # noqa: E402
from scguide import compile as gcompile  # noqa: E402

FIX = TOOLS / 'scguide_fixture' / 'patch'
KB_FIX = TOOLS / 'scguide_fixture'
COMPILE_REF = TOOLS / 'scguide_fixture' / 'compile' / 'reference'
OLD, NEW = 'ship_item:exmp_gun_old', 'ship_item:exmp_gun_new'


def run(argv, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = guide.main(argv, **kw)
    return code, buf.getvalue()


def git_init(root):
    for args in (['init', '-q'], ['config', 'user.email', 'fixture@example.invalid'], ['config', 'user.name', 'fixture'],
                 ['config', 'core.autocrlf', 'false']):
        subprocess.run(['git', '-C', str(root)] + args, check=True, capture_output=True)


class Tree(unittest.TestCase):
    """A temporary root (a git repo) with data/game/{prev,live} and data/user from the fixture."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        git_init(self.root)
        self.data = self.root / 'data'
        for side in ('prev', 'live'):
            shutil.copytree(FIX / side, self.data / 'game' / side)
        shutil.copytree(FIX / 'user', self.data / 'user')

    def tearDown(self):
        self.td.cleanup()

    def diff(self, *extra):
        return run(['kb', 'diff', '--data', str(self.data), '--root', str(self.root)] + list(extra))

    def table(self, name, folder='9.9.100.1__9.9.200.2'):
        return json.loads((self.data / 'changes' / folder / ('%s.json' % name)).read_text(encoding='utf-8'))


class Diff(Tree):
    def test_the_four_lists(self):
        code, _out = self.diff()
        self.assertEqual(code, 0)
        d = self.table('ship_weapons')
        self.assertEqual({r['addr'] for r in d['added']}, {'ship_item:exmp_gun_twin2', 'ship_item:exmp_gun_delta'})
        self.assertEqual({r['addr'] for r in d['removed']}, {'ship_item:exmp_gun_twin', 'ship_item:exmp_gun_gone'})
        self.assertEqual([(r['old']['addr'], r['new']['addr'], r['new']['name']) for r in d['renamed']],
                         [(OLD, NEW, 'New Gun')])
        self.assertEqual([c['field'] for c in d['renamed'][0]['fields']], ['stats.ammo'])
        self.assertEqual(d['counts'], {'added': 2, 'removed': 2, 'renamed': 1, 'changed': 1})
        alpha = {c['field']: c for c in d['changed'][0]['fields']}
        self.assertEqual(set(alpha), {'stats.damage.physical', 'stats.damage.energy', 'stats.fire_rate', 'stats.heat',
                                      'stats.spread', 'stats.fire_modes', 'ports[optic].size'})
        self.assertEqual((alpha['stats.damage.physical']['delta'], alpha['stats.damage.physical']['pct'],
                          alpha['stats.damage.physical']['dir']), (20, 20.0, 'buff'))
        self.assertEqual((alpha['stats.fire_rate']['pct'], alpha['stats.fire_rate']['dir']), (-10.0, 'nerf'))
        self.assertEqual((alpha['stats.heat']['pct'], alpha['stats.heat']['dir']), (20.0, 'up'))
        self.assertEqual((alpha['stats.spread']['pct'], alpha['stats.spread']['dir']), (None, 'up'))
        self.assertEqual((alpha['ports[optic].size']['pct'], alpha['ports[optic].size']['dir']), (100.0, 'up'))
        self.assertNotIn('old', alpha['stats.damage.energy'])              # absent, never 0
        self.assertNotIn('dir', alpha['stats.fire_modes'])
        spec = self.table('ship_specs')['changed'][0]['fields']
        self.assertEqual([c['field'] for c in spec], ['flight.scm_speed', 'health', 'loadout[hp_nose].item'])
        self.assertEqual(self.table('loot')['counts']['added'], 1)

    def test_a_rename_is_found_by_guid_never_by_name(self):
        self.diff()
        d = self.table('ship_weapons')
        twins = [r for r in d['added'] + d['removed'] if r['name'] == 'Twin Gun']
        self.assertEqual(len(twins), 2)                    # one name, two guids: removed and added
        self.assertNotIn('Twin Gun', [r['new']['name'] for r in d['renamed']])
        # the same guid under another key is a rename even with the name kept
        old = {'records': {'a': {'kind': 'ship_item', 'guid': 'g1', 'name': 'Same'}}}
        new = {'records': {'b': {'kind': 'ship_item', 'guid': 'g1', 'name': 'Same'}}}
        self.assertEqual(gdiff.diff_table('t', old, new)['counts'], {'added': 0, 'removed': 0, 'renamed': 1, 'changed': 0})
        # no guid: one key gone and another come, never a rename, whatever the name
        old = {'records': {'a': {'kind': 'ship_item', 'name': 'Same'}}}
        new = {'records': {'b': {'kind': 'ship_item', 'name': 'Same'}}}
        self.assertEqual(gdiff.diff_table('t', old, new)['counts'], {'added': 1, 'removed': 1, 'renamed': 0, 'changed': 0})

    def test_the_report_is_pinned(self):
        code, out = self.diff('--report')
        self.assertEqual(code, 0)
        pinned = (FIX / 'report.md').read_text(encoding='utf-8')
        written = (self.data / 'changes' / '9.9.100.1__9.9.200.2' / 'report.md').read_text(encoding='utf-8')
        self.assertEqual(written, pinned)
        self.assertTrue(out.startswith(pinned.rstrip('\n')))

    def test_the_report_prints_on_a_code_page_stdout(self):
        """T909: a redirected standard output on Windows writes cp1252, and a name the code page cannot hold (U+0101,
        seen on the 5.0 PTU) stopped `kb diff --report` with a UnicodeEncodeError after its files were written. The
        report now prints, as UTF-8, and the written report keeps the name."""
        p = self.data / 'game' / 'live' / 'ship_weapons.json'
        p.write_text(p.read_text(encoding='utf-8').replace('"Alpha Gun"', '"Ālpha Gun"'), encoding='utf-8')
        raw = io.BytesIO()
        cp = io.TextIOWrapper(raw, encoding='cp1252', newline='\n')
        with contextlib.redirect_stdout(cp):
            code = guide.main(['kb', 'diff', '--data', str(self.data), '--root', str(self.root), '--report'])
        cp.flush()
        self.assertEqual(code, 0)
        printed = raw.getvalue().decode('utf-8')
        self.assertIn('Ālpha Gun: stats.damage.physical 100 -> 120', printed)
        written = (self.data / 'changes' / '9.9.100.1__9.9.200.2' / 'report.md').read_text(encoding='utf-8')
        self.assertTrue(printed.startswith(written.rstrip('\n')))

    def test_printable_stdout_leaves_a_stream_it_cannot_set_alone(self):
        buf = io.StringIO()
        guide.printable_stdout(buf)         # no reconfigure: nothing happens, nothing raised
        buf.write('Ā')
        self.assertEqual(buf.getvalue(), 'Ā')

    def test_no_buff_or_nerf_without_a_declared_direction(self):
        self.diff()
        for name in ('ship_weapons', 'ship_specs'):
            for r in self.table(name)['changed'] + self.table(name)['renamed']:
                for c in r['fields']:
                    if c.get('dir') in ('buff', 'nerf'):
                        self.assertIsNotNone(gdiff.direction(name, 'records', c['field'])[0], c)
        saved = gdiff.DIRECTIONS
        try:
            gdiff.DIRECTIONS = []
            code, out = self.diff('--report')
        finally:
            gdiff.DIRECTIONS = saved
        self.assertEqual(code, 0)
        self.assertNotIn('buff', out)
        self.assertNotIn('nerf', out)
        self.assertIn('stats.damage.physical 100 -> 120 (+20 %, up)', out)

    def test_touches_you_and_no_store(self):
        self.diff()
        s = json.loads((self.data / 'changes' / '9.9.100.1__9.9.200.2' / 'summary.json').read_text(encoding='utf-8'))
        self.assertEqual(s['renames'], {OLD: NEW})
        touched = {(t['what'], t['addr']) for t in s['touches']}
        self.assertEqual(touched, {('renamed', OLD), ('changed', 'ship_item:exmp_gun_alpha'),
                                   ('removed', 'ship_item:exmp_gun_gone'), ('changed', 'ship:exmp_skiff')})
        shutil.rmtree(self.data / 'user')
        _code, out = self.diff('--report')
        self.assertIn('No store yet', out)

    def test_ptu_diff_writes_no_rename_map(self):
        shutil.copytree(FIX / 'live', self.data / 'game' / 'ptu')
        shutil.rmtree(self.data / 'game' / 'live')
        shutil.copytree(FIX / 'prev', self.data / 'game' / 'live')
        code, _out = self.diff('--from', 'live', '--to', 'ptu')
        self.assertEqual(code, 0)
        folder = self.data / 'changes' / '9.9.100.1__9.9.200.2__live_ptu'
        self.assertEqual(json.loads((folder / 'summary.json').read_text(encoding='utf-8'))['renames'], {})
        self.assertFalse((folder / 'dashboard.ships.json').exists())
        code, out = run(['user', 'relink', '--data', str(self.data), '--changes', str(folder)])
        self.assertEqual(code, 2)
        self.assertIn('R-T2', out)

    def test_dashboard_tables_from_git(self):
        ref = self.root / 'dashboard' / 'reference'
        ref.mkdir(parents=True)
        doc = {'_meta': {'build': '9.9.100.1'}, 'ships': {'EXMP_Skiff': {'name': 'Example Skiff', 'cargo_scu': 10}}}
        (ref / 'ships.json').write_text(json.dumps(doc), encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', 'dashboard'], check=True, capture_output=True)
        subprocess.run(['git', '-C', str(self.root), 'commit', '-q', '-m', 'f'], check=True, capture_output=True)
        self.diff()
        self.assertEqual(self.table('dashboard.ships')['counts'], {'added': 0, 'removed': 0, 'renamed': 0, 'changed': 0})
        doc['ships']['EXMP_Skiff']['cargo_scu'] = 12
        (ref / 'ships.json').write_text(json.dumps(doc), encoding='utf-8')
        self.diff()
        ch = self.table('dashboard.ships')['changed']
        self.assertEqual([(r['addr'], c['field'], c['dir']) for r in ch for c in r['fields']],
                         [('ship:exmp_skiff', 'cargo_scu', 'buff')])
        self.assertEqual(subprocess.run(['git', '-C', str(self.root), 'status', '--porcelain', 'dashboard'],
                                        capture_output=True).stdout.decode().strip(), 'M dashboard/reference/ships.json')

    def test_address_maps_agree_with_ids(self):
        docs = {p.stem: json.loads(p.read_text(encoding='utf-8')) for p in COMPILE_REF.glob('*.json')}
        checked = 0
        for table, (adapter, names) in ids.REUSED.items():
            if names[0] not in docs:
                continue
            index = {n.addr for n in adapter(table, docs[names[0]], docs)}
            for stem in names:
                for r in gdiff.records_of('dashboard/' + stem, docs[stem]).values():
                    if r['addr'] and ('dashboard/' + stem, r['map']) in gdiff.ADDRESS_MAPS:
                        self.assertIn(r['addr'], index, (stem, r['key']))
                        checked += 1
        self.assertGreater(checked, 10)


DIR_FIX = FIX / 'directions'


class Directions(unittest.TestCase):
    """T880: the directions declared for the tables C2 left undeclared, and the missed ship fields. Each table's
    fixture (scguide_fixture/patch/directions/) changes some declared fields and some left undeclared on purpose;
    each test pins both, so it fails when a table's entries are taken out (its buffs and nerfs become up / down)
    and when a field left undeclared gets a direction."""

    def dirs(self, table):
        old, new = (json.loads((DIR_FIX / side / ('%s.json' % table)).read_text(encoding='utf-8')) for side in ('prev', 'live'))
        d = gdiff.diff_table(table, old, new)
        self.assertEqual(d['counts']['added'] + d['counts']['removed'] + d['counts']['renamed'], 0)
        return {(r['name'], c['field']): c['dir'] for r in d['changed'] for c in r['fields'] if 'dir' in c}

    def test_fps_weapons(self):
        self.assertEqual(self.dirs('fps_weapons'), {
            ('Example Rifle', 'ammo.damage.Physical'): 'buff', ('Example Rifle', 'ammo.speed_mps'): 'buff',
            ('Example Rifle', 'ammo.range_m'): 'buff', ('Example Rifle', 'ammo.drop_per_m.Physical'): 'nerf',
            ('Example Rifle', 'fire_modes[Single].rate'): 'nerf', ('Example Rifle', 'fire_modes[Single].burst'): 'up',
            ('Example Compensator', 'mods.spreadModifier.maxMultiplier'): 'nerf',
            ('Example Compensator', 'mods.soundRadiusMultiplier'): 'buff',
            ('Example Compensator', 'mods.recoilModifier.aimRecoilModifier.shotKickMultiplier.x'): 'buff',
            ('Example Compensator', 'mods.recoilModifier.decayMultiplier'): 'up',
            ('Example Compensator', 'mods.aimModifier.zoomScale'): 'up',
            ('Example Magazine', 'capacity'): 'buff'})

    def test_armor(self):
        self.assertEqual(self.dirs('armor'), {
            ('Example Helmet', 'stats.resist.physical'): 'buff', ('Example Helmet', 'stats.temp_min'): 'nerf',
            ('Example Helmet', 'stats.temp_max'): 'buff', ('Example Helmet', 'stats.storage_uscu'): 'buff',
            ('Example Helmet', 'stats.gas.Oxygen'): 'buff', ('Example Helmet', 'stats.impact_force'): 'down',
            ('Example Helmet', 'stats.gforce_resist'): 'down', ('Example Helmet', 'stats.atmosphere'): 'up'})

    def test_clothing(self):
        self.assertEqual(self.dirs('clothing'), {
            ('Example Jacket', 'stats.resist.energy'): 'nerf', ('Example Jacket', 'stats.radiation_scrub'): 'buff',
            ('Example Jacket', 'stats.volume_uscu'): 'up'})

    def test_tools(self):
        self.assertEqual(self.dirs('tools'), {
            ('Example Tractor Head', 'modes[Tractor].figures.maxForce'): 'buff',
            ('Example Tractor Head', 'modes[Tractor].figures.maxDistance'): 'nerf',
            ('Example Tractor Head', 'modes[Tractor].figures.minForce'): 'up',
            ('Example Gadget', 'mods.resistance'): 'buff', ('Example Gadget', 'mods.optimalChargeWindowSize'): 'buff',
            ('Example Gadget', 'charges'): 'up',                       # -1 is "no limit": no direction
            ('Example Pack', 'eva_speed'): 'buff', ('Example Pack', 'legacy_speed'): 'up'})

    def test_consumables(self):
        self.assertEqual(self.dirs('consumables'), {
            ('Example Medpen', 'effects[0].health'): 'buff', ('Example Medpen', 'effects[0].total'): 'up',
            ('Example Medpen', 'effects[1].points'): 'down', ('Example Medpen', 'effects[1].total'): 'down',
            ('Example Chip', 'charges'): 'nerf', ('Example Chip', 'chip.ErrorChance'): 'up'})

    def test_mission_extras_and_reputation(self):
        self.assertEqual(self.dirs('mission_extras'), {
            ('Example Job', 'reward.amount'): 'buff', ('Example Job', 'buy_in'): 'nerf', ('Example Job', 'difficulty'): 'up'})
        self.assertEqual(self.dirs('reputation'), {('Example Small', 'amount'): 'buff', ('Example Drop', 'amount'): 'buff'})

    def test_the_missed_ship_fields(self):
        self.assertEqual(self.dirs('ship_components'), {
            ('Example Drive', 'stats.qt_fuel'): 'nerf', ('Example Drive', 'stats.qt_spool'): 'buff',
            ('Example Shield', 'stats.downed_delay'): 'buff', ('Example Shield', 'stats.damaged_delay'): 'nerf',
            ('Example Shield', 'stats.em'): 'buff', ('Example Shield', 'stats.resist_physical'): 'up'})
        self.assertEqual(self.dirs('ship_weapons'), {
            ('Example Laser', 'stats.mining.power'): 'buff', ('Example Laser', 'stats.mining.resistance'): 'buff',
            ('Example Laser', 'stats.mining.filter'): 'up', ('Example Missile', 'stats.lock_time'): 'nerf',
            ('Example Missile', 'stats.speed'): 'buff', ('Example Missile', 'stats.arm_time'): 'up'})
        self.assertEqual(self.dirs('ship_specs'), {
            ('Example Hauler', 'fuel.quantum_scu'): 'buff', ('Example Hauler', 'signature.em'): 'buff',
            ('Example Hauler', 'thrusters.Main.thrust'): 'buff', ('Example Hauler', 'thrusters.Main.n'): 'up',
            ('Example Hauler', 'shield.max_reallocation'): 'up'})

    def test_every_entry_is_well_formed(self):
        seen = set()
        for entry in gdiff.DIRECTIONS:
            self.assertEqual(len(entry), 5, entry)
            table, part, glob, sign, why = entry
            self.assertIn(sign, (1, -1), entry)
            self.assertTrue(why.strip(), entry)
            self.assertNotIn('[', glob, entry)          # fnmatch reads [..] as a class, never as a list index
            self.assertNotIn((table, part, glob), seen, entry)
            seen.add((table, part, glob))

    def test_the_directions_report_is_pinned(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            git_init(root)
            for side in ('prev', 'live'):
                shutil.copytree(DIR_FIX / side, root / 'data' / 'game' / side)
            code, out = run(['kb', 'diff', '--data', str(root / 'data'), '--root', str(root), '--report'])
            self.assertEqual(code, 0)
            written = (root / 'data' / 'changes' / '9.9.100.1__9.9.200.2' / 'report.md').read_text(encoding='utf-8')
        self.assertEqual(written, (DIR_FIX / 'report.md').read_text(encoding='utf-8'))


class Relink(Tree):
    def test_rewrites_the_named_links_and_nothing_else(self):
        self.diff()
        before = {p.relative_to(self.data / 'user').as_posix(): p.read_bytes() for p in (self.data / 'user').rglob('*.json')}
        code, out = run(['user', 'relink', '--data', str(self.data)])
        self.assertEqual(code, 0, out)
        self.assertIn('9 link(s) rewritten', out)
        after = {p.relative_to(self.data / 'user').as_posix(): p.read_bytes() for p in (self.data / 'user').rglob('*.json')}
        for rel, b in before.items():                     # only the link strings moved, byte for byte elsewhere
            self.assertEqual(after[rel].replace(b'exmp_gun_new', b'exmp_gun_old'), b, rel)
        state = json.loads(after['state.json'])
        self.assertEqual(state['objectives'][0]['title'], OLD)                 # a plain text, not a link
        self.assertIn('\\[[%s]] is literal' % OLD, state['ships'][0]['note'])  # an escaped bracket
        self.assertIn('[[%s]]' % NEW, state['ships'][0]['note'])
        self.assertEqual(state['ships'][0]['fitted'][0]['item'], NEW)
        plan = json.loads(after['plans/guns.json'])
        self.assertEqual(plan['blocks'][0]['p'], '%s stays a word here.' % OLD)
        self.assertEqual(grelink.store_links(self.data / 'user').get(OLD), None)
        code, out = run(['user', 'relink', '--data', str(self.data)])
        self.assertIn('0 link(s) rewritten', out)

    def test_dry_run_writes_nothing(self):
        self.diff()
        before = {p: p.read_bytes() for p in (self.data / 'user').rglob('*.json')}
        code, out = run(['user', 'relink', '--data', str(self.data), '--dry-run'])
        self.assertEqual(code, 0)
        self.assertIn('9 link(s) would change', out)
        self.assertEqual({p: p.read_bytes() for p in before}, before)


def listing(root):
    return {p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in Path(root).rglob('*') if p.is_file()}


class PtuFence(unittest.TestCase):
    """R-T1 / R-T2: a ptu run in a temporary tree, then a listing of every file whose time or size changed."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.data = Path(self.td.name) / 'data'
        code, out = run(['kb', 'build', '--fixture', str(KB_FIX), '--data', str(self.data)], names=[])
        self.assertEqual(code, 0, out)
        shutil.copytree(FIX / 'prev', self.data / 'game' / 'prev')
        shutil.copytree(FIX / 'user', self.data / 'user')
        (self.data / 'app' / 'live').mkdir(parents=True)
        (self.data / 'app' / 'live' / 'manifest.js').write_text('x', encoding='utf-8')
        (self.data / 'app' / 'build-status.js').write_text('x', encoding='utf-8')
        os.utime(self.data, None)

    def tearDown(self):
        self.td.cleanup()

    def changed(self, before):
        after = listing(self.data)
        return sorted(k for k, v in after.items() if before.get(k) != v) + sorted(k for k in before if k not in after)

    def test_kb_build_ptu_writes_only_game_ptu(self):
        before = listing(self.data)
        code, out = run(['kb', 'build', '--channel', 'ptu', '--fixture', str(KB_FIX), '--data', str(self.data)], names=[])
        self.assertEqual(code, 0, out)
        moved = self.changed(before)
        self.assertTrue(moved)
        self.assertEqual([m for m in moved if not m.startswith('game/ptu/')], [], moved)

    def test_build_ptu_writes_only_app_ptu_and_leaves_the_store_out(self):
        # the compile's own fixture tables, as a ptu build's (they compile together with COMPILE_REF)
        shutil.copytree(TOOLS / 'scguide_fixture' / 'compile' / 'game' / 'live', self.data / 'game' / 'ptu')
        before = listing(self.data)
        code, out = run(['build', '--channel', 'ptu', '--data', str(self.data), '--ref', str(COMPILE_REF)])
        self.assertEqual(code, 0, out)        # the store (whose links name no ptu record) is not checked: R-T2
        self.assertNotIn('STORE', out)
        moved = self.changed(before)
        self.assertTrue(moved, out)
        self.assertEqual([m for m in moved if not m.startswith('app/ptu/')], [], (moved, out))
        self.assertFalse(any('user' in m for m in moved))
        self.assertFalse((self.data / 'user-history').exists())
        before = listing(self.data)
        run(['check', '--channel', 'ptu', '--data', str(self.data), '--ref', str(COMPILE_REF)])
        self.assertEqual(self.changed(before), [])

    def test_a_live_build_keeps_the_older_build_in_prev(self):
        live = self.data / 'game' / 'live' / 'blueprints.json'
        doc = json.loads(live.read_text(encoding='utf-8'))
        doc['_meta']['build'] = {'version': '0.0.1'}
        live.write_text(json.dumps(doc), encoding='utf-8')
        code, out = run(['kb', 'build', '--fixture', str(KB_FIX), '--data', str(self.data), '--only', 'blueprints'], names=[])
        self.assertEqual(code, 0, out)
        prev = json.loads((self.data / 'game' / 'prev' / 'blueprints.json').read_text(encoding='utf-8'))
        self.assertEqual(prev['_meta']['build'], {'version': '0.0.1'})
        self.assertNotEqual(json.loads(live.read_text(encoding='utf-8'))['_meta']['build'], {'version': '0.0.1'})
        before = listing(self.data / 'game' / 'prev')
        run(['kb', 'build', '--fixture', str(KB_FIX), '--data', str(self.data), '--only', 'blueprints'], names=[])
        self.assertEqual(listing(self.data / 'game' / 'prev'), before)       # the same build: nothing kept again


class Patch(unittest.TestCase):
    def fake(self, fail=None, output='its own words'):
        calls = []

        def runner(argv, cwd):
            calls.append(argv)
            n = len(calls) + self.start - 1
            return (1, output) if fail == n else (0, 'fine')
        return calls, runner

    def go(self, argv, fail=None, names=(), state=None):
        self.start = int(argv[argv.index('--from') + 1]) if '--from' in argv else 1
        calls, runner = self.fake(fail)
        code, out = run(['patch'] + argv, runner=runner, names=list(names), state=state or (lambda root: {}))
        return code, out, calls

    def test_refused_while_the_game_runs(self):
        code, out, calls = self.go([], names=['explorer.exe', 'StarCitizen.exe'])
        self.assertEqual((code, calls), (3, []))
        self.assertIn('Star Citizen is running', out)

    def test_the_steps_are_section_7s_in_order(self):
        self.assertEqual([a for a, _s in gpatch.steps()], [
            ['tools/gamedata.py', 'check'], ['tools/gamedata.py', 'catalog'], ['dashboard/reference/build_reference.py'],
            ['tools/gameplan_catalog.py', 'dashboard'], ['tools/gameplan_catalog.py', 'blueprints'],
            ['dashboard/reference/site_places.py', '--check'], ['tools/guide.py', 'kb', 'build'],
            ['tools/guide.py', 'kb', 'diff'], ['tools/guide.py', 'build'], ['tools/guide.py', 'check']])
        code, out, calls = self.go(['--online'])
        self.assertEqual(code, 0)
        self.assertEqual(calls[-3:], [['dashboard/reference/build_reference.py', '--fetch'],
                                      ['dashboard/reference/build_reference.py', '--fetch-pay'],
                                      ['tools/guide.py', 'ref', 'fetch', 'uex-items']])
        self.assertEqual(len(out.strip().split('\n')), 15)       # one line a step, the files line, done

    def test_stops_at_the_first_failing_step_with_its_output(self):
        code, out, calls = self.go([], fail=3)
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 3)
        self.assertIn('its own words', out)
        self.assertIn('patch --from 3', out)

    def test_from_n_goes_on(self):
        code, _out, calls = self.go(['--from', '3'])
        self.assertEqual(code, 0)
        self.assertEqual(calls[0], ['dashboard/reference/build_reference.py'])
        self.assertEqual(len(calls), 8)
        code, out, calls = self.go(['--from', '11'])
        self.assertEqual((code, calls), (2, []))

    def test_step_one_is_reported_and_the_run_goes_on(self):
        code, out, calls = self.go([], fail=1)
        self.assertEqual((code, len(calls)), (0, 10))
        self.assertIn('reported, the run goes on', out)

    def test_names_the_files_the_run_changed(self):
        states = iter([{'a.json': '1', 'b.json': '2'}, {'a.json': '1', 'b.json': '3', 'c.json': '4'}])
        _code, out, _calls = self.go([], state=lambda root: next(states))
        self.assertIn('read, then commit): b.json, c.json', out)


class Ref(unittest.TestCase):
    def test_uex_items_layers(self):
        cats = {'status': 'ok', 'data': [{'id': 1, 'section': 'Vehicle Weapons'}, {'id': 2, 'section': 'Armor'},
                                         {'id': 3, 'section': 'Utility'}, {'id': 4, 'section': 'Liveries?'}]}
        rows = [{'item_name': 'Sample Cannon', 'terminal_name': 'Shop A', 'id_category': 1, 'price_buy': 100, 'price_sell': 0, 'date_modified': 1797000000},
                {'item_name': 'Sample Helmet', 'terminal_name': 'Shop B', 'id_category': 2, 'price_buy': 50, 'price_sell': 20, 'date_modified': 1797000000},
                {'item_name': 'Sample Tool', 'terminal_name': 'Shop C', 'id_category': 3, 'price_buy': 9, 'date_modified': 1797000000},
                {'item_name': 'Odd', 'terminal_name': 'Shop D', 'id_category': 4, 'price_buy': 9, 'date_modified': 1797000000},
                {'item_name': '<script>', 'terminal_name': None, 'id_category': 1, 'price_buy': 9, 'date_modified': 1797000000}]
        answers = {gref.UEX + 'items_prices_all': {'status': 'ok', 'data': rows}, gref.UEX + 'categories': cats}
        with tempfile.TemporaryDirectory() as td:
            code, out = run(['ref', 'fetch', 'uex-items', '--data', td], get=answers.__getitem__)
            self.assertEqual(code, 0, out)
            layers = gcompile.load_layers(Path(td) / 'ref')
            by = {l['kind']: l for l in layers}
            self.assertEqual(sorted(by), ['gear', 'ship_item'])
            self.assertEqual(by['ship_item']['values']['Sample Cannon'], [{'terminal': 'Shop A', 'day': '2026-12-11', 'buy': 100}])
            self.assertIn('Sample Tool', by['gear']['values'])
            self.assertIn('Sample Tool', by['ship_item']['values'])
            self.assertNotIn('Sample Helmet', by['ship_item']['values'])
            meta = json.loads((Path(td) / 'ref' / 'uex_items.gear.json').read_text(encoding='utf-8'))['_meta']
            self.assertEqual((meta['unmapped'], meta['rows_unreadable'], meta['source']), ({'Liveries?': 1}, 1, 'UEX'))
            self.assertEqual(sorted(p.name for p in Path(td).rglob('*') if p.is_file()),
                             ['uex_items.gear.json', 'uex_items.ship_item.json'])

    def test_a_bad_answer_writes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            code, out = run(['ref', 'fetch', 'uex-items', '--data', td], get=lambda url: {'status': 'requests_limit_reached'})
            self.assertEqual(code, 2)
            self.assertFalse((Path(td) / 'ref').exists())



class UserMigrateDispatch(unittest.TestCase):
    """`guide.py user migrate` runs scguide.migrate.main with the rest of the line (stage J2's wiring)."""

    def test_user_migrate_runs_the_migration(self):
        import guide
        fx = Path(__file__).resolve().parent / 'scguide_fixture' / 'migrate'
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / 'out'
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = guide.main(['user', 'migrate', '--state', str(fx / 'state.json'), '--page', str(fx / 'page' / 'index.html'),
                                 '--out', str(out), '--ref', str(fx / 'ref'), '--game', str(fx / 'game'),
                                 '--blueprints', str(fx / 'blueprints.json'), '--moves', str(fx / 'moves.json')])
            self.assertEqual(rc, 0, buf.getvalue())
            self.assertTrue((out / 'user' / 'state.json').is_file())
            self.assertTrue((out / 'migrate-report.json').is_file())


if __name__ == '__main__':
    unittest.main()
