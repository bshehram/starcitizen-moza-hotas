"""Tests of hud_hints.py on invented hints, keys and folders: python tools/test_hud_hints.py"""
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hud_hints as h  # noqa: E402

BUILD = '9.9.9-1'
INI = b'\xef\xbb\xbfother=One\r\nui_controlhint_ships_land,P=Land\r\nui_controlhint_ships_gear=Gear\r\nz=\xc3\xa9\r\n'


def hint(name, *actions, override=True):
    return {'_type': 'ControlHints_HintDisplayInfoAction', 'overrideName': override, 'name': name,
            'actions': [{'actionName': a} for a in actions]}


class Pure(unittest.TestCase):
    def test_key_words(self):
        for raw, want in (('lalt+n', 'L-Alt+N'), ('mouse1', 'Left Mouse'), ('mwheel_up', 'Wheel Up'), ('f2', 'F2'),
                          ('space', 'Space'), ('lctrl', 'L-Ctrl'), ('', ''), (' ', '')):
            self.assertEqual(h.key_words(raw), want, raw)

    def test_stock_keys_take_the_keyboard_before_the_mouse(self):
        root = ET.fromstring('<p><actionmap name="m"><action name="a" keyboard="n" mouse="mouse1"/>'
                             '<action name="b" keyboard=" " mouse="mouse2"/><action name="c"/></actionmap></p>')
        self.assertEqual(h.stock_keys(root), {('m', 'a'): 'n', ('m', 'b'): 'mouse2', ('m', 'c'): ''})

    def test_rig_actions_leave_out_clears_and_the_pad(self):
        root = ET.fromstring('<ActionMaps><actionmap name="m"><action name="a"><rebind input="js2_button9"/></action>'
                             '<action name="b"><rebind input="js1_ "/></action>'
                             '<action name="c"><rebind input="gp1_y"/></action></actionmap></ActionMaps>')
        self.assertEqual(h.rig_actions(root), {('m', 'a')})

    def test_hints_of(self):
        node = {'hintSlots': [{'list': [hint('@UI_Land', 'm:a', 'm:b'), hint('@ui_x', 'm:a', override=False),
                                        hint('@ui_none'), None]}]}
        self.assertEqual(h.hints_of(node), [('ui_land', [('m', 'a'), ('m', 'b')])])

    def test_suffixes(self):
        a, b, c, d = (('m', x) for x in 'abcd')
        keys = {a: 'n', b: 'n', c: 'mouse1', d: ''}
        configs = {'Vehicle': [('land', [a, b]), ('both', [a, c]), ('no_key', [d]), ('no_rig', [c]), ('foot', [a])],
                   'Turret': [('land', [c]), ('turret', [a])], 'OnFoot': [('foot', [a])], 'GroundVehicle': []}
        self.assertEqual(h.suffixes(configs, keys, {a, d}),
                         {'land': ' [N / Left Mouse]', 'both': ' [N / Left Mouse]', 'turret': ' [N]'})

    def test_only_the_named_lines_change(self):
        out, pairs = h.changed_ini(INI, {'ui_controlhint_ships_land': ' [N]'}, BUILD)
        self.assertEqual(out, INI.replace(b'=Land\r', b'=Land [N]\r') + b'moza_hud_hints=9.9.9-1\r\n')
        self.assertEqual(pairs, [('Land', 'Land [N]')])
        self.assertEqual((h.marked(out), h.marked(INI)), (BUILD, None))

    def test_a_last_line_without_an_end_stays_whole(self):
        out, _pairs = h.changed_ini(b'a=One\r\nb=Two', {'b': ' [N]'}, BUILD)
        self.assertEqual(out, b'a=One\r\nb=Two [N]\r\nmoza_hud_hints=9.9.9-1\r\n')

    def test_a_label_the_file_lacks_is_refused(self):
        with self.assertRaises(h.Refused):
            h.changed_ini(INI, {'gone': ' [N]'}, BUILD)

    def test_cfg_language(self):
        for text, want in (('', None), ('g_language = english\r\n', 'english'), ('x=1\n  G_Language="german"\n', 'german'),
                           ('; g_language = english', None)):
            self.assertEqual(h.cfg_language(text), want, text)


class Files(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.live = Path(t.name)
        self.new = h.changed_ini(INI, {'ui_controlhint_ships_land': ' [N]'}, BUILD)[0]
        for p in (mock.patch.object(h, 'game_closed', lambda: self.closed), mock.patch.object(h, 'made', self.made)):
            p.start()
            self.addCleanup(p.stop)
        self.closed = True

    def made(self, live):
        return self.new, [('Land', 'Land [N]')], BUILD

    def run_it(self, *argv):
        with mock.patch('sys.stdout'), mock.patch('sys.stderr'):
            return h.main(list(argv) + ['--live', str(self.live)])

    def tree(self):
        return {p.relative_to(self.live).as_posix(): p.read_bytes() for p in self.live.rglob('*') if p.is_file()}

    def test_install_check_and_remove_leave_nothing(self):
        self.assertEqual(self.run_it('check'), h.EXIT_ABSENT)
        self.assertEqual(self.run_it('install'), 0)
        self.assertEqual(self.tree(), {h.INI.as_posix(): self.new, 'user.cfg': b'g_language = english\r\n'})
        self.assertEqual((self.run_it('check'), self.run_it('install')), (0, 0))
        self.assertEqual(self.run_it('remove'), 0)
        self.assertEqual(list(self.live.iterdir()), [])
        self.assertEqual(self.run_it('remove'), 0)

    def test_another_build_is_stale_and_refresh_writes_it(self):
        self.run_it('install')
        self.new = self.new.replace(b'9.9.9-1', b'9.9.9-2')
        self.assertEqual(self.run_it('check'), h.EXIT_STALE)
        self.assertEqual((self.run_it('refresh'), self.run_it('check')), (0, 0))

    def test_refresh_does_not_install(self):
        self.assertEqual(self.run_it('refresh'), 0)
        self.assertEqual(self.tree(), {})

    def test_the_users_own_lines_stay(self):
        (self.live / 'user.cfg').write_bytes(b'r_x = 1')
        self.run_it('install')
        self.assertEqual((self.live / 'user.cfg').read_bytes(), b'r_x = 1\r\ng_language = english\r\n')
        (self.live / 'data' / 'theirs.txt').write_bytes(b'x')
        self.run_it('remove')
        self.assertEqual(self.tree(), {'user.cfg': b'r_x = 1\r\n', 'data/theirs.txt': b'x'})

    def test_what_is_not_ours_is_refused_and_untouched(self):
        (self.live / h.INI).parent.mkdir(parents=True)
        (self.live / h.INI).write_bytes(INI)
        before = self.tree()
        self.assertEqual((self.run_it('install'), self.run_it('remove')), (h.EXIT_REFUSED, h.EXIT_REFUSED))
        self.assertEqual(self.tree(), before)

    def test_another_language_is_refused(self):
        (self.live / 'user.cfg').write_bytes(b'g_language = german\r\n')
        before = self.tree()
        self.assertEqual(self.run_it('install'), h.EXIT_REFUSED)
        self.assertEqual(self.tree(), before)

    def test_nothing_is_written_while_the_game_runs(self):
        self.run_it('install')
        before, self.closed = self.tree(), False
        for command in ('install', 'refresh', 'remove'):
            self.assertEqual(self.run_it(command), h.EXIT_GAME, command)
        self.assertEqual(self.tree(), before)


if __name__ == '__main__':
    unittest.main()
