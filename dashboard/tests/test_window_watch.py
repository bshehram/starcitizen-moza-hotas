"""T1243 (DECISIONS WN-11): the dashboard's window during the game. What `window.WindowWatch` says of it (minimized,
covered, shown again, and by which program), and the window brought back when it was minimized.

No window of this file is ever on the user's screen. `Desk` replaces user32 for `winutil`: its windows are a list
in front-to-back order, its displays the user's own shape (a 4K screen, and a portrait one to its left), and
`FakeTime` the clock, so every rule runs through the real `GameWindow.tick`, `dashboard_look` and `bring_back`. `Real`
runs the same calls against real windows of another process, on a desktop of their own that is never switched to."""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import types
import unittest
import uuid
from ctypes import wintypes
from unittest import mock

import scdash_testlib as lib
import test_window_game as tw
from scdash import config, recordread, service, window, winutil

EDGE, GAME, BRAVE, DISCORD, OTHER_EDGE = 501, 601, 701, 801, 901
MAIN = (0, 0, 3840, 2160)
SIDE = (-1080, 357, 0, 2277)
CLASS = "Chrome_WidgetWin_1"
WINDOWS = winutil.IS_WINDOWS


class Desk:
    """user32 for winutil: windows front to back, displays, the foreground, and what was asked of a window."""

    def __init__(self, displays=(MAIN, SIDE)):
        self.windows, self.displays, self.front = [], list(displays), 0
        self.asked, self.takes, self.works, self.enum_ok = [], True, True, True
        self.next = 0x100

    def add(self, pid, rect, cls=CLASS, back=False, **marks):
        self.next += 0x10
        w = types.SimpleNamespace(**dict(dict(hwnd=self.next, pid=pid, rect=rect, cls=cls, visible=True, iconic=False,
                                              owner=0, exstyle=0, root=None, through=False), **marks))
        self.windows.insert(len(self.windows) if back else 0, w)
        return w

    def of(self, hwnd):
        return next((w for w in self.windows if w.hwnd == hwnd), None)

    def minimize(self, w, front=None):
        w.iconic = True
        self.windows.remove(w)
        self.windows.append(w)
        self.front = front.hwnd if front else 0

    # user32's names
    def EnumWindows(self, callback, _data):
        if not self.enum_ok:
            return 0
        for w in list(self.windows):
            if w.root is None:
                callback(w.hwnd, 0)
        return 1

    def GetWindowThreadProcessId(self, hwnd, out):
        w = self.of(hwnd)
        out._obj.value = w.pid if w else 0
        return 1 if w else 0

    def IsWindowVisible(self, hwnd):
        w = self.of(hwnd)
        return int(bool(w and w.visible))

    def IsIconic(self, hwnd):
        w = self.of(hwnd)
        return int(bool(w and w.iconic))

    def GetWindow(self, hwnd, _what):
        return self.of(hwnd).owner

    def GetClassNameW(self, hwnd, buf, n):
        buf.value = self.of(hwnd).cls[:n - 1]
        return len(buf.value)

    def GetForegroundWindow(self):
        return self.front

    def GetWindowRect(self, hwnd, out):
        w = self.of(hwnd)
        if w is None:
            return 0
        r = out._obj
        r.left, r.top, r.right, r.bottom = w.rect
        return 1

    def GetWindowPlacement(self, hwnd, out):
        w = self.of(hwnd)
        if w is None or out._obj.length != ctypes.sizeof(winutil._WINDOWPLACEMENT):
            return 0
        r = out._obj.rcNormalPosition
        r.left, r.top, r.right, r.bottom = w.rect
        return 1

    def WindowFromPoint(self, p):
        for w in self.windows:
            if w.visible and not w.iconic and not w.through and w.rect[0] <= p.x < w.rect[2] and w.rect[1] <= p.y < w.rect[3]:
                return next((c.hwnd for c in self.windows if c.root == w.hwnd), w.hwnd)     # its page, a child window
        return 0

    def GetAncestor(self, hwnd, what):
        assert what == 2, "the root window"
        w = self.of(hwnd)
        return (w.root or w.hwnd) if w else 0

    def display_of(self, rect):
        def overlap(d):
            return max(0, min(d[2], rect[2]) - max(d[0], rect[0])) * max(0, min(d[3], rect[3]) - max(d[1], rect[1]))
        best = max(self.displays, key=overlap, default=None)
        return 0x9000 + self.displays.index(best) if best and overlap(best) else 0

    def MonitorFromRect(self, rect, flags):
        assert flags == 0, "none when it is on no display"
        r = rect._obj
        return self.display_of((r.left, r.top, r.right, r.bottom))

    def MonitorFromWindow(self, hwnd, flags):
        assert flags == 0
        return self.display_of(self.of(hwnd).rect)

    def ShowWindowAsync(self, hwnd, how):
        self.asked.append((hwnd, how))
        w = self.of(hwnd)
        if self.takes and self.works and w:
            w.iconic = False
            self.windows.remove(w)
            self.windows.insert(0, w)                  # above the others, as Windows puts it [seen on stand-ins]
            if how != 4:
                self.front = hwnd                      # any other word takes the focus from the game
        return int(self.takes)


