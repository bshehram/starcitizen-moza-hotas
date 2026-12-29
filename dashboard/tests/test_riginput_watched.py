"""The `watched` argument of riginput.HidBackend (plan T1220, R-D3), over test_riginput's fake HID world: the
force feedback service looks for one more device with it, a base whose bound buttons are watched, and the
dashboard, which gives none, reads as before. No device is real; the tests' fence is on."""
import unittest

import scdash_testlib as lib  # noqa: F401 - the fence, the paths
import test_riginput as tr
import test_riginput_record as rec
from scdash import riginput as ri

AB9 = "ab9"
AB9_IDS = (0x346E, 0x1000)
AB9_PATH = tr.AB6_PATH.lower().replace("pid_1002", "pid_1000")
DEVICES = ri.DEVICES + ((AB9, AB9_IDS),)


def ab9_dev(**kw):
    return tr.Dev(AB9_PATH, AB9_IDS, **kw)


class Watched(rec.RecCase):
    def backend(self, w, *buttons, record=False):
        b = w.backend(devices=DEVICES, watched={**ri.WATCHED, AB9: buttons})
        if record:
            b.record_all()
        return b

    def read(self, w, b, key, dev, *reports):
        """The masks of the read that takes `reports`, after a first one at rest."""
        self.assertIs(b.buttons(key), ri.NOT_YET)
        w.feed(dev, dev.report())
        self.assertEqual(b.buttons(key), 0)
        w.feed(dev, *reports)
        return b.buttons(key)

    def test_none_given_is_the_module_s_table_read_at_the_open(self):
        mtq, ab6 = tr.mtq_dev(), tr.ab6_dev()
        w = self.world(mtq, ab6)
        b = w.backend()
        self.assertEqual(set(b.find([ri.MTQ, ri.AB6]).values()), {mtq.path, ab6.path})
        for name, buttons in ri.WATCHED.items():
            self.assertEqual(b._held[name].wall, tr.m(*buttons))
        b.close()
        self.assertBalanced(w)

    def test_a_third_device_is_found_by_its_id_and_the_two_keep_their_own_watched_buttons(self):
        mtq, ab6, ab9 = tr.mtq_dev(), tr.ab6_dev(), ab9_dev()
        w = self.world(mtq, ab6, ab9)
        b = self.backend(w, 2, 3)
        self.assertEqual(b.find([ri.MTQ, ri.AB6, AB9]), {ri.MTQ: mtq.path, ri.AB6: ab6.path, AB9: ab9.path})
        self.assertEqual({name: dev.wall for name, dev in b._held.items()},
                         {ri.MTQ: tr.m(*ri.WATCHED[ri.MTQ]), ri.AB6: tr.m(*ri.WATCHED[ri.AB6]), AB9: tr.m(2, 3)})
        b.close()
        self.assertBalanced(w)

    def test_a_press_and_release_of_a_watched_button_inside_one_read_is_seen(self):
        """On a device with 64 buttons, so with no run of 128 and no `changes()`: its watched buttons'
        steps all come, and a button nobody watches is seen only when it is held at the newest report."""
        for record in (False, True):
            with self.subTest(record=record):
                ab9 = ab9_dev(bcaps=((9, 1, 1, 64),))
                w = self.world(ab9)
                b = self.backend(w, 2, 3, record=record)
                key = b.find([AB9])[AB9]
                got = self.read(w, b, key, ab9, ab9.report(3), ab9.report(), ab9.report(7), ab9.report(2))
                self.assertEqual(got, (tr.m(3), 0, tr.m(2)))
                if record:
                    self.assertEqual(b.recorded(key)[0], "no buttons")
                    self.assertIsNone(b.changes(key)[0])
                b.close()
                self.assertBalanced(w)

    def test_a_watched_button_the_device_does_not_have_refuses_it_in_fixed_words(self):
        w = self.world(ab9_dev(bcaps=((9, 1, 1, 32),)))
        b = self.backend(w, 2, 40)
        self.assertEqual(b.find([AB9]), {AB9: None})
        self.assertEqual(b.refusals, {"the watched buttons are not in one report": 1})
        self.assertBalanced(w)


if __name__ == "__main__":
    unittest.main()
