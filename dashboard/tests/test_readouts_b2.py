"""Stage B2 of plan T1009 (5.5, R-B4; T1029): 5.0's own master mode, jump and operator mode win when
the stream sends them, today's rules decide when it does not, and the model says which. Also the binding
checks' `not ours` (recordcheck.not_ours) and the recorder keeping B1's 5.0 numbers, never a text.
Every value is invented."""
import json
import unittest

import scdash_testlib as lib          # noqa: F401 - puts the package on the path
from scdash import operatormode as om, readouts as ro, recordcheck, recorder

import test_recordread as trr

ABSENT = object()
SEATED = {"locomotion": "SEATED", "in_vehicle": True, "crew_role": "PILOT"}
RULE_SCM = dict(SEATED, warn_qdrv="OFF", power_engines=True)                  # the rule: SCM
RULE_NAV = dict(SEATED, warn_qdrv="NOMINAL", power_engines=True)              # the rule: NAV
RULE_JUMP = dict(RULE_NAV, speed_limiter=True, esp=False, g_safe=False, power_shield_generators=False,
                 power_shield_emitters=False, speed_mps=900.0)                 # the rule: a jump
TODAY_SHIP = {"class", "type", "speed", "jump", "fuel", "qt_fuel", "gear", "vtol", "coupled", "lights", "lamp",
              "master", "master_field", "power", "decoys", "noise"}
B2_SHIP = {"master_from", "master_spooling", "jump_from", "operator"}
SDK = {"texts": False, "contract": None, "fields": None}
# Not a word of CIG's enums (or not a string): each is absent, as UNSPECIFIED is.
UNKNOWN = ("UNSPECIFIED", "", "navigation", "Stealth", "WARP", 3, True, ["SCM"], {"mode": "SCM"})


def readings(base, **values):
    r = dict(base)
    for k, v in values.items():
        if v is ABSENT:
            r.pop(k, None)
        else:
            r[k] = v
    return r


def ship(r, sdk=SDK, mark=True):
    return ro._clean({"readings": r}, False, False, mark, sdk=sdk)["ship"]


class MasterFromTheStream(unittest.TestCase):
    def test_each_word_wins_over_the_rule(self):
        for base, rule in ((RULE_SCM, "SCM"), (RULE_NAV, "NAV"), (SEATED, None)):
            for value, want in (("NAVIGATION", "NAV"), ("SCM", "SCM"), ("STEALTH", "STEALTH")):
                with self.subTest(rule=rule, value=value):
                    sh = ship(readings(base, master_mode=value))
                    self.assertEqual((sh["master"], sh["master_field"], sh["master_from"]), (want, True, "stream"))
                    self.assertEqual(ro._master(readings(base, master_mode=value)), want)

    def test_absent_unspecified_or_unknown_is_the_rule(self):
        for base, rule in ((RULE_SCM, "SCM"), (RULE_NAV, "NAV"), (SEATED, None)):
            for value in (ABSENT, None) + UNKNOWN:
                with self.subTest(rule=rule, value=value):
                    sh = ship(readings(base, master_mode=value))
                    self.assertEqual((sh["master"], sh["master_field"], sh["master_from"]), (rule, False, "rule"))

    def test_spooling_only_with_the_streams_word(self):
        cases = ((dict(master_mode="NAVIGATION", master_mode_spooled=False), True),
                 (dict(master_mode="NAVIGATION", master_mode_spooled=True), False),
                 (dict(master_mode="SCM"), False),                              # spooled not sent: not read
                 (dict(master_mode="NAVIGATION", master_mode_spooled=None), False),
                 (dict(master_mode=None, master_mode_spooled=False), False),    # the rule's word: no spool
                 (dict(master_mode_spooled=False), False))
        for values, want in cases:
            with self.subTest(values=values):
                self.assertIs(ship(readings(RULE_SCM, **values))["master_spooling"], want)

    def test_the_own_path_keeps_todays_ship_part(self):
        for r in (readings(RULE_SCM, master_mode="STEALTH", qt_state="TRAVELING", operator_mode="MINING"), RULE_JUMP):
            with self.subTest(r=r):
                self.assertEqual(set(ro.clean({"readings": r})["ship"]), TODAY_SHIP)
                self.assertEqual(set(ship(r)), TODAY_SHIP | B2_SHIP)
        # the stream's words decide on every path: 5.0's master word and jump on the own reader too
        sh = ro.clean({"readings": readings(RULE_JUMP, master_mode="SCM", qt_state="IDLE")})["ship"]
        self.assertEqual((sh["master"], sh["jump"], sh["speed"]), ("SCM", False, 900.0))