@unittest.skipUnless(WINDOWS, "Windows only")
class Case(unittest.TestCase):
    """A game on the 4K screen in front, the dashboard full screen on the side monitor, both watched by a real
    GameWindow whose turns the test makes, 0.5 s apart."""

    def setUp(self):
        self.desk = Desk()
        self.table = [(EDGE, "msedge.exe", 1000.5), (GAME, "StarCitizen.exe", 1100.0), (BRAVE, "brave.exe", 900.0),
                      (DISCORD, "Discord.exe", 901.0), (OTHER_EDGE, "msedge.exe", 902.0)]
        self.owners = (EDGE,)                          # who holds the dashboard's profile
        self.looks = 0
        real = winutil.dashboard_look

        def look(pid):
            self.looks += 1
            return real(pid)
        for p in (mock.patch.object(winutil, "_user32", self.desk),
                  mock.patch.object(winutil, "_GetWindowLong", lambda hwnd, _i: self.desk.of(hwnd).exstyle),
                  mock.patch.object(winutil, "process_table", lambda: list(self.table)),
                  mock.patch.object(winutil, "profile_browser", lambda folder: self.owners),
                  mock.patch.object(winutil, "dashboard_look", look),
                  mock.patch.object(window, "profile_fenced", lambda folder, live=None: False),
                  mock.patch.object(window, "profile_dir", lambda *a, **k: "C:/invented/profile")):
            p.start()
            self.addCleanup(p.stop)
        self.game = self.desk.add(GAME, MAIN, cls="CryENGINE")
        self.dash = self.desk.add(EDGE, SIDE)
        self.desk.front = self.game.hwnd
        self.mono = tw.Mono()
        self.gw = self.make()

    def make(self, **win):
        self.marks = []
        gw = tw.game_window(self.mono, with_game="off", **win)
        gw._on_event = lambda what, fields: self.marks.append((what, fields))
        return gw

    def turns(self, seconds):
        for _ in range(int(seconds * 2)):
            self.mono.t += 0.5
            self.gw.tick()

    def play(self, seconds=3):
        self.gw.game_started()
        self.gw.tick()
        self.turns(seconds)

    def what(self):
        return [w for w, _f in self.marks]

    def said(self, words):
        return [x for x in self.gw.log.lines if words in x]


