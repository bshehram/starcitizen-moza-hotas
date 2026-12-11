"""T630: the Xbox controller on the Preflight view (`scdash/gamepad.py`; dashboard/CLAUDE.md, "The
preflight's gamepad row"; DECISIONS VW-57). The link judged from what Windows shows (USB first, then a
Bluetooth collection, then any XInput pad, else not found), the row's words, the notice-not-failure
rule (the verdict, the head, the devices and the alerts are the same with any reading), the service's
read at the process check's pace, and the fence: no test reads this PC's devices. The device ids below
are the shapes seen on Dec 11 (T630's notes) with a made-up address and serial."""
import json
import os
import sys
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import board, gamepad, pipeline, service, timeline
from scdash.gamepad import ABSENT, BLUETOOTH, CONNECTED, USB

NAMES = timeline.load_names()
PACIFIC = timezone(timedelta(hours=-8), "PST")

# Seen on Dec 11 (address and serial made up): the pad's USB node, its wired XInput collection, the
# Razer keyboard's emulated Xbox 360 pad (disabled), and over Bluetooth LE the pad's HID collection and
# its GATT service's node.
USB_PAD = ("USB\\VID_045E&PID_0B12\\0000000000000000000000000000", "dc1-controller", True)
RAZER_360 = ("USB\\VID_045E&PID_028E&REV_0110\\01", "xusb22", False)
RAZER_360_ON = ("USB\\VID_045E&PID_028E&REV_0110\\01", "xusb22", True)
WIRED_HID = "HID\\VID_045E&PID_02FF&IG_00\\8&00000000&0&0000"
BT_HID = "HID\\{00001812-0000-1000-8000-00805f9b34fb}&Dev&VID_045e&PID_0b13&REV_0522&001122334455&IG_"
BT_SERVICE = "BTHLEDevice\\{00001812-0000-1000-8000-00805f9b34fb}_Dev_VID&02045e_PID&0b13_REV&0522_001122334455"
MS_MOUSE = "HID\\{00001812-0000-1000-8000-00805f9b34fb}&Dev&VID_045e&PID_0800&REV_0001&001122334466&Col01"
OTHER_PAD = "HID\\{00001812-0000-1000-8000-00805f9b34fb}&Dev&VID_054c&PID_0ce6&REV_0100&001122334477&IG_"

ON, OFF = {"connected": True}, {"connected": False}
WORDS = {
    USB: ("Connected by USB cable", "USB", "ok"),
    BLUETOOTH: ("Connected over Bluetooth", "Bluetooth", "ok"),
    CONNECTED: ("A gamepad is connected; how is not known", "Found", "ok"),
    ABSENT: ("Not connected. Only needed off the ship", "Not found", "info"),
}


class TheJudge(unittest.TestCase):
    def link(self, usb, bt, slots):
        return gamepad.judge(usb, bt, slots)["link"]

    def test_each_state_seen_on_dec_11(self):
        # on the cable / over Bluetooth / switched off / plugged in while off (it switched itself on)
        self.assertEqual(self.link(gamepad.pick_usb([USB_PAD, RAZER_360]), gamepad.pick_bluetooth([WIRED_HID]),
                                   [ON, OFF, OFF, OFF]), USB)
        self.assertEqual(self.link(gamepad.pick_usb([RAZER_360]), gamepad.pick_bluetooth([BT_HID]),
                                   [ON, OFF, OFF, OFF]), BLUETOOTH)
        self.assertEqual(self.link(gamepad.pick_usb([RAZER_360]), gamepad.pick_bluetooth([]), [OFF] * 4), ABSENT)

    def test_usb_wins_over_a_bluetooth_collection_and_xinput(self):
        self.assertEqual(self.link([{"started": True}], [{}], [ON]), USB)
        self.assertEqual(self.link([{"started": True}], [], None), USB)

    def test_a_usb_node_not_started_is_no_link(self):
        self.assertEqual(self.link([{"started": False}], [], [OFF]), ABSENT)
        self.assertEqual(self.link([{"started": False}], [], [ON]), CONNECTED)

    def test_bluetooth_wins_over_xinput_alone(self):
        self.assertEqual(self.link([], [{}], [ON]), BLUETOOTH)
        self.assertEqual(self.link([], [{}], None), BLUETOOTH)

    def test_an_xinput_pad_alone_is_connected_with_the_link_not_known(self):
        self.assertEqual(self.link([], [], [OFF, ON]), CONNECTED)

    def test_nothing_is_absent(self):
        self.assertEqual(self.link([], [], [OFF] * 4), ABSENT)
        self.assertEqual(self.link(None, None, None), ABSENT)
        self.assertEqual(self.link(["x", 1], ["x"], ["x", {"connected": 1}]), ABSENT)