class JumpFromTheStream(unittest.TestCase):
    def test_traveling_is_the_jump_and_every_other_state_is_not(self):
        for base in (RULE_JUMP, RULE_SCM):
            for mark in (True, False):
                for state in ro.QT_STATES:
                    with self.subTest(rule=base is RULE_JUMP, mark=mark, state=state):
                        sh = ship(readings(base, qt_state=state, speed_mps=900.0), mark=mark)
                        self.assertIs(sh["jump"], state == "TRAVELING")
                        self.assertEqual(sh["speed"], None if state == "TRAVELING" else 900.0)
                        self.assertEqual(sh["jump_from"], "stream")
        self.assertEqual(ro.QT_STATES.keys(), {"OFF", "IDLE", "ALIGNING", "TRAVELING", "COOLDOWN"})

    def test_absent_unspecified_or_unknown_is_the_rule_and_its_mark(self):
        for value in (ABSENT, None) + UNKNOWN:
            with self.subTest(value=value):
                self.assertIs(ship(readings(RULE_JUMP, qt_state=value), mark=True)["jump"], True)
                self.assertIs(ship(readings(RULE_JUMP, qt_state=value), mark=False)["jump"], False)
                self.assertIs(ship(readings(RULE_SCM, qt_state=value))["jump"], False)
                self.assertIsNone(ship(readings(RULE_JUMP, qt_state=value, warn_qdrv=None))["jump"])
                self.assertEqual(ship(readings(RULE_JUMP, qt_state=value))["jump_from"], "rule")

    def test_the_mark_returns_the_word_and_the_rule_runs_underneath(self):
        jm = ro.JumpMark()
        self.assertFalse(jm.follow(readings(RULE_NAV, esp=True), 0.0, "k"))
        self.assertTrue(jm.follow(readings(RULE_SCM, qt_state="TRAVELING"), 1.0, "k"))    # the word alone
        self.assertFalse(jm.follow(readings(RULE_JUMP, qt_state="IDLE"), 2.0, "k"))       # the word over the rule
        # the rule's spell began at 2.0 s with the drive's edge (ESP read True at 0.0 s, inside 2.5 s): when
        # the word goes, the rule is right at once
        self.assertTrue(jm.follow(readings(RULE_JUMP), 3.0, "k"))
        # the same run without the word: the same rule
        jm2 = ro.JumpMark()
        jm2.follow(readings(RULE_NAV, esp=True), 0.0, "k")
        jm2.follow(RULE_SCM, 1.0, "k")
        self.assertTrue(jm2.follow(RULE_JUMP, 2.0, "k"))
        self.assertTrue(jm2.follow(RULE_JUMP, 3.0, "k"))

    def test_one_invented_flight_gives_the_same_jump_by_either_source(self):
        """A jump from 10 s to 40 s: the rule's readings (ESP falls with the drive, rises at the arrival),
        and the same frames carrying 5.0's word with the rule broken (no quantum light), walked as
        `Readouts._from` walks them: the same jump, frame by frame, and the same speed shown."""
        def rule_frame(t):
            if 10 <= t < 40:
                return dict(RULE_JUMP)
            return readings(RULE_NAV, speed_limiter=True, esp=True, g_safe=False, speed_mps=120.0 + t)

        def stream_frame(t):
            r = readings(rule_frame(t), warn_qdrv="OFF")                         # the rule now reads no jump
            r["qt_state"] = "TRAVELING" if 10 <= t < 40 else ("ALIGNING" if 5 <= t < 10 else "IDLE")
            return r

        def walk(frame):
            jm, out = ro.JumpMark(), []
            for t in range(60):
                r = frame(t)
                mark = jm.follow(r, float(t), "k")
                sh = ro._clean({"readings": r}, False, False, mark, sdk=SDK)["ship"]
                out.append((sh["jump"], sh["speed"]))
            return out
        by_rule, by_stream = walk(rule_frame), walk(stream_frame)
        self.assertEqual(by_rule, by_stream)
        self.assertEqual([t for t, (j, _) in enumerate(by_rule) if j], list(range(10, 40)))
        self.assertFalse(any(j for j, _ in walk(lambda t: readings(stream_frame(t), qt_state=ABSENT))))


    def test_the_key_ring_counts_the_word_that_decided(self):
        for r, sdk, want in ((RULE_JUMP, SDK, set(ro.JUMP_RULE + ro.JUMP_MARK)),
                             (readings(RULE_JUMP, qt_state="TRAVELING"), SDK, {"qt_state"}),
                             (readings(RULE_JUMP, qt_state="IDLE"), SDK, {"speed_mps"}),
                             (RULE_JUMP, None, set(ro.JUMP_RULE + ro.JUMP_MARK))):
            with self.subTest(want=want):
                names = set(ro.shown({"ship": ship(r, sdk=sdk)})) - set(ro.BAND)
                self.assertEqual(names, want - set(ro.BAND))


