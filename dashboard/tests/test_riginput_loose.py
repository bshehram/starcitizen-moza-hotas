"""The `loose` names of riginput.HidBackend (plan T1220, R-D7), over test_riginput's fake HID world: a device
of another maker whose watched buttons are not all there is opened with the ones that are, and `unwatched`
says which were left out. The dashboard gives no `loose` and reads as before. No device is real."""
import unittest

import scdash_testlib as lib  # noqa: F401 - the fence, the paths
import test_riginput as tr
import test_riginput_record as rec
from scdash import riginput as ri

X1, IDS = "x1", (0xCAFE, 0x0002)
PATH = tr.AB6_PATH.lower().replace("vid_346e", "vid_cafe").replace("pid_1002", "pid_0002")
DEVICES = ri.DEVICES + ((X1, IDS),)
SPLIT = "the watched buttons are not in one report"
PLACE = "a watched button has no single place in its report"


def stick(*ranges, **kw):
    return tr.Dev(PATH, IDS, bcaps=[(9,) + r for r in ranges], **kw)


class Loose(rec.RecCase):
    def open(self, dev, buttons, loose=(X1,), record=False):
        w = self.world(dev)
        b = w.backend(devices=DEVICES, watched={**ri.WATCHED, X1: buttons}, loose=loose)
        if record:
            b.record_all()
        return w, b, b.find([X1])[X1]

    def check(self, dev, buttons, watched, left):
        """The device opens with `watched` (None: it is refused), and `left` was left out."""
        w, b, key = self.open(dev, buttons)
        self.assertEqual(key, dev.path if watched else None)
        self.assertEqual(b.unwatched(key), left)
        if watched:
            self.assertEqual((b._held[X1].wall, b.refusals), (tr.m(*watched), {}))
        b.close()
        self.assertEqual(b.unwatched(key), ())                         # not held any more
        self.assertBalanced(w)
        return b

    def test_RD7_a_button_the_device_does_not_have_is_left_out(self):
        for buttons, watched, left in (((3, 40), (3,), (40,)), ((3, 7), (3, 7), ()), ((40, 3, 90), (3,), (40, 90)),
                                       ((40, 41), (1,), (40, 41)), ((1,), (1,), ())):
            with self.subTest(buttons):
                self.check(stick((1, 1, 32)), buttons, watched, left)

    def test_RD7_with_none_of_them_the_lowest_button_there_is_watched(self):
        self.check(stick((2, 9, 16), (5, 5, 8)), (3,), (5,), (3,))
        self.check(stick((1, 0, 31)), (40,), (1,), (40,))              # a usage of 0 is no button
        b = self.check(stick((1, 200, 210)), (40,), None, ())          # no button this reader could give
        self.assertEqual(b.refusals, {PLACE: 1})

    def test_RD7_buttons_in_two_reports_the_one_with_the_most_of_them(self):
        split = ((1, 1, 16), (2, 17, 64))
        self.check(stick(*split), (3, 17, 18), (17, 18), (3,))
        self.check(stick(*split), (3, 4, 17), (3, 4), (17,))
        self.check(stick(*split), (3, 17), (3,), (17,))                # as many: the lowest report id
        self.check(stick(*reversed(split)), (3, 17), (3,), (17,))

    def test_RD7_a_button_with_no_single_place_is_left_out_and_with_none_left_the_device_is_refused(self):
        dev = stick((1, 1, 32))
        dev.places[4] = dev.places[3]                                  # two buttons on one bit
        self.check(dev, (3, 4, 9), (3, 9), (4,))
        for how in ("two", "twobits", "none", "error"):
            with self.subTest(how):
                dev = stick((1, 1, 32))
                dev.setusages = how
                self.assertEqual(self.check(dev, (3, 9), None, ()).refusals, {PLACE: 1})

    def test_RD7_a_strict_name_is_refused_as_before(self):
        for buttons in ((3, 40), (40, 41)):
            for loose in ((), ("ab6",), (X1.upper(),)):
                w, b, key = self.open(stick((1, 1, 32)), buttons, loose=loose)
                self.assertEqual((key, b.refusals, b.unwatched(key)), (None, {SPLIT: 1}, ()))
                self.assertBalanced(w)
        w, b, key = self.open(stick((1, 1, 32)), (3, 4), loose=())
        self.assertEqual((key, b.unwatched(key)), (PATH, ()))
        b.close()

    def test_RD7_the_other_checks_of_a_loose_device_stand(self):
        for change, words in (({"usage": 2}, "not a joystick collection"), ({"length": 1}, "an input report of an odd length")):
            w, b, key = self.open(stick((1, 1, 32), **change), (3, 40))
            self.assertEqual((key, b.refusals), (None, {words: 1}))
            self.assertBalanced(w)

    def test_RD7_a_press_and_release_inside_one_read_is_seen(self):
        for record in (False, True):
            dev = stick((1, 1, 32))
            w, b, key = self.open(dev, (3, 40), record=record)
            self.assertIs(b.buttons(key), ri.NOT_YET)
            w.feed(dev, dev.report())
            self.assertEqual(b.buttons(key), 0)
            w.feed(dev, dev.report(3), dev.report())
            self.assertEqual(b.buttons(key), (tr.m(3), 0), record)
            b.close()
            self.assertBalanced(w)

    def test_the_two_of_the_dashboard_beside_a_loose_one_keep_their_checks(self):
        mtq, ab6 = tr.mtq_dev(), tr.ab6_dev(bcaps=((9, 1, 1, 23),))    # an AB6 without its button 24
        w = self.world(mtq, ab6, stick((1, 1, 32)))
        b = w.backend(devices=DEVICES, watched={**ri.WATCHED, X1: (3, 40)}, loose=(X1,))
        self.assertEqual(b.find([ri.MTQ, ri.AB6, X1]), {ri.MTQ: mtq.path, ri.AB6: None, X1: PATH})
        self.assertEqual((b.refusals, b.unwatched(mtq.path), b.unwatched(PATH)), ({SPLIT: 1}, (), (40,)))
        b.close()
        self.assertBalanced(w)


if __name__ == "__main__":
    unittest.main()