class ThePicks(unittest.TestCase):
    def test_the_usb_pad_by_its_driver(self):
        self.assertEqual(gamepad.pick_usb([USB_PAD]), [{"started": True}])
        self.assertEqual(gamepad.pick_usb([(USB_PAD[0], "XboxGip", False)]), [{"started": False}])

    def test_the_razer_keyboards_emulated_360_pad_is_never_the_pad(self):
        self.assertEqual(gamepad.pick_usb([RAZER_360, RAZER_360_ON]), [])

    def test_another_vendor_or_no_driver_is_not_the_pad(self):
        self.assertEqual(gamepad.pick_usb([("USB\\VID_046D&PID_C52B\\1", "dc1-controller", True),
                                           (USB_PAD[0], None, True)]), [])

    def test_the_bluetooth_collection_alone(self):
        self.assertTrue(gamepad.bluetooth_pad(BT_HID))
        self.assertTrue(gamepad.bluetooth_pad(BT_HID.lower()))
        for not_it in (WIRED_HID, BT_SERVICE, MS_MOUSE, OTHER_PAD, "", None):
            self.assertFalse(gamepad.bluetooth_pad(not_it), not_it)
        self.assertEqual(len(gamepad.pick_bluetooth([WIRED_HID, BT_HID, BT_SERVICE, MS_MOUSE])), 1)


class TheRow(unittest.TestCase):
    def test_the_words_of_each_link(self):
        for link, (detail, mark_text, mark) in WORDS.items():
            self.assertEqual(gamepad.row({"link": link}),
                             {"slot": "Gamepad", "name": "Xbox controller", "link": link, "detail": detail,
                              "mark": mark, "mark_text": mark_text}, link)

    def test_not_found_is_never_marked_bad(self):
        for link in gamepad.LINKS:
            self.assertNotEqual(gamepad.row({"link": link})["mark"], "bad")

    def test_no_battery_figure(self):
        # the user's word (Dec 11): the gauge sits at 79 % on regulated lithium cells; none is shown
        for link in gamepad.LINKS:
            text = json.dumps(gamepad.row({"link": link, "percent": 79, "level": "full"}))
            for word in ("79", "%", "attery", "full"):
                self.assertNotIn(word, text)

    def test_no_reading_no_row(self):
        for junk in (None, {}, {"link": "wifi"}, "usb", 3):
            self.assertIsNone(gamepad.row(junk))


class TheReader(unittest.TestCase):
    def test_a_source_that_raises_is_no_reading(self):
        def boom():
            raise OSError("cfgmgr32 missing")
        r = gamepad.Reader(boom)
        self.assertIsNone(r.read())
        self.assertEqual(r.failures, 1)

    def test_a_source_of_parts_is_judged(self):
        r = gamepad.Reader(lambda: ([], [{}], [ON]))
        self.assertEqual(r.read(), {"link": BLUETOOTH})

    def test_under_the_fence_nothing_of_this_pc_is_read(self):
        self.assertTrue(gamepad.fenced())
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(gamepad.TEST_ENV, None)
            r = gamepad.Reader()
            self.assertIsNone(r.source)
            self.assertIsNone(r.read())

    def test_under_the_fence_the_tests_reading(self):
        with mock.patch.dict(os.environ, {gamepad.TEST_ENV: json.dumps({"link": "usb"})}):
            self.assertEqual(gamepad.Reader().read(), {"link": USB})
        for junk in ("{", "[]", json.dumps({"link": "wifi"})):
            with mock.patch.dict(os.environ, {gamepad.TEST_ENV: junk}):
                self.assertIsNone(gamepad.Reader().read(), junk)

    def test_the_tests_reading_is_ignored_outside_the_fence(self):
        with mock.patch.dict(os.environ, {gamepad.TEST_ENV: json.dumps({"link": "usb"})}):
            os.environ.pop(gamepad.FENCE_ENV)
            try:
                r = gamepad.Reader()
                self.assertIs(r.source, gamepad.windows_parts if sys.platform == "win32" else None)
            finally:
                os.environ[gamepad.FENCE_ENV] = "1"

    def test_the_fence_is_the_services(self):
        self.assertEqual(gamepad.FENCE_ENV, service.GAME_FENCE_ENV)


