"""Tests for the one rule by which the tools find the installed game (tools/gamedata.py, "where the game
is") and for the tools that take it (T1158). Every game here is an invented folder tree in a temporary folder; nothing of
the real install is opened. Run:
    python tools/test_gamedata.py     (or: python -m unittest discover -s tools -p "test_gamedata.py")"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
for _p in (str(HERE), str(HERE.parent / 'dashboard')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import gamedata              # noqa: E402
import guide                 # noqa: E402

ENV = gamedata.LIVE_ENV
PROFILE = '''<ActionMaps version="1" profileName="X"><actionmap name="m"><action name="a">
<rebind input="%s"/></action></actionmap></ActionMaps>'''


class Folders(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name).resolve()
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop(ENV, None)

    def install(self, name, version=None, export=None):
        """An invented LIVE folder: build_manifest.id naming `version`, a saved profile binding `export`."""
        live = self.tmp / name / 'LIVE'
        (live / 'user' / 'client' / '0' / 'controls' / 'mappings').mkdir(parents=True)
        (live / 'Game.log').write_text('', encoding='utf-8')
        if version:
            (live / 'Data.p4k').write_bytes(b'')
            (live / 'build_manifest.id').write_text(json.dumps({'Data': {'Version': version}}), encoding='utf-8')
        if export:
            saved = live / 'user' / 'client' / '0' / 'Profiles' / 'default'
            saved.mkdir(parents=True)
            (saved / 'actionmaps.xml').write_text(PROFILE % export, encoding='utf-8')
        return live

    def repo_at(self, root):
        patch = mock.patch.object(gamedata, 'ROOT', Path(root))
        patch.start()
        self.addCleanup(patch.stop)


def place(live):
    return live / 'user' / 'client' / '0' / 'controls' / 'mappings'


class TheRule(Folders):
    def test_the_variable_first_then_the_repo_s_place_then_nothing(self):
        mine, other = self.install('mine'), self.install('other')
        self.repo_at(place(mine))
        self.assertEqual(gamedata.live_folder(), mine)
        self.assertEqual(gamedata.data_p4k(), mine / 'Data.p4k')
        self.assertEqual(gamedata.saved_profile(), mine / 'user/client/0/Profiles/default/actionmaps.xml')
        os.environ[ENV] = str(other)
        self.assertEqual(gamedata.live_folder(), other)
        self.assertEqual(gamedata.data_p4k(), other / 'Data.p4k')
        self.assertEqual(gamedata.saved_profile(), other / 'user/client/0/Profiles/default/actionmaps.xml')
        os.environ[ENV] = ''                                    # empty counts as not set, as in the dashboard
        self.assertEqual(gamedata.live_folder(), mine)

    def test_a_copy_anywhere_else_finds_nothing(self):
        """Five folders deep and more, a worktree under the mappings folder, one with too few folders: none
        is a LIVE folder's place, so nothing is taken for the game (until T1158 the fifth folder up was)."""
        live = self.install('mine')
        for root in (self.tmp / 'a/b/c/d/e/clone', place(live) / '.claude' / 'worktrees' / 'x', place(live) / 'sub',
                     Path(self.tmp.anchor) / 'clone'):
            with mock.patch.object(gamedata, 'ROOT', root):
                self.assertEqual((gamedata.live_folder(), gamedata.data_p4k(), gamedata.saved_profile()),
                                 (None, None, None), root)

    def test_the_folder_names_count_whatever_their_case(self):
        root = self.tmp / 'LIVE' / 'USER' / 'Client' / '0' / 'Controls' / 'Mappings'
        self.repo_at(root)
        self.assertEqual(gamedata.live_folder(), self.tmp / 'LIVE')
        self.assertEqual(gamedata.saved_profile().parts[-5:], ('Client', '0', 'Profiles', 'default', 'actionmaps.xml'))

    def test_the_dashboard_s_rule_gives_the_same_folder(self):
        from scdash import config
        mine, other = self.install('mine'), self.install('other')
        self.repo_at(place(mine))
        with mock.patch.object(config, 'REPO_ROOT', place(mine)):
            self.assertEqual(config.live_folder(), gamedata.live_folder())
            os.environ[config.LIVE_ENV] = str(other)
            self.assertEqual((config.LIVE_ENV, config.live_folder()), (ENV, gamedata.live_folder()))

    def test_what_is_said_when_nothing_is_there_names_both_ways_out(self):
        flag = '--p4k <path to Data.p4k>'
        os.environ[ENV] = str(self.tmp / 'typo')
        said = [gamedata.not_found(p, flag) for p in (None, self.tmp / 'x' / 'Data.p4k', self.tmp / 'typo' / 'Data.p4k')]
        for text in said:
            self.assertIn(flag, text)
            self.assertIn('set %s to the game\'s LIVE folder' % ENV, text)
            self.assertIn('setx %s ' % ENV, text)
        self.assertIn('not in the game\'s mappings folder', said[0])
        self.assertIn(str(self.tmp / 'x' / 'Data.p4k'), said[1])
        self.assertEqual(['names that LIVE folder' in t for t in said], [False, False, True])

    def test_no_other_tool_works_the_folder_out(self):
        own = []
        for p in sorted(HERE.rglob('*.py')):
            if p.name.startswith('test_') or p.name == 'gamedata.py':
                continue
            text = p.read_text(encoding='utf-8')
            if re.search(r'parents\[4\]|environ[^\n]*%s|getenv[^\n]*%s' % (ENV, ENV), text):
                own.append(p.name)
        self.assertEqual(own, [], 'take the folder from gamedata.live_folder')