class Look(Case):
    """`winutil.dashboard_look` and `bring_back`, a call at a time."""

    def look(self):
        got = winutil.dashboard_look(EDGE)
        return (got["state"], got["by"]) if got else got

    def test_shown_minimized_and_covered(self):
        self.assertEqual(self.look(), ("shown", None), "the game's own window, on the other display, covers nothing")
        self.assertEqual(winutil.dashboard_look(EDGE)["hwnd"], self.dash.hwnd)
        over = self.desk.add(BRAVE, (-1100, 340, 20, 2300))
        self.assertEqual(self.look(), ("covered", BRAVE))
        over.through = True                            # an overlay clicks pass through
        self.assertEqual(self.look(), ("shown", None))
        self.desk.windows.remove(over)
        self.desk.minimize(self.dash, self.game)
        self.assertEqual(self.look(), ("minimized", GAME))
        self.desk.front = 0
        self.assertEqual(self.look(), ("minimized", None))
        self.desk.front = self.dash.hwnd               # still its own for a moment: it did not hide itself
        self.assertEqual(self.look(), ("minimized", None))

    def test_a_cover_is_most_of_five_points_and_the_page_is_its_window(self):
        page = self.desk.add(EDGE + 1, SIDE, root=self.dash.hwnd)     # a child of another process (Chromium's)
        self.assertEqual(self.look(), ("shown", None), "judged by the root window's process")
        self.desk.windows.remove(page)
        corner = self.desk.add(BRAVE, (-1080, 357, -500, 1000))
        self.assertEqual(self.look(), ("shown", None), "one corner of five points")
        half = self.desk.add(DISCORD, (-1080, 1500, 0, 2277))
        self.assertEqual(self.look()[0], "covered", "three of five")
        self.assertEqual(self.look()[1], DISCORD, "the one over the most points")
        self.desk.windows = [w for w in self.desk.windows if w not in (corner, half)]
        self.desk.add(OTHER_EDGE, SIDE)
        self.assertEqual(self.look(), ("covered", OTHER_EDGE), "the user's own Edge is another process")

    def test_a_window_below_covers_nothing_and_a_cover_is_told_on_either_display(self):
        self.desk.add(BRAVE, SIDE, back=True)
        self.assertEqual(self.look(), ("shown", None))
        self.dash.rect = (900, 500, 2800, 1600)        # one display: the dashboard behind the game
        self.desk.windows.remove(self.game)
        self.desk.windows.insert(0, self.game)
        self.assertEqual(self.look(), ("covered", GAME))

    def test_what_is_not_the_dashboards_window(self):
        for marks in ({"cls": "Chrome_MessageWindow"}, {"owner": 7}, {"exstyle": 0x80}, {"visible": False}):
            with self.subTest(**marks):
                self.desk.windows = [self.game]
                self.desk.add(EDGE, SIDE, **marks)
                self.assertEqual(winutil.dashboard_look(EDGE), {"hwnd": 0, "state": "none", "by": None})
        for pid in (0, 4, os.getpid(), None, True, "501", -1):
            self.assertIsNone(winutil.dashboard_look(pid), pid)
        self.desk.enum_ok = False
        self.assertIsNone(winutil.dashboard_look(EDGE))
        self.desk.enum_ok = True
        self.desk.windows = [self.game]
        self.desk.add(EDGE, (-1080, 357, -1080, 357))
        self.assertIsNone(winutil.dashboard_look(EDGE), "an empty rectangle tells nothing")
        self.desk.windows = [self.game]
        self.desk.add(EDGE, (9000, 9000, 9100, 9100), visible=True, through=True)
        self.assertIsNone(winutil.dashboard_look(EDGE), "no window at any point tells nothing")

    def test_of_two_windows_the_front_one_that_is_not_minimized_counts(self):
        second = self.desk.add(EDGE, (-1000, 400, -200, 1400))
        self.desk.minimize(self.dash, self.game)
        self.assertEqual(winutil.dashboard_look(EDGE)["hwnd"], second.hwnd)
        self.assertEqual(self.look(), ("shown", None))

    def back(self, hwnd=None, pid=EDGE, game=(GAME,)):
        return winutil.bring_back(self.dash.hwnd if hwnd is None else hwnd, pid, game)

    def test_it_is_asked_for_only_as_its_own_minimized_window(self):
        self.assertEqual(self.back(), "changed", "not minimized")
        self.desk.minimize(self.dash, self.game)
        self.assertEqual(self.back(pid=BRAVE), "changed", "the handle is another program's now")
        self.assertEqual(self.back(hwnd=0x7777), "changed", "no such window")
        for bad in (None, True, 0, -5, "0x100"):
            self.assertEqual(winutil.bring_back(bad, EDGE, ()), "changed", bad)
        for bad in (0, 4, os.getpid(), None):
            self.assertEqual(self.back(pid=bad), "changed", bad)
        self.dash.visible = False
        self.assertEqual(self.back(), "changed", "hidden")
        self.dash.visible = True
        self.assertEqual(self.desk.asked, [])
        self.assertEqual(self.back(), "asked")
        self.assertEqual(self.desk.asked, [(self.dash.hwnd, 4)], "SW_SHOWNOACTIVATE: shown, not activated")
        self.assertEqual(self.desk.front, self.game.hwnd)

    def test_its_process_is_read_first_and_again_right_before_the_request(self):
        self.desk.minimize(self.dash, self.game)
        self.desk.displays = [MAIN]
        self.assertEqual(self.back(pid=BRAVE), "changed", "another program's window is not judged any further")
        self.desk.displays, real = [MAIN, SIDE], self.desk.EnumWindows

        def handed_on(callback, data):                 # while the game's windows are looked through
            self.dash.pid = BRAVE
            return real(callback, data)
        self.desk.EnumWindows = handed_on
        self.assertEqual(self.back(), "changed")
        self.assertEqual(self.desk.asked, [])

    def test_it_never_comes_back_over_the_game_or_on_another_display(self):
        self.desk.minimize(self.dash, self.game)
        self.desk.displays = [MAIN]
        self.assertEqual(self.back(), "no display")
        self.desk.displays = [MAIN, SIDE]
        self.dash.rect = (900, 500, 2800, 1600)
        self.assertEqual(self.back(), "over the game")
        self.assertEqual(self.desk.asked, [])
        self.game.iconic = True
        self.assertEqual(self.back(), "asked", "the game's window is minimized: nothing to cover")

    def test_windows_does_not_take_it(self):
        self.desk.minimize(self.dash, self.game)
        self.desk.takes = False
        self.assertEqual(self.back(), "failed")