class JumpSpellsFromTheStream(trr.Case):
    """The recording checks' jump (`recordcheck.jump_spells`) follows the game's word as the page does."""

    def test_traveling_is_the_spell_and_the_rule_is_not_asked(self):
        nav = dict(dict(trr.BASE_TEL, **trr.NAV_TEL), speed_limiter=True, esp=True, g_safe=False)
        b = trr.Build(tel=dict(nav, qt_state="IDLE")).tel(10_000, qt_state="ALIGNING") \
            .tel(20_000, qt_state="TRAVELING").tel(22_000, esp=False).tel(50_000, qt_state="COOLDOWN") \
            .tel(60_000, esp=True)
        self.assertEqual(recordcheck.jump_spells(self.ctx(b)), [(20_000, 50_000, True)])
        # the word gone in the middle of a jump: the rule, which followed it underneath, goes on
        b = trr.Build(tel=dict(nav, qt_state="IDLE")).tel(20_000, qt_state="TRAVELING", esp=False) \
            .tel(30_000, qt_state=None).tel(50_000, esp=True)
        self.assertEqual(recordcheck.jump_spells(self.ctx(b)), [(20_000, 50_000, True)])


class OperatorFromTheStream(unittest.TestCase):
    WORDS = {"FLIGHT": "GUN", "COMBAT": "GUN", "MISSILE": "MSL", "SCANNING": "SCN", "MINING": "MINE",
             "SALVAGE": "SALV", "QUANTUM_NAVIGATION": "QTM", "TURRET": "TUR", "REFUEL": "REFUEL",
             "INACTIVE": "INACTIVE"}

    def test_each_word_of_the_table(self):
        # FLIGHT and COMBAT are open until B0 (plan 5.6 item 3): which one Guns mode sends [verify]
        self.assertEqual(om.STREAM_WORDS, self.WORDS)
        for value, want in self.WORDS.items():
            with self.subTest(value=value):
                self.assertEqual(om.stream_word(value), want)
                op = ship(readings(RULE_SCM, operator_mode=value))["operator"]
                self.assertEqual(op, {"word": want, "from": "stream"})

    def test_absent_unspecified_or_unknown_is_the_rule(self):
        for value in (ABSENT, None, "GUN", "mining") + UNKNOWN:
            with self.subTest(value=value):
                self.assertIsNone(om.stream_word(None if value is ABSENT else value))
                self.assertEqual(ship(readings(RULE_SCM, operator_mode=value))["operator"],
                                 {"word": None, "from": "rule"})
        foot = ro._clean({"readings": {"locomotion": "ON_FOOT", "operator_mode": "MINING"}}, False, False, sdk=SDK)
        self.assertIsNone(foot["ship"])                                        # on foot: no ship part, no word

    def test_the_trackers_word_wins_at_once_and_the_rule_runs_underneath(self):
        t = om.Tracker()
        self.assertTrue(t.press(om.MTQ, 17))                                   # the knob: GUN, by the rule
        self.assertEqual((t.model, t.source), ({"operator": "GUN", "laser": None}, "rule"))
        self.assertTrue(t.stream("SCANNING"))                                  # the game's word, at once
        self.assertEqual((t.model, t.source), ({"operator": "SCN", "laser": None}, "stream"))
        self.assertFalse(t.press(om.MTQ, 20))                                  # the rule moves underneath
        self.assertEqual(t.state["operator"], "MINE")
        self.assertEqual(t.model["operator"], "SCN")
        self.assertFalse(t.stream("SCN"))                                      # the model's own word, the same
        self.assertTrue(t.stream(None))                                        # the word gone: the rule's, at once
        self.assertEqual((t.model, t.source), ({"operator": "MINE", "laser": None}, "rule"))
        for value in ("UNSPECIFIED", "scan", 4, ""):
            with self.subTest(value=value):
                self.assertFalse(t.stream(value))
                self.assertEqual((t.model["operator"], t.source), ("MINE", "rule"))
        self.assertTrue(t.stream("TURRET"))
        self.assertEqual(set(t.model), {"operator", "laser"})                  # the board's shape is today's
        self.assertTrue(t.reset())
        self.assertEqual((t.model, t.word, t.source), ({"operator": None, "laser": None}, None, None))

    def test_without_a_stream_word_the_tracker_is_todays(self):
        a, b = om.Tracker(), om.Tracker()
        for device, button in ((om.MTQ, 17), (om.AB6, 4), (om.AB6, 4), (om.MTQ, 19)):
            a.press(device, button)
            b.stream(None)
            b.press(device, button)
            self.assertEqual((a.model, a.state), (b.model, b.state))