class TheTools(Folders):
    """Each tool on invented installs: which one it takes, and what it says when there is none."""

    def test_guide_status_and_kb_build(self):
        mine, other = self.install('mine', '1.1.1'), self.install('other', '2.2.2')
        third = self.install('third', '3.3.3')

        def said(*argv):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = guide.main(['status', '--data', str(self.tmp / 'data'), *argv])
            self.assertEqual(code, 0)
            return out.getvalue().splitlines()[0]
        self.repo_at(place(mine))
        self.assertIn('1.1.1', said())
        os.environ[ENV] = str(other)
        self.assertIn('2.2.2', said())
        self.assertIn('3.3.3', said('--p4k', str(third / 'Data.p4k')))
        os.environ.pop(ENV)
        self.repo_at(self.tmp / 'clone')
        self.assertEqual(said(), 'Installed build: not known. ' + gamedata.not_found(None, gamedata.P4K_FLAG))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = guide.main(['kb', 'build', '--data', str(self.tmp / 'data')], names=[])
        self.assertEqual((code, out.getvalue().strip()), (2, 'kb build: ' + gamedata.not_found(None, gamedata.P4K_FLAG)))

    def test_guide_catalog(self):
        """It takes the folder through gamedata.LIVE and says gamedata.not_found's sentence: the archive it
        looks for, in a run of its own."""
        mine, other = self.install('mine'), self.install('other')
        tool = self.copy_into(mine, 'gamedata.py', 'guide_catalog.py') / 'guide_catalog.py'
        ores = self.tmp / 'ores.json'
        ores.write_text('{"ores": []}', encoding='utf-8')
        for live, want in ((None, mine), (other, other)):
            for cmd in ('dashboard', 'blueprints'):
                r = self.run_tool(tool, cmd, '--check', '--ores', str(ores), live=live)
                self.assertEqual((r.returncode, r.stdout), (1, ''))
                with mock.patch.dict(os.environ, {ENV: str(live)} if live else {}):
                    self.assertEqual(r.stderr.strip(), gamedata.not_found(want / 'Data.p4k', gamedata.P4K_FLAG))
        r = self.run_tool(tool, 'dashboard', '--check', '--ores', str(ores), '--p4k', str(mine / 'Data.p4k'), live=other)
        self.assertIn(str(mine / 'Data.p4k'), r.stderr)

    def run_tool(self, script, *argv, live=None):
        env = {k: v for k, v in os.environ.items() if k != ENV}
        if live is not None:
            env[ENV] = str(live)
        return subprocess.run([sys.executable, '-B', str(script), *argv], env=env, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=120)

    def copy_into(self, live, *names):
        """The named tools and a one-line profile, copied to where the repo sits in an invented game."""
        root = place(live)
        (root / 'tools').mkdir()
        for n in sorted({'gamedata.py', *names}):
            shutil.copyfile(HERE / n, root / 'tools' / n)
        (root / 'MOZA.xml').write_text(PROFILE % 'js1_button1', encoding='utf-8')
        return root / 'tools'

    def test_the_validator(self):
        mine, other = self.install('mine', export='js1_button1'), self.install('other', export='js1_button2')
        tool = self.copy_into(mine, 'validate_actionmaps.py') / 'validate_actionmaps.py'
        r = self.run_tool(tool)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('Profile (oracle): %s' % (mine / 'user/client/0/Profiles/default/actionmaps.xml'), r.stdout)
        r = self.run_tool(tool, live=other)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn('GAME=[js1_button2]', r.stdout)
        r = self.run_tool(tool, '--profile', str(mine / 'user/client/0/Profiles/default/actionmaps.xml'), live=other)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for live in (None, self.tmp / 'typo'):
            r = self.run_tool(self.elsewhere('validate_actionmaps.py'), live=live)
            self.assertEqual((r.returncode, r.stdout), (1, ''))
            for part in ('--profile <path', 'setx %s' % ENV, 'once the profile has been loaded'):
                self.assertIn(part, r.stderr)
            self.assertEqual(str(self.tmp / 'typo') in r.stderr, live is not None)

    def elsewhere(self, script):
        """The tool in a clone outside any game, six folders deep."""
        root = self.tmp / 'a' / 'b' / 'c' / 'd' / 'e' / 'clone'
        if not root.is_dir():
            (root / 'tools').mkdir(parents=True)
            for n in ('validate_actionmaps.py', 'gamedata.py'):
                shutil.copyfile(HERE / n, root / 'tools' / n)
            (root / 'MOZA.xml').write_text(PROFILE % 'js1_button1', encoding='utf-8')
        return root / 'tools' / script

    def test_gamedata(self):
        """Which Data.p4k: read off the sentence that says it is not there."""
        mine, other = self.install('mine'), self.install('other')
        tool = self.copy_into(mine, 'gamedata.py') / 'gamedata.py'
        away = self.elsewhere('gamedata.py')
        for script, live, want in ((tool, None, mine), (tool, other, other), (away, other, other), (away, None, None)):
            for cmd in ('check', 'catalog'):
                r = self.run_tool(script, cmd, live=live)
                self.assertEqual((r.returncode, r.stdout), (1, ''))
                for part in ('--p4k <path to Data.p4k>', 'setx %s' % ENV,
                             str(want / 'Data.p4k') if want else 'not in the game\'s mappings folder'):
                    self.assertIn(part, r.stderr)
        r = self.run_tool(away, 'check', '--p4k', str(mine / 'Data.p4k'), live=other)
        self.assertIn(str(mine / 'Data.p4k'), r.stderr)

    def test_gamedata_actions_names_both_ways_too_and_not_when_it_was_told_where(self):
        rig = self.tmp / 'rig.json'
        shutil.copyfile(HERE.parent / 'dashboard' / 'web' / 'rig' / 'rig.json', rig)
        argv = ['actions', '--rig', str(rig), '--out', str(self.tmp / 'actions.json')]
        r = self.run_tool(self.elsewhere('gamedata.py'), *argv)
        self.assertEqual(r.returncode, 11, r.stderr)
        self.assertIn('setx %s' % ENV, r.stderr)
        r = self.run_tool(self.elsewhere('gamedata.py'), *argv, '--p4k', str(self.tmp / 'Data.p4k'))
        self.assertEqual(r.returncode, 11, r.stderr)
        self.assertNotIn(ENV, r.stderr)                         # as the dashboard's service runs it: unchanged
        self.assertFalse((self.tmp / 'actions.json').exists())

    def test_gamedata_s_saved_profile_follows_the_same_folder(self):
        code = 'import sys; sys.path.insert(0, %r); import gamedata; print(gamedata.LIVE); print(gamedata.SAVED)'
        mine, other = self.install('mine'), self.install('other')
        tools = self.copy_into(mine, 'gamedata.py')
        for live, want in ((None, mine), (other, other)):
            env = {k: v for k, v in os.environ.items() if k != ENV}
            env.update({ENV: str(live)} if live else {})
            r = subprocess.run([sys.executable, '-B', '-c', code % str(tools)], env=env, capture_output=True, text=True)
            self.assertEqual(r.stdout.splitlines(),
                             [str(want), str(want / 'user/client/0/Profiles/default/actionmaps.xml')], r.stderr)