class ComesBack(Case):
    def test_after_five_seconds_once_and_without_the_focus(self):
        self.play()
        self.assertEqual((self.marks, self.desk.asked), ([], []), "shown at the first look: nothing to say")
        self.desk.minimize(self.dash, self.game)
        self.turns(2)                                  # the look that sees it
        self.assertEqual(self.marks, [("window minimized", {"by": "StarCitizen.exe"})])
        seen = self.mono.t
        while not self.desk.asked and self.mono.t < seen + 20:
            self.turns(0.5)
        self.assertTrue(3.5 <= self.mono.t - seen <= 5.5, "minimized for 5 s, seen at most 2 s late: %s" % (self.mono.t - seen))
        self.assertEqual(self.desk.asked, [(self.dash.hwnd, 4)])
        self.assertEqual(self.desk.front, self.game.hwnd, "the game keeps the focus")
        self.turns(300)
        self.assertEqual(len(self.desk.asked), 1)
        self.assertEqual(self.what(), ["window minimized", "window brought back", "window shown"])
        self.assertEqual(self.marks[1][1], {"ok": True})
        self.assertEqual(len(self.said("minimized for 5 s with the game running: asked to come back")), 1, self.gw.log.lines)
        self.assertEqual(len(self.said("shown again, ")), 1)

    def test_not_a_moment_before_five_seconds_in_a_row(self):
        self.play()
        for _ in range(6):                             # down for 4.5 s at a time, up in between
            self.desk.minimize(self.dash, self.game)
            self.turns(4.5)
            self.dash.iconic = False
            self.turns(2.5)
        self.assertEqual(self.desk.asked, [])

    def test_minimized_again_within_a_minute_it_stays_down_for_this_run_of_the_game(self):
        self.play()
        self.desk.minimize(self.dash, self.game)
        self.turns(8)
        self.assertEqual(len(self.desk.asked), 1)
        back = self.gw.watch._back_at
        while self.mono.t < back + 56:
            self.turns(0.5)
        self.desk.minimize(self.dash, self.game)       # seen before the minute is over
        self.turns(30)
        self.assertEqual(len(self.desk.asked), 1, "left down")
        self.assertEqual(self.what()[-2:], ["window minimized", "window left down"])
        self.assertEqual(len(self.said("it stays down for the rest of this run of the game")), 1)
        self.assertTrue(self.gw.status()["watch"]["left_down"])
        self.dash.iconic = False                       # the user brings it back, and minimizes it much later
        self.turns(600)
        self.desk.minimize(self.dash, self.game)
        self.turns(60)
        self.assertEqual(len(self.desk.asked), 1, "for the whole run")
        self.gw.game_ended()
        self.gw.game_started()                         # the next run starts afresh
        self.turns(8)
        self.assertEqual(len(self.desk.asked), 2)
        self.assertFalse(self.gw.status()["watch"]["left_down"])

    def test_minimized_again_after_a_minute_it_comes_back_again(self):
        self.play()
        for n in (1, 2, 3):
            self.desk.minimize(self.dash, self.game)
            self.turns(8)
            self.assertEqual(len(self.desk.asked), n)
            back = self.gw.watch._back_at
            while self.mono.t < back + 61:
                self.turns(0.5)
        self.assertNotIn("window left down", self.what())

    def test_minimized_again_from_under_a_cover_counts_too(self):
        """Brought back and covered at once (never seen shown, the cover too short to say), then minimized again."""
        self.play()
        self.desk.minimize(self.dash, self.game)
        while not self.desk.asked:
            self.turns(0.5)
        self.desk.add(BRAVE, SIDE)
        self.turns(1)
        self.assertEqual(len(self.desk.asked), 1)
        self.desk.minimize(self.dash, self.game)
        self.turns(30)
        self.assertEqual(len(self.desk.asked), 1)
        self.assertIn("window left down", self.what())

    def test_nothing_while_the_game_is_not_running(self):
        self.desk.minimize(self.dash, self.game)
        self.turns(60)
        self.assertEqual((self.looks, self.marks, self.desk.asked), (0, [], []), "never started: not even a look")
        self.dash.iconic = False
        self.play()
        self.gw.game_ended()
        self.desk.minimize(self.dash, self.game)
        looks = self.looks
        self.turns(600)
        self.assertEqual((self.looks, self.marks, self.desk.asked), (looks, [], []), "the window is the user's again")

    def test_nothing_once_the_games_process_has_gone(self):
        """The service learns of the game's end up to 10 s late: the snapshot taken before the call decides."""
        self.play()
        self.desk.minimize(self.dash)
        self.table = [r for r in self.table if r[0] != GAME]
        self.turns(30)
        self.assertEqual(self.desk.asked, [])

    def test_not_in_a_replay(self):
        s = {"window": {"with_game": "off"}, "game_process": "StarCitizen.exe"}
        gw = window.GameWindow(s, live=False, port=lambda: 1, pages=lambda: 0, log=tw.Log(), mono=self.mono)
        self.gw = gw
        self.desk.minimize(self.dash, self.game)
        self.play(30)
        self.assertEqual((self.looks, self.desk.asked), (0, []))

    def test_switched_off_it_is_only_said(self):
        self.gw = self.make(restore_during_game=False)
        self.play()
        self.desk.minimize(self.dash, self.game)
        self.turns(60)
        self.assertEqual((self.what(), self.desk.asked), (["window minimized"], []))
        self.assertIs(self.gw.status()["watch"]["restore"], False)

    def test_a_request_windows_does_not_take_is_made_once(self):
        self.play()
        self.desk.takes = False
        self.desk.minimize(self.dash, self.game)
        self.turns(20)
        self.assertEqual(len(self.desk.asked), 1)
        self.assertEqual(self.marks[-1], ("window brought back", {"ok": False}))
        self.assertEqual(len(self.said("did not take the request")), 1)
        self.assertEqual(self.said("still minimized"), [])
        self.desk.takes, self.dash.iconic = True, False       # shown by the user: a later one is a new one
        self.turns(3)
        self.desk.minimize(self.dash, self.game)
        self.turns(8)
        self.assertEqual(len(self.desk.asked), 2)
        self.assertNotIn("window left down", self.what(), "it had never come back")

    def test_a_browser_that_does_not_answer_is_asked_once(self):
        self.play()
        self.desk.works = False
        self.desk.minimize(self.dash, self.game)
        self.turns(120)
        self.assertEqual(len(self.desk.asked), 1)
        self.assertEqual(len(self.said("still minimized ")), 1, self.gw.log.lines)

    def test_a_look_that_tells_nothing_breaks_the_five_seconds_and_no_second_request_follows(self):
        self.play()
        self.desk.works = False
        self.desk.minimize(self.dash, self.game)
        self.turns(4)
        self.desk.enum_ok = False
        self.turns(2.5)
        self.desk.enum_ok = True
        self.turns(4)
        self.assertEqual(self.desk.asked, [], "not five seconds in a row")
        self.turns(4)
        self.assertEqual(len(self.desk.asked), 1)
        self.desk.enum_ok = False
        self.turns(2.5)
        self.desk.enum_ok = True
        self.turns(60)
        self.assertEqual((len(self.desk.asked), self.what().count("window minimized")), (1, 1))

    def test_a_display_that_is_gone_is_waited_for(self):
        self.play()
        self.desk.displays = [MAIN]
        self.desk.minimize(self.dash, self.game)
        self.turns(60)
        self.assertEqual(self.desk.asked, [])
        self.assertEqual(len(self.said("the display it would come back to is not there now")), 1)
        self.desk.displays = [MAIN, SIDE]
        self.turns(11)
        self.assertEqual(self.desk.asked, [(self.dash.hwnd, 4)])

    def test_on_one_display_it_stays_down_under_the_game(self):
        self.desk.displays, self.dash.rect = [MAIN], (900, 500, 2800, 1600)
        self.play()
        self.desk.minimize(self.dash, self.game)
        self.turns(60)
        self.assertEqual(self.desk.asked, [])
        self.assertEqual(len(self.said("it would come back over the game")), 1)

    def test_no_window_but_its_own(self):
        """Another Edge and Brave, both minimized: never touched. The dashboard's window closed: nothing."""
        for pid in (OTHER_EDGE, BRAVE):
            self.desk.minimize(self.desk.add(pid, SIDE), self.game)
        self.play(60)
        self.assertEqual(self.desk.asked, [])
        self.desk.windows.remove(self.dash)
        self.turns(60)
        self.assertEqual((self.desk.asked, self.marks), ([], []))

    def test_the_window_gone_and_its_handle_another_programs(self):
        self.play()
        self.desk.minimize(self.dash, self.game)
        self.turns(3)
        self.dash.pid = BRAVE                          # the handle, as Windows hands it on
        self.turns(60)
        self.assertEqual(self.desk.asked, [])
        self.assertEqual(self.what(), ["window minimized"])

    def test_the_browsers_id_another_programs_now(self):
        """The same process id, started at another time: neither said nor asked."""
        self.play()
        self.table[0] = (EDGE, "msedge.exe", 5000.0)
        self.owners = ()
        self.desk.minimize(self.dash, self.game)
        self.turns(60)
        self.assertEqual((self.desk.asked, self.marks), ([], []))
        self.table[0], self.owners = (EDGE, "msedge.exe", 1000.5), (EDGE,)
        self.turns(13)
        self.assertEqual(len(self.desk.asked), 1)
        self.dash.iconic = False
        self.turns(70)
        self.desk.minimize(self.dash, self.game)
        self.turns(3)
        self.table[0], self.owners = (EDGE, "notepad.exe", 1000.5), ()       # between the look and the request
        self.turns(30)
        self.assertEqual(len(self.desk.asked), 1)

    def test_the_one_it_opened_else_the_one_found_by_its_profile(self):
        """The record of the window this run opened is taken while its process is that one; else the profile's."""
        mine = self.desk.add(EDGE + 50, SIDE)
        self.table.append((EDGE + 50, "msedge.exe", 2000.0))
        self.owners = ()
        self.gw._own = {"pid": EDGE + 50, "created": 2000.0, "name": "msedge.exe", "opened": time.time(), "label": "Edge"}
        self.play()
        self.desk.minimize(self.dash, self.game)
        self.desk.minimize(mine, self.game)
        self.turns(8)
        self.assertEqual([h for h, _ in self.desk.asked], [mine.hwnd])
        self.table.pop()                               # it ended; a window of the same profile is open
        self.desk.windows.remove(mine)
        self.owners = (EDGE,)
        self.turns(20)
        self.assertEqual([h for h, _ in self.desk.asked], [mine.hwnd, self.dash.hwnd])

    def test_two_owners_or_none_is_nobody_and_says_nothing(self):
        for owners in ((), (EDGE, BRAVE), (9999,)):
            with self.subTest(owners=owners):
                self.owners, self.gw = owners, self.make()
                self.desk.minimize(self.dash, self.game)
                self.play(60)
                self.assertEqual((self.desk.asked, self.marks, self.looks), ([], [], 0))
                self.assertEqual(self.said("could not be told"), [], "that line is about closing")

    def test_a_fault_is_said_once_and_stops_nothing(self):
        self.play()
        with mock.patch.object(winutil, "dashboard_look", side_effect=OSError("no")):
            self.turns(60)
        self.assertEqual(len(self.said("the look at the dashboard's window failed")), 1)
        self.desk.minimize(self.dash, self.game)
        self.turns(20)
        self.assertEqual(len(self.desk.asked), 1, "and goes on once it can")