def payload(st, hints=None):
    """board.build at the state's last event, the game running, Preflight picked by hand."""
    now = st.session["last_t"] + 1
    user = {"view": board.pick(st, None, "preflight", now=now)}
    return board.build(st, None, user, now, game_running=True, tz=PACIFIC, hints=hints)


class ANoticeNotAFailure(unittest.TestCase):
    """VW-57: the row never moves the verdict, the head, the joystick rows or the alerts."""

    @classmethod
    def setUpClass(cls):
        cls.states = {name: pipeline.read_whole(lib.sample_path(name), NAMES).state
                      for name in ("run_a.log", "preflight_fail.log", "preflight_no_mtq.log")}

    def test_the_same_preflight_with_any_reading(self):
        verdicts = set()
        for name, st in self.states.items():
            bare = payload(st)
            self.assertNotIn("gamepad", bare["model"], name)
            verdicts.add(bare["model"]["verdict"])
            for link in gamepad.LINKS:
                p = payload(st, {"gamepad": {"link": link}})
                model = dict(p["model"])
                self.assertEqual(model.pop("gamepad"), gamepad.row({"link": link}), (name, link))
                self.assertEqual(model, bare["model"], (name, link))
                self.assertEqual(p["alerts"], bare["alerts"], (name, link))
                self.assertEqual(p["strip"], bare["strip"], (name, link))
        self.assertEqual(verdicts, {"pass", "fail"})

    def test_not_found_beside_a_pass_is_still_a_pass(self):
        p = payload(self.states["run_a.log"], {"gamepad": {"link": ABSENT}})
        self.assertEqual((p["model"]["verdict"], p["model"]["kicker"]), ("pass", "Preflight passed"))
        self.assertEqual(p["model"]["gamepad"]["mark_text"], "Not found")
        self.assertFalse([a for a in p["alerts"] if "Xbox" in json.dumps(a) or "amepad" in json.dumps(a)])

    def test_a_hint_that_is_not_a_reading_draws_no_row(self):
        for junk in ("usb", {"link": "x"}, ["usb"]):
            self.assertNotIn("gamepad", payload(self.states["run_a.log"], {"gamepad": junk})["model"])


class TheServicesRead(unittest.TestCase):
    """`Service._refresh_gamepad`: one read every process_check_seconds, the hint set, True on a change;
    none in a replay."""

    def make(self, reader, mode="live"):
        from test_service import Probe, settings
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        inst.write_log(h.log_bytes())
        svc = service.Service(inst.data, inst.log, settings(), mode=mode, probe=Probe(False), names=lib.NAMES,
                              gamepad=reader)
        self.addCleanup(svc.close)
        return svc

    def test_read_at_the_process_checks_pace(self):
        seen = []
        links = iter([([{"started": True}], [], [ON]), ([{"started": True}], [], [ON]), ([], [{}], [ON])])

        def source():
            seen.append(1)
            return next(links)
        svc = self.make(gamepad.Reader(source))
        clock = [1000.0]
        svc.mono = lambda: clock[0]
        self.assertTrue(svc._refresh_gamepad())
        self.assertEqual(svc.board_hints["gamepad"], {"link": USB})
        self.assertFalse(svc._refresh_gamepad())             # not due: no read
        self.assertEqual(len(seen), 1)
        clock[0] += svc.settings["process_check_seconds"]
        self.assertFalse(svc._refresh_gamepad())             # due, read, the same reading
        self.assertEqual(len(seen), 2)
        clock[0] += svc.settings["process_check_seconds"]
        self.assertTrue(svc._refresh_gamepad())              # Bluetooth now
        self.assertEqual(svc.board_hints["gamepad"], {"link": BLUETOOTH})
        self.assertEqual(len(seen), 3)

    def test_the_hint_reaches_the_board_inputs(self):
        svc = self.make(gamepad.Reader(lambda: ([], [], [OFF])))
        before = svc._board_inputs()
        svc._refresh_gamepad()
        self.assertNotEqual(svc._board_inputs(), before)

    def test_fenced_by_default_and_none_in_a_replay(self):
        svc = self.make(None)
        self.assertIsNone(svc.gamepad.source)
        self.assertFalse(svc._refresh_gamepad())
        self.assertIsNone(svc.board_hints["gamepad"])
        self.assertIsNone(self.make(gamepad.Reader(lambda: ([], [], [ON])), mode="replay").gamepad)


if __name__ == "__main__":
    unittest.main()