class NoTablesYet(Folders):
    """`guide.py build`, `check` and `status` before the first `kb build` (T1158): until then `build` stopped
    at a link of the reused tables, with words about a guild."""

    def run_guide(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = guide.main([*argv, '--data', str(self.tmp / 'data')])
        return code, out.getvalue().splitlines()

    def test_build_and_check_name_the_first_step_and_write_nothing(self):
        for cmd, want in (('build', 2), ('check', 1)):
            code, lines = self.run_guide(cmd)
            self.assertEqual((code, len(lines)), (want, 1), lines)
            self.assertIn('no game tables yet', lines[0])
            self.assertTrue(lines[0].endswith(': python tools/guide.py kb build'), lines[0])
            self.assertFalse((self.tmp / 'data').exists())
        code, (line,) = self.run_guide('build', '--channel', 'ptu')
        self.assertEqual(code, 2)
        self.assertTrue(line.endswith('kb build --channel ptu'), line)

    def test_a_table_that_is_not_there_is_named_after_the_fault(self):
        """Some tables there and one not (a `kb build` that failed on it, or --only): the reused tables' links
        fail as they did, and the next line says which tables are gone and what to run."""
        folder = self.tmp / 'data' / 'game' / 'live'
        folder.mkdir(parents=True)
        (folder / 'tools.json').write_text('{"_meta": {}, "tools": []}', encoding='utf-8')
        for cmd, want in (('build', 2), ('check', 1)):
            code, lines = self.run_guide(cmd)
            self.assertEqual(code, want, lines)
            self.assertIn('FAILED', lines[-2])
            self.assertIn('mission_extras', lines[-1])
            self.assertNotIn(' tools,', lines[-1])
            self.assertTrue(lines[-1].endswith(': python tools/guide.py kb build'), lines[-1])

    def test_status_says_what_to_run_instead_of_a_list_of_every_table(self):
        code, lines = self.run_guide('status')
        self.assertEqual(code, 0)
        self.assertTrue(lines[-2].startswith('Not built yet.'), lines[-2])
        self.assertTrue(lines[-2].endswith(': python tools/guide.py kb build'), lines[-2])
        self.assertEqual(lines[-1], 'Then: python tools/guide.py build')
        self.assertFalse(any(x.startswith('Stale:') for x in lines))

    def test_with_one_table_there_status_lists_what_is_stale(self):
        folder = self.tmp / 'data' / 'game' / 'live'
        folder.mkdir(parents=True)
        (folder / 'ships.json').write_text('{"_meta": {}}', encoding='utf-8')
        _code, lines = self.run_guide('status')
        self.assertTrue(lines[-1].startswith('Stale: '), lines[-1])


if __name__ == '__main__':
    unittest.main()