class Said(Case):
    def test_a_short_cover_is_not_said_and_a_long_one_once(self):
        self.play()
        over = self.desk.add(BRAVE, SIDE)
        self.turns(4.5)                                # the Start menu, a notification
        self.desk.windows.remove(over)
        self.turns(10)
        self.assertEqual(self.marks, [])
        self.desk.windows.insert(0, over)
        self.turns(60)
        self.assertEqual([(w, f["by"]) for w, f in self.marks], [("window covered", "brave.exe")])
        self.assertTrue(5 <= self.marks[0][1]["for_s"] <= 5.5, self.marks)
        self.assertEqual(len(self.said("covered by brave.exe since ")), 1)
        self.assertEqual(self.desk.asked, [], "covered: never moved")
        self.desk.windows.remove(over)
        self.turns(10)
        self.assertEqual(self.what(), ["window covered", "window shown"])
        self.assertGreater(self.marks[1][1]["after_s"], 60)
        self.assertEqual(self.gw.status()["watch"]["state"], "shown")

    def test_another_program_over_it_is_said_once_it_has_stayed(self):
        self.play()
        first = self.desk.add(BRAVE, SIDE)
        self.turns(10)
        second = self.desk.add(BRAVE + 1, SIDE)        # another window of the same program: no news
        self.table.append((BRAVE + 1, "brave.exe", 950.0))
        self.turns(20)
        self.assertEqual(self.what(), ["window covered"])
        third = self.desk.add(DISCORD, SIDE)
        self.turns(4)
        self.assertEqual(self.what(), ["window covered"])
        self.turns(4)
        self.assertEqual([f["by"] for _w, f in self.marks], ["brave.exe", "Discord.exe"])
        self.assertLess(self.marks[1][1]["for_s"], 6, "since that program took over")
        for w in (first, second, third):
            self.desk.windows.remove(w)

    def test_two_programs_one_after_the_other_are_one_cover(self):
        self.play()
        first = self.desk.add(BRAVE, SIDE)
        self.turns(4)
        self.desk.add(DISCORD, SIDE)
        self.desk.windows.remove(first)
        self.turns(4)
        self.assertEqual([(w, f["by"]) for w, f in self.marks], [("window covered", "Discord.exe")])

    def test_minimized_before_the_game_starts_is_said_and_it_comes_back(self):
        self.desk.minimize(self.dash, self.game)
        self.play(8)
        self.assertEqual(self.what()[:2], ["window minimized", "window brought back"])

    def test_a_program_is_its_bare_name_and_never_a_path_or_a_title(self):
        """What the log, the status and the recording hold of another program."""
        for name, want in (("brave.exe", "brave.exe"), ("notepad++.exe", "notepad++.exe"), ("RSI Launcher.exe",) * 2,
                           ("C:\\Tools\\x\\a.exe", "another program"), ("https://a.b/c.exe", "another program"),
                           ("My diary - Brave", "another program"), ("", "another program"), (None, "another program"),
                           ("x" * 80 + ".exe", "another program"), ("a\nb.exe", "another program"), ("caf\u00e9.exe", "another program")):
            with self.subTest(name=name):
                self.table[2] = (BRAVE, name, 900.0)
                self.assertEqual(window.WindowWatch._program(BRAVE, self.table), want)
        self.assertEqual(window.WindowWatch._program(4242, self.table), "another program")
        self.assertIsNone(window.WindowWatch._program(None, self.table))

    def test_status_says_the_last_one_in_words_too(self):
        clock = lambda t: "5:14:02 PM"                 # noqa: E731
        self.play()
        self.assertIsNone(self.gw.status()["watch"]["state"])
        self.assertNotIn("shown", command()._window_words(self.gw.status(), clock))
        self.desk.minimize(self.dash, self.game)
        self.turns(2)
        got = self.gw.status()["watch"]
        self.assertEqual((got["state"], got["by"], got["left_down"], got["restore"]), ("minimized", "StarCitizen.exe", False, True))
        self.assertIn("; minimized at 5:14:02 PM, StarCitizen.exe in front", command()._window_words(self.gw.status(), clock))
        self.turns(8)
        self.assertIn("; shown at 5:14:02 PM", command()._window_words(self.gw.status(), clock))
        self.desk.minimize(self.dash)
        self.turns(3)
        self.assertIn("; minimized at 5:14:02 PM, left down for this run of the game", command()._window_words(self.gw.status(), clock))
        self.dash.iconic = False
        self.desk.add(BRAVE, SIDE)
        self.turns(9)
        self.gw.game_ended()
        self.assertIn("; covered at 5:14:02 PM by brave.exe", command()._window_words(self.gw.status(), clock), "kept after the game")

    def test_the_look_is_made_every_two_seconds(self):
        self.play(0)
        self.assertEqual(self.looks, 1)
        self.turns(60)
        self.assertEqual(self.looks, 31)

    def test_the_browser_is_looked_for_every_ten_seconds_while_there_is_none(self):
        self.owners, asked = (), []
        with mock.patch.object(winutil, "profile_browser", lambda folder: asked.append(1) or ()):
            self.play(0)
            self.turns(60)
        self.assertEqual(len(asked), 7)


