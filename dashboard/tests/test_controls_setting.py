"""Plan DX, stage DX-S part B: the setting `page.controls` ("hide", the default since 2026-12-12, the
user's choice in DECISIONS ST-11, or "show"; "show" was the default before), kept in
config.json, looked at live and sent as `service.page.controls` exactly as `page.orientation` is
(PLAN.md §5.7; requirements DX-R20 to DX-R23). The page side (the switch, hiding the block) is
stage DX-P1's.

Every config.json here is a temporary folder's. Run alone with
`python -m unittest discover -s dashboard/tests -p "test_controls_setting.py"`."""
import json
import unittest

import scdash_testlib as lib
import test_wiring as tw                   # its helpers only: its classes are not this module's names
from scdash import config, service
from scdash.service import BadRequest

RUN_A = tw.RUN_A


class Judged(unittest.TestCase):
    """config.page_setting and load_settings for the new key."""

    def test_its_words_and_its_default(self):
        self.assertEqual(config.CONTROLS, ("show", "hide"))
        self.assertEqual(config.DEFAULTS["page"]["controls"], "hide")      # the user's choice, Dec 12 (ST-11)
        self.assertEqual(config.CHOICES["page.controls"], config.CONTROLS)
        for word in config.CONTROLS:
            page, given, notes = config.page_setting({"page": {"controls": word}})
            self.assertEqual((page, given, notes), ({"orientation": "auto", "controls": word}, False, []), word)

    def test_given_keeps_meaning_an_accepted_orientation(self):
        self.assertEqual(config.page_setting({"page": {"orientation": "portrait", "controls": "hide"}}),
                         ({"orientation": "portrait", "controls": "hide"}, True, []))
        self.assertFalse(config.page_setting({"page": {"controls": "hide"}})[1], "controls alone is not `given`")

    def test_dx_r22_no_page_and_no_controls_give_the_default_hide(self):
        self.assertEqual(config.page_setting({})[0]["controls"], "hide")
        self.assertEqual(config.page_setting({"page": {"orientation": "landscape"}})[0]["controls"], "hide")
        with lib.TempDir() as d:
            s, notes = config.load_settings(d)                      # no config.json at all
        self.assertEqual((s["page"]["controls"], notes), ("hide", []))

    def test_dx_r22_a_wrong_word_gives_the_default_and_leaves_the_layout(self):
        for bad in ("maybe", True, 1, "Show", "", None, ["show"]):
            page, given, notes = config.page_setting({"page": {"orientation": "portrait", "controls": bad}})
            self.assertEqual((page, given), ({"orientation": "portrait", "controls": "hide"}, True), repr(bad))
            self.assertEqual(notes, ["setting 'page.controls' must be one of 'show', 'hide'; using 'hide'"], repr(bad))


