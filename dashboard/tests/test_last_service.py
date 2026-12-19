"""Plan T539 §5.8 part 3 (K2-R3, K2-R7): the closing state reaches the page through the service's hint
`board_hints["last"]` (`Service._last_turn`, `_last_after_build`; dashboard/CLAUDE.md, "The closing state
on the page").

Over a live service in this process with `record.enabled` on (test_recorder_service's `RecCase`: the stream
a stand-in, the rig reader over a fake backend, never the real stick or throttle) and a `last.json` made
here. Every figure is invented.

    python -m unittest discover -s dashboard/tests -p "test_last_service.py"
"""
import json
import re
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_readouts as rd
from scdash import closing, lastread, recorder as recorderlib
from scdash.service import Service
from test_readouts_service import FIRST, RUN_A
from test_recorder_service import BALANCE_FIGURE, RecCase, lines_of, readings
from test_service import Probe, settings

LAST_FIGURE = 250000                               # invented: the balance of the last.json made here
WORDS = (str(LAST_FIGURE), "{:,}".format(LAST_FIGURE))


def has_figure(w, text):
    """The figure as a number of its own: not inside a longer run of digits, letters or a hex id (a temp file's
    id such as 0x25000000018885 once held 250000 by chance and failed the whole suite)."""
    return re.search(r"(?<![0-9A-Za-z,.])" + re.escape(w) + r"(?![0-9A-Za-z])", text) is not None


def last_obj(balance=LAST_FIGURE, closed=True, name="run-2026-12-08T20-00-00-000Z.jsonl"):
    t = int(time.time() * 1000) - 3_600_000
    return {"v": 1, "written": t + 1000,
            "recording": {"name": name, "start": t - 60_000, "tz": None, "game_gone": t if closed else None,
                          "end": t + 500 if closed else None, "why": "tail over" if closed else None},
            "items": {"balance_auec": {"v": balance, "t": t, "s": t - 50_000},
                      "vehicle_class": {"v": "DRAK_Golem", "t": t, "s": t - 40_000},
                      "fuel_hydrogen_frac": {"v": 0.5, "t": t - 1000, "s": t - 30_000}}}