def command():
    """dashboard/scdash.py, the command file, whose package has the same name."""
    import importlib.util
    if "scdash_command_t1243" not in sys.modules:
        spec = importlib.util.spec_from_file_location("scdash_command_t1243", lib.DASHBOARD / "scdash.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["scdash_command_t1243"] = mod
    return sys.modules["scdash_command_t1243"]


class Setting(unittest.TestCase):
    def test_on_by_default_and_a_wrong_value_takes_the_default_with_a_note(self):
        self.assertIs(config.DEFAULTS["window"]["restore_during_game"], True)
        for value, want, noted in ((True, True, False), (False, False, False), ("no", True, True), (0, True, True), (None, True, True)):
            notes = []
            ok, out = config._check("window", config.DEFAULTS["window"], {"restore_during_game": value}, notes)
            self.assertTrue(ok)
            self.assertIs(out["restore_during_game"], want, value)
            self.assertEqual(notes, ["setting 'window.restore_during_game' has the wrong type or is out of range; using True"] * noted)
        for value, want in ((True, True), (False, False), ("yes", False)):
            self.assertIs(tw.game_window(tw.Mono(), restore_during_game=value).watch.restore, want, value)
        self.assertIs(tw.game_window(tw.Mono()).watch.restore, True)

    def test_the_example_config_says_what_it_does(self):
        example = json.loads((lib.DASHBOARD / "config.example.json").read_text(encoding="utf-8"))
        self.assertIs(example["window"]["restore_during_game"], True)
        self.assertIn(" restore_during_game: true (the default)", example["_window"])


class Recorded(unittest.TestCase):
    """The recording takes a program's bare name in these marks, and no other text."""

    def kept(self, what, fields):
        out = []
        svc = types.SimpleNamespace(_rec_asked=True, _rec_refused=0, _rec_events=0, _rec_emit=lambda kind, f: out.append((kind, f)))
        service.Service._rec_event(svc, what, fields)
        self.assertEqual(svc._rec_events, 0)
        return out[0][1], svc._rec_refused

    def test_the_program_alone(self):
        self.assertEqual(self.kept("window minimized", {"by": "brave.exe"}), ({"what": "window minimized", "by": "brave.exe"}, 0))
        self.assertEqual(self.kept("window covered", {"by": "another program", "for_s": 5.0})[0]["by"], "another program")
        self.assertEqual(self.kept("window minimized", {"by": None}), ({"what": "window minimized", "by": None}, 0))
        for what, fields in (("window covered", {"by": "My diary - Brave"}), ("window covered", {"by": "C:\\x\\brave.exe"}),
                             ("window covered", {"title": "brave.exe"}), ("window opened", {"by": "brave.exe"})):
            self.assertEqual(self.kept(what, fields), ({"what": what}, 1), fields)

    def test_the_writer_and_the_reader_take_the_marks(self):
        from scdash import recorder
        faults = [0]
        line = {"what": "window covered", "by": "notepad++.exe", "for_s": 5.2}
        self.assertEqual((recorder._generic(line, faults), faults), (line, [0]))
        self.assertLessEqual(window.WATCH_MARKS, set(recordread.SVC_WORDS))
        self.assertEqual(recordread._svc_text(line), "window covered, by notepad++.exe, for_s 5.2")


CHILD = r'''
import ctypes, json, sys, time
from ctypes import wintypes
name, how = sys.argv[1], json.loads(sys.argv[2])
u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
u.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
u.OpenDesktopW.restype = wintypes.HANDLE
u.SetThreadDesktop.argtypes = [wintypes.HANDLE]
if not u.SetThreadDesktop(u.OpenDesktopW(name, 0, False, 0x10000000)):
    sys.exit("no desktop: no window is made")               # never on the user's
u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
LR = ctypes.c_ssize_t
PROC = ctypes.WINFUNCTYPE(LR, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.DefWindowProcW.restype = LR
class WC(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("fn", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int),
                ("inst", wintypes.HINSTANCE), ("icon", wintypes.HICON), ("cur", wintypes.HANDLE),
                ("bg", wintypes.HBRUSH), ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u.CreateWindowExW.restype = wintypes.HWND
k.GetModuleHandleW.restype = wintypes.HMODULE
k.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
activated = []
def fn(h, m, w, l):
    if m == 0x0006 and w & 0xFFFF:
        activated.append(1)
    return u.DefWindowProcW(h, m, w, l)
P = PROC(fn)
c = WC(); c.fn = P; c.inst = k.GetModuleHandleW(None); c.name = "Chrome_WidgetWin_T1243"
u.RegisterClassW(ctypes.byref(c))
h = u.CreateWindowExW(0, c.name, "stand-in", 0x10000000 | how["style"], *how["at"], None, None, c.inst, None)
if how.get("max"):
    u.ShowWindow(h, 3)
def rect():
    r = wintypes.RECT(); u.GetWindowRect(h, ctypes.byref(r)); return [r.left, r.top, r.right, r.bottom]
def pump(s):
    m, end = wintypes.MSG(), time.monotonic() + s
    while time.monotonic() < end:
        while u.PeekMessageW(ctypes.byref(m), None, 0, 0, 1):
            u.DispatchMessageW(ctypes.byref(m))
        time.sleep(0.01)
def say(**x):
    print(json.dumps(x), flush=True)
pump(0.1); before = rect()
u.ShowWindow(h, 6); pump(0.1); del activated[:]
say(hwnd=h, minimized=bool(u.IsIconic(h)))
end = time.monotonic() + 15
while u.IsIconic(h) and time.monotonic() < end:
    pump(0.05)
pump(0.3)
say(minimized=bool(u.IsIconic(h)), same=rect() == before, zoomed=bool(u.IsZoomed(h)), activated=len(activated))
sys.stdin.readline()
'''


@unittest.skipUnless(WINDOWS, "Windows only")
class Real(unittest.TestCase):
    """The two calls against a real window of another process, on a desktop of its own that nobody switches to: nothing of
    it is on the user's screen, and it cannot take the user's focus."""

    def on_a_desktop(self, body):
        """`body(name)` in a thread that works on a new, unshown desktop; its result, or its error raised here."""
        u, out = ctypes.WinDLL("user32", use_last_error=True), {}
        u.CreateDesktopW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
        u.CreateDesktopW.restype = wintypes.HANDLE
        u.SetThreadDesktop.argtypes = u.CloseDesktop.argtypes = [wintypes.HANDLE]
        name = "scdash-t1243-%s" % uuid.uuid4().hex[:12]
        desk = u.CreateDesktopW(name, None, None, 0, 0x10000000, None)
        if not desk:
            self.skipTest("this account may make no desktop")

        def run():
            try:
                if not u.SetThreadDesktop(desk):
                    raise OSError("the thread could not move to the desktop")
                out["got"] = body(name)
            except BaseException as e:                 # noqa: BLE001 - raised again in the test's own thread
                out["error"] = e
        t = threading.Thread(target=run)
        t.start()
        t.join(40)
        u.CloseDesktop(desk)
        self.assertFalse(t.is_alive())
        if "error" in out:
            raise out["error"]
        return out["got"]

    def test_it_comes_back_as_it_was_and_is_not_activated(self):
        wide, high = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
        shapes = {"full screen": {"style": 0x80000000, "at": [0, 0, wide, high]},
                  "maximized": {"style": 0x00CF0000, "at": [60, 60, 700, 500], "max": True},
                  "a plain window": {"style": 0x00CF0000, "at": [60, 60, 700, 500]}}

        def body(name):
            got = {}
            for shape, how in shapes.items():
                p = subprocess.Popen([sys.executable, "-c", CHILD, name, json.dumps(how)], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, creationflags=0x08000000)
                try:
                    first = json.loads(p.stdout.readline())
                    down = winutil.dashboard_look(p.pid)
                    refused = winutil.bring_back(first["hwnd"], p.pid + 4, ())
                    word = winutil.bring_back(first["hwnd"], p.pid, ())
                    after = json.loads(p.stdout.readline())
                    got[shape] = (first, down, refused, word, after, winutil.dashboard_look(p.pid))
                finally:
                    p.stdin.close()
                    p.wait(20)
                    p.stdout.close()
            return got
        for shape, (first, down, refused, word, after, up) in self.on_a_desktop(body).items():
            with self.subTest(shape=shape):
                self.assertTrue(first["minimized"])
                self.assertEqual((down["hwnd"], down["state"], refused, word), (first["hwnd"], "minimized", "changed", "asked"))
                self.assertEqual(after, {"minimized": False, "same": True, "zoomed": shape == "maximized", "activated": 0})
                self.assertEqual((up["hwnd"], up["state"]), (first["hwnd"], "shown"))


if __name__ == "__main__":
    unittest.main()