class NotOurs(trr.Case):
    def test_a_change_with_no_rig_press_is_not_ours(self):
        b = trr.Build().tel(trr.PRESS, lights_on=True)
        ctx = self.ctx(b)
        got = [x for x in ctx.not_ours if x["control"] == "js2_button27"]
        self.assertEqual([x["verdict"] for x in got], ["not ours"])
        self.assertFalse(any(x["verdict"] == "differed" for x in ctx.not_ours))
        self.assertFalse([x for x in ctx.results if x["control"] == "js2_button27"])

    def test_a_change_after_a_rig_press_is_ours(self):
        rule = recordcheck.RULE_OF["js2_button27"]
        b = trr.Build().press(rule["d"], rule["b"], trr.PRESS).tel(trr.PRESS + 600, lights_on=True)
        ctx = self.ctx(b)
        self.assertFalse([x for x in ctx.not_ours if x["control"] == "js2_button27"])
        self.assertEqual([x["verdict"] for x in ctx.results if x["control"] == "js2_button27"], ["agreed"])
        # any rig press inside the window makes it not counted; one past the window does not
        b = trr.Build().press("MTQ", 65, trr.PRESS).tel(trr.PRESS + recordcheck.WINDOW_MS + 500, lights_on=True)
        self.assertEqual([x["verdict"] for x in self.ctx(b).not_ours if x["control"] == "js2_button27"], ["not ours"])


class RecorderKeepsB1sNumbers(unittest.TestCase):
    def test_a_5_0_frames_numbers_are_kept_and_its_texts_are_not(self):
        frame = {"qt_state": "TRAVELING", "operator_mode": "MINING", "game_state": "IN_GAME", "menu_open": False,
                 "armistice": True, "qt_spool_frac": 0.5, "qt_calibration_frac": 1.0, "crime_stat": 2,
                 "qt_eta_s": 312.4, "qt_distance_m": 4.12e10, "debug_fps": 58.34, "debug_frame_ms": 17.21,
                 "debug_main_ms": 11.5, "debug_render_ms": 8.2, "debug_gpu_ms": 9.1, "debug_vram_used_mb": 8397,
                 "debug_vram_budget_mb": 10240, "debug_ping_ms": 64.0, "debug_loss_pct": 0.4,
                 "debug_server_fps": 28.0}
        texts = {"qt_destination": "Invented Station", "jurisdiction": "Invented Law"}
        kept = recorder.keep_readings(dict(frame, **texts), b"salt")
        self.assertEqual(set(kept), set(frame))
        self.assertEqual((kept["qt_state"], kept["operator_mode"], kept["crime_stat"], kept["menu_open"]),
                         ("TRAVELING", "MINING", 2, False))
        self.assertEqual((kept["qt_spool_frac"], kept["debug_fps"], kept["qt_eta_s"]), (0.5, 58.3, 312))
        self.assertNotIn("Invented", json.dumps(kept))
        # a word outside its set, a fraction or count out of shape: not kept
        bad = recorder.keep_readings({"qt_state": "WARP", "operator_mode": "Invented", "crime_stat": -1,
                                      "qt_spool_frac": "half"}, b"salt")
        self.assertEqual(bad, {})


if __name__ == "__main__":
    unittest.main()