class Endpoint(tw.WiringCase):
    def look(self, svc):
        svc._next_theme_check = 0.0
        svc.tick()

    def sent(self, svc):
        return json.loads(svc.hub.latest)["service"]["page"]

    def logged(self, svc):
        return svc.paths.log.read_text(encoding="utf-8")

    def test_dx_r20_the_endpoint_writes_it_and_keeps_every_other_key(self):
        tw.write_config(self.inst.data, tw.HAND_WRITTEN.encode("utf-8"))
        svc = self.started(RUN_A, running=False)
        before = json.loads(tw.config_bytes(self.inst.data))
        for word in ("show", "hide", "show"):
            status, answer = svc._api_settings(tw.Req({"key": "page.controls", "value": word}))
            self.assertEqual(status, 200, answer)
            self.assertEqual((answer["value"], answer["settings"]["page.controls"], answer["page"]["controls"]),
                             (word, word, word))
            self.assertEqual(answer["page"]["orientation"], "auto")
            after = json.loads(tw.config_bytes(self.inst.data))
            self.assertEqual(after["page"]["controls"], word)
            self.assertEqual(tw.without(after, "page.controls"), tw.without(before, "page.controls"), "every other key kept")
            self.assertEqual(self.sent(svc)["controls"], word, "the next message")
        self.assertIn("config.json: page.controls set to show from the page", self.logged(svc))
        self.assertIn("page controls show (was hide)", self.logged(svc))

    def test_dx_r20_any_other_value_is_a_400_and_writes_nothing(self):
        svc = self.started(RUN_A, running=False)
        tw.write_config(self.inst.data, {"page": {"orientation": "portrait"}})
        before = tw.config_bytes(self.inst.data)
        for bad in ("maybe", "Hide", "auto", "", True, 1, None, ["hide"], "hide ", "x" * 40):
            self.assertEqual(svc._api_settings(tw.Req({"key": "page.controls", "value": bad})),
                             (400, {"error": "controls must be one of: show, hide"}), repr(bad))
        self.assertEqual(svc._api_settings(tw.Req({"key": "page.orientation", "value": "hide"})),
                         (400, {"error": "orientation must be one of: auto, landscape, portrait"}), "its own words")
        self.assertEqual(tw.config_bytes(self.inst.data), before)
        self.assertEqual(service.setting_value("page.controls", "hide"), "hide")
        with self.assertRaises(BadRequest):
            service.setting_value("page.controls", "landscape")       # no fall-through to the layout's words

    def test_dx_r21_the_message_and_a_hand_edit_with_no_restart(self):
        svc = self.started(RUN_A, running=False)
        self.assertEqual(self.sent(svc), {"orientation": "auto", "controls": "hide"})
        self.assertEqual(svc.status()["page"], {"orientation": "auto", "from": "default", "controls": "hide"})
        tw.write_config(self.inst.data, {"page": {"orientation": "landscape", "controls": "show"}})
        self.look(svc)
        self.assertEqual(self.sent(svc), {"orientation": "landscape", "controls": "show"})
        self.assertEqual(svc._settings_in_force()["page.controls"], "show")
        self.assertEqual(svc.status()["page"]["controls"], "show")
        tw.write_config(self.inst.data, {"page": {"orientation": "landscape", "controls": "hide"}})
        sent = svc.publishes
        self.look(svc)
        self.assertEqual(self.sent(svc), {"orientation": "landscape", "controls": "hide"},
                         "a change of the controls alone, the layout word unchanged, is taken")
        self.assertEqual(svc.publishes, sent + 1)
        self.assertNotIn("a restart is needed", self.logged(svc))

    def test_the_start_takes_it_from_the_settings(self):
        self.assertEqual(self.make(running=False, page={"orientation": "auto", "controls": "show"}).page_controls, "show")
        for bad in ("maybe", True, None):
            self.assertEqual(self.make(running=False, page={"controls": bad}).page_controls, "hide", repr(bad))

    def test_dx_r22_no_file_at_the_start_gives_the_default_hide(self):
        svc = self.started(RUN_A, running=False)
        self.assertFalse((self.inst.data / config.CONFIG_NAME).exists())
        self.assertEqual(self.sent(svc)["controls"], "hide")

    def test_dx_r22_no_page_gives_the_default_hide(self):
        tw.write_config(self.inst.data, {"theme": {"appearance": "light"}})
        svc = self.started(RUN_A, running=False)
        self.assertEqual(self.sent(svc)["controls"], "hide")

    def test_dx_r22_no_controls_gives_the_default_hide(self):
        tw.write_config(self.inst.data, {"page": {"orientation": "portrait", "controls": "show"}})
        svc = self.started(RUN_A, running=False, page={"orientation": "portrait", "controls": "show"})
        self.assertEqual(self.sent(svc)["controls"], "show")
        tw.write_config(self.inst.data, {"page": {"orientation": "portrait"}})
        self.look(svc)
        self.assertEqual(self.sent(svc), {"orientation": "portrait", "controls": "hide"})

    def test_dx_r22_a_wrong_word_gives_the_default_leaves_the_layout_and_is_logged(self):
        for i, bad in enumerate(("maybe", True, 1)):
            with self.subTest(bad=bad):
                tw.write_config(self.inst.data, {"page": {"orientation": "landscape", "controls": "show"}})
                svc = self.started(RUN_A, running=False, page={"orientation": "landscape", "controls": "show"})
                tw.write_config(self.inst.data, {"page": {"orientation": "landscape", "controls": bad}})
                self.look(svc)
                self.assertEqual(self.sent(svc), {"orientation": "landscape", "controls": "hide"})
                self.assertEqual(svc.page_orientation, "landscape")
                self.assertIn("config: setting 'page.controls' must be one of 'show', 'hide'; using 'hide'", self.logged(svc))
                svc.close()

    def test_dx_r22_a_file_gone_under_a_running_service_gives_the_default_hide(self):
        tw.write_config(self.inst.data, {"page": {"controls": "show"}})
        svc = self.started(RUN_A, running=False, page={"controls": "show"})
        self.assertEqual(self.sent(svc)["controls"], "show")
        (self.inst.data / config.CONFIG_NAME).unlink()
        self.look(svc)
        self.assertEqual(self.sent(svc)["controls"], "hide")

    def test_dx_r22_an_unreadable_file_keeps_show(self):
        tw.write_config(self.inst.data, {"page": {"controls": "show"}})
        svc = self.started(RUN_A, running=False, page={"controls": "show"})
        path = self.inst.data / config.CONFIG_NAME
        path.unlink()
        path.mkdir()                                               # cannot be read now
        self.look(svc)
        self.assertEqual((svc.page_controls, self.sent(svc)["controls"]), ("show", "show"))
        path.rmdir()

    def test_dx_r22_a_damaged_file_keeps_show(self):
        tw.write_config(self.inst.data, {"page": {"controls": "show"}})
        svc = self.started(RUN_A, running=False, page={"controls": "show"})
        tw.write_config(self.inst.data, b'{"page": {"controls": "hide"')      # an editor halfway through a save
        self.look(svc)
        self.assertEqual((svc.page_controls, self.sent(svc)["controls"]), ("show", "show"))

    def test_dx_r23_it_is_no_board_input(self):
        svc = self.started(RUN_A, running=False)
        inputs, builds = svc._board_inputs(), svc.board_builds
        board_before = json.loads(svc.hub.latest)["board"]
        status, _ = svc._api_settings(tw.Req({"key": "page.controls", "value": "show"}))
        self.assertEqual(status, 200)
        self.assertEqual(self.sent(svc)["controls"], "show", "the message went out")
        self.assertEqual(svc._board_inputs(), inputs)
        self.assertEqual(svc.board_builds, builds, "the board was not rebuilt for it")
        self.assertEqual(json.loads(svc.hub.latest)["board"], board_before)


if __name__ == "__main__":
    unittest.main()