# RUN_A cut after a line in its middle: a session still in the game (view rule "ship" while it runs);
# the whole RUN_A ends its session, so its view rule is "no_game" even with the game running.
LIVE_LOG = RUN_A[: RUN_A.index(b"\n", len(RUN_A) // 2) + 1]


class Case(RecCase):
    log_data = LIVE_LOG

    def svc(self, **kw):
        write = self.inst.write_log
        self.inst.write_log = lambda data: write(self.log_data)
        try:
            return super().svc(**kw)
        finally:
            self.inst.write_log = write

    def put_last(self, obj=None, raw=None):
        self.folder.mkdir(parents=True, exist_ok=True)
        data = raw if raw is not None else json.dumps(obj if obj is not None else last_obj()).encode("utf-8")
        (self.folder / "last.json").write_bytes(data)

    def log_text(self, svc):
        return svc.paths.log.read_text(encoding="utf-8") if svc.paths.log.exists() else ""


class TheHint(Case):
    def test_a_whole_run_no_game_the_game_a_live_balance_the_game_gone(self):
        obj = last_obj()
        self.put_last(obj)
        with mock.patch.object(recorderlib, "RECORD_WRITE_SECONDS", 0.1), \
                mock.patch.object(recorderlib, "RECORD_TAIL_SECONDS", 30.0):
            svc = self.svc(running=False)
            self.turn(svc, 2)
            # no game: last.json's closing state, on the payload and in the idle model
            hint = svc.board_hints["last"]
            self.assertEqual(hint, closing.glance(*closing.load(obj)))
            self.assertEqual(svc.board["last"]["balance"]["text"], "250,000")
            self.assertEqual(svc.board["last"]["ship"]["name"], "Drake Golem")
            self.assertEqual(svc.board["model"]["view"], "idle")
            self.assertEqual(svc.board["model"]["last_known"], svc.board["last"])
            # the game appears: the hint stands as it was, the payload still carries it
            self.stream.r = readings()
            svc.probe.on = True
            self.turn(svc, 3)
            self.assertTrue(svc.game_running)
            self.assertEqual(svc.board_hints["last"], hint)
            self.assertEqual(svc.board["last"]["balance"]["text"], "250,000")
            # a build that draws a live balance: None from then on, also when the readings go
            self.stream.model = rd.model("pilot")
            self.turn(svc, 3)
            self.assertIsNotNone(svc.board["readouts"]["balance"])
            self.assertEqual(svc.board["view"]["rule"], "ship")
            self.assertIsNone(svc.board_hints["last"])
            self.assertIsNone(svc.board["last"])
            self.stream.model = None
            self.turn(svc, 3)
            self.assertIsNone(svc.board_hints["last"])
            self.assertIsNone(svc.board["last"])
            # the game gone and the recorder's state written: taken again, the figure of this run
            svc.probe.on = False
            end = time.monotonic() + 10
            while svc.board_hints["last"] is None and time.monotonic() < end:
                self.turn(svc)
                time.sleep(0.05)
            self.assertEqual(svc.board_hints["last"]["balance"]["v"], BALANCE_FIGURE)
            self.turn(svc, 2)
            self.assertEqual(svc.board["last"]["balance"]["text"], "{:,}".format(BALANCE_FIGURE))
            self.assertIsNotNone(svc.recorder.closing()["recording"]["game_gone"])

    def test_t997_the_trade_desk_keeps_the_closing_states_ship_through_the_session(self):
        """T997: once a build draws a live balance the hint is None for the page, and the trade desk still has
        the closing state's ship for a press on foot before boarding ("last flown", plan T964 H-V9 step 4); the
        recorder's switch off takes it away with the hint."""
        self.put_last()
        svc = self.svc(running=False)
        self.turn(svc, 2)
        self.stream.r = readings()
        svc.probe.on = True
        self.turn(svc, 3)
        self.stream.model = rd.model("pilot")
        self.turn(svc, 3)
        self.assertIsNotNone(svc.board["readouts"]["balance"])
        self.assertIsNone(svc.board_hints["last"])
        svc.reader.state.ship = None                  # on foot, not aboard yet this session
        self.assertEqual(svc._td_ship(), ("Drake Golem", "last flown"))
        self.turn(svc, 2)                             # it stays while the session runs
        svc.reader.state.ship = None
        self.assertEqual(svc._td_ship(), ("Drake Golem", "last flown"))
        svc._rec_take_switch({"record": {"enabled": False}})
        self.turn(svc, 2)
        svc.reader.state.ship = None
        self.assertEqual(svc._td_ship(), (None, None))

    def test_an_open_recordings_object_is_never_taken(self):
        self.put_last()
        svc = self.svc(running=True)
        self.turn(svc, 2)
        hint = svc.board_hints["last"]
        self.assertIsNotNone(hint)
        svc.probe.on = False
        opened = last_obj(balance=7, closed=False, name="run-2026-12-09T20-00-00-000Z.jsonl")
        with mock.patch.object(svc.recorder, "closing", return_value=opened):
            self.turn(svc, 3)
            self.assertEqual(svc.board_hints["last"], hint, "an open recording's state would read cut short")
        closed = last_obj(balance=7, closed=True, name="run-2026-12-09T20-00-00-000Z.jsonl")
        with mock.patch.object(svc.recorder, "closing", return_value=closed):
            self.turn(svc, 2)
            self.assertEqual(svc.board_hints["last"]["balance"]["v"], 7)
            self.assertIs(svc.board_hints["last"]["cut_short"], False)
        # while the game runs nothing is taken, even a closed recording's object
        svc.probe.on = True
        self.turn(svc, 2)
        other = last_obj(balance=8, closed=True, name="run-2026-12-09T21-00-00-000Z.jsonl")
        with mock.patch.object(svc.recorder, "closing", return_value=other):
            self.turn(svc, 2)
            self.assertEqual(svc.board_hints["last"]["balance"]["v"], 7)

    def test_a_balance_under_the_menu_rule_keeps_the_hint(self):
        """At the main menu the strip draws no live cell (plan §5.8 part 3): the hint stays."""
        self.log_data = FIRST
        self.put_last()
        svc = self.svc(running=True)
        self.stream.model = rd.model("pilot")
        self.turn(svc, 3)
        self.assertEqual(svc.board["view"]["rule"], "menu")
        self.assertIsNotNone(svc.board["readouts"]["balance"])
        self.assertEqual(svc.board["last"]["balance"]["text"], "250,000")

    def test_a_dead_services_file_reads_cut_short(self):
        self.put_last(last_obj(closed=False))
        svc = self.svc(running=False)
        self.turn(svc, 2)
        self.assertIs(svc.board["last"]["cut_short"], True)
        self.assertEqual(svc.board["last"]["balance"]["text"], "250,000")


class Off(Case):
    def test_the_switch_off_reads_nothing_and_gives_none(self):
        self.put_last()
        with mock.patch.object(lastread, "read_last", wraps=lastread.read_last) as rl:
            svc = self.svc(record=False, running=False)
            self.turn(svc, 3)
            self.assertEqual(rl.call_count, 0)
            self.assertIsNone(svc.board_hints["last"])
            self.assertIsNone(svc.board["last"])
            svc._rec_take_switch({"record": {"enabled": True}})     # switched on, live: read once
            self.turn(svc, 3)
            self.assertEqual(rl.call_count, 1)
            self.assertEqual(svc.board["last"]["balance"]["text"], "250,000")
            svc._rec_take_switch({"record": {"enabled": False}})    # off again: None
            self.turn(svc, 2)
            self.assertIsNone(svc.board["last"])
            svc._rec_take_switch({"record": {"enabled": True}})     # on again: read again
            self.turn(svc, 2)
            self.assertEqual(rl.call_count, 2)

    def test_a_replay_reads_nothing_and_gives_none(self):
        self.put_last()
        self.inst.write_log(RUN_A)
        with mock.patch.object(lastread, "read_last", wraps=lastread.read_last) as rl:
            svc = Service(self.inst.data, self.inst.log, settings(record={"enabled": True}), mode="replay",
                          probe=Probe(False), names=lib.NAMES)
            self.services.append(svc)
            svc._last_turn()
            svc._last_turn()
        self.assertEqual(rl.call_count, 0)
        self.assertIsNone(svc.board_hints["last"])

    def test_an_unreadable_file_gives_none_said_once_with_no_value(self):
        self.put_last(raw=b'{"v": 1, "items": {"balance_auec": {"v": 250000, "t": 5}}' + b"\x00 not json")
        svc = self.svc(running=False)
        self.turn(svc, 3)
        self.assertIsNone(svc.board_hints["last"])
        self.assertIsNone(svc.board["last"])
        svc._rec_take_switch({"record": {"enabled": False}})
        self.turn(svc)
        svc._rec_take_switch({"record": {"enabled": True}})
        self.turn(svc, 2)
        text = self.log_text(svc)
        self.assertEqual(text.count("the closing state for the page: last.json cannot be read"), 1)
        for w in WORDS:
            self.assertFalse(has_figure(w, text), w)

    def test_a_missing_file_is_not_said(self):
        svc = self.svc(running=False)
        self.turn(svc, 2)
        self.assertIsNone(svc.board["last"])
        self.assertNotIn("the closing state for the page", self.log_text(svc))


class NoValueOutsideThePage(Case):
    def test_not_in_status_the_log_state_json_or_a_page_line(self):
        """K2-R7: no value of `last` in state.json, `status`, the service's log or a recording's page line."""
        self.put_last()
        svc = self.svc(running=False)
        self.turn(svc, 2)
        self.assertEqual(svc.board["last"]["balance"]["text"], "250,000")
        self.stream.r = readings()
        svc.probe.on = True
        svc._dirty = True
        self.turn(svc, 3)
        self.assertEqual(svc.board["last"]["balance"]["text"], "250,000")    # the hand-over, while the game starts
        st = json.dumps(svc.status())
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        text = st + self.log_text(svc)
        state = Path(self.inst.data) / "state.json"
        if state.exists():
            text += state.read_text(encoding="utf-8")
        for w in WORDS:
            self.assertFalse(has_figure(w, text), w)
        pages = [x for lines in lines_of(self.folder).values() for x in lines if x["k"] == "page"]
        self.assertTrue(pages)
        for w in WORDS:
            self.assertFalse(has_figure(w, json.dumps(pages)), w)


if __name__ == "__main__":
    unittest.main()
