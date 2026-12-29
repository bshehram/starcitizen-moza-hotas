"""Plan T1220, stage S5, part A: the button a player names himself, in settings.json's `buttons` (R-P1, R-P2).
What the service does with one is part B's, in test_service_own_buttons.py."""
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import scffb_testlib as tl
from scffb import bindings, service, settings as S

NINE = ",".join("base:%d" % n for n in range(1, 10))


class TheValue(unittest.TestCase):
    def test_R_P1_what_is_taken(self):
        for text, want in (("none", ()), (" None ", ()), ("base:3", (("base", 3),)), ("MTQ:1", (("mtq", 1),)),
                           ("js2:14,js2:15", (("js2", 14), ("js2", 15))),
                           (" Base:3 , JS2:14 ", (("base", 3), ("js2", 14))),
                           ("js 2 : 14\t,\nbase: 12", (("js2", 14), ("base", 12))),
                           ("js2:14,base:3,JS2:14", (("js2", 14), ("base", 3))),       # one named twice counts once
                           ("base:128,js64:1,mtq:100", (("base", 128), ("js64", 1), ("mtq", 100))),
                           (NINE[:-7], tuple(("base", n) for n in range(1, 9))),
                           (NINE[:-7] + ",base:1", tuple(("base", n) for n in range(1, 9)))):
            with self.subTest(text=text):
                self.assertEqual(S.parse_buttons(text), want)

    def test_R_P1_what_is_not(self):
        for text in ("", " ", ",", "base:3,", ",base:3", "base", "base:", ":3", "3", "x1:3", "ab6:3", "ab9:3", "js:3",
                     "base:0", "base:-3", "base:129", "base:1000", "base:03", "base:3.0", "js0:1", "js65:1", "js100:1",
                     "js02:1", "base:3;mtq:1", "base:3 mtq:1", "base:1 2", "js1 2:3", "base=3", "none,base:3", "auto",
                     "all", NINE,
                     "base:\u0663", "base:1\u0663", "j\u017f2:14", "base:" + "1" * 5000,   # other digits, an old s
                     None, True, 3, 3.0, ["base:3"], ("base", 3), {"base": 3}, b"base:3"):
            with self.subTest(text=str(text)[:20]):
                self.assertIsNone(S.parse_buttons(text))

    def test_R_P1_the_text_of_a_value_reads_back(self):
        for text in ("none", "base:3", "js2:14,js2:15", "mtq:1,base:128,js64:9"):
            self.assertEqual(S.button_text(S.parse_buttons(text)), text)
        self.assertEqual(S.button_text(S.parse_buttons(" JS2:14 , Base:3,js2:14")), "js2:14,base:3")

    def test_the_role_tables_are_the_bindings_and_the_effects_own(self):
        self.assertEqual(S.BUTTON_ROLES, bindings.ROLES)
        self.assertEqual(set(S.ONE_PAIR_ROLES), set(tl.effects.ONE_BUTTON))
        self.assertEqual(len(S.ONE_PAIR_ROLES), len(set(S.ONE_PAIR_ROLES)))
        self.assertFalse({"bindings", "effects"} & set(vars(S)))       # its own tables: neither is imported


class TheFile(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="scffb-buttons-")
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.path = self.dir / "settings.json"

    def write(self, obj):
        self.path.write_text(json.dumps(obj, indent=2), encoding="utf-8")

    def digest(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    # --- a file with none is what it was ------------------------------------------------------
    def test_R_P2_a_file_with_none_is_written_byte_for_byte_as_before(self):
        """The three hashes are of what `save` wrote before this stage (commit 351ffb7)."""
        S.save(self.path, S.DEFAULTS)
        before = "42fe8bd774f1c40182d251e6e925981b5130ad638b212ae4db98c8f59fb1c752"
        self.assertEqual(self.digest(), before)
        S.save(self.path, S.DEFAULTS, False)                           # an AB9's: no master named (S3)
        self.assertEqual(self.digest(), "bf228ce8d271dd800e474d0a78143c58fc17aef018e1b24f1b3211de7ea1ec69")
        # the shape of the file on the PC this was made for: another indent, and a key of before
        self.write({"schema": 1, "enabled": True, "master": 100, "stream_port": None,
                    "effects": {n: {"on": n != "tractor", "strength": 100} for n in S.NAMES}, "stream_source": "sdk"})
        got, word, named = S.load_named(self.path)
        self.assertEqual((got, word, named), (S.DEFAULTS, "ok", True))
        S.save(self.path, got, named)
        self.assertEqual(self.digest(), before)
        self.write({"schema": 1, "enabled": False, "master": 62.5, "stream_port": 2943, "volume": 3,
                    "effects": {"gunfire": {"on": False, "strength": 40}, "ping": {"strength": 12.5}, "rumble": {}}})
        got, word, named = S.load_named(self.path)
        self.assertEqual((word, got.unknown, got.buttons), ("ok", 2, ()))
        S.save(self.path, got, named)
        self.assertEqual(self.digest(), "708765387ccae050d94eac729e36160e91279dfbb2e2b0fa45013d2c7dd43f10")

    def test_R_P2_the_field_has_a_default(self):
        self.assertEqual(S.DEFAULTS.buttons, ())
        self.assertEqual(S.Settings(*S.DEFAULTS[:5]), S.DEFAULTS)
        self.assertEqual(S.Settings._fields[-1], "buttons")

    # --- a file with some ---------------------------------------------------------------------
    def test_R_P2_a_bad_entry_is_left_out_and_counted_and_the_file_stays_valid(self):
        self.write({"enabled": True, "master": 40,
                    "buttons": {"guns1": "base:3", "zzz": "base:1", "ping": "base:1,base:2", "laser": 7}})
        got, word = S.load(self.path)
        self.assertEqual((word, got.buttons, got.unknown), ("ok", (("guns1", (("base", 3),)),), 3))
        self.assertEqual((got.enabled, got.master), (True, 40.0))
        for given, unknown in (([], 1), (None, 1), ("base:3", 1), (0, 1), ({}, 0), ({"guns1": None}, 1),
                               ({"guns1": "auto", "GUNS2": "base:1", "guns2": ["base:1"]}, 3)):
            with self.subTest(given=given):
                self.write({"buttons": given, "volume": 3})
                got, word = S.load(self.path)
                self.assertEqual((word, got.enabled, got.buttons, got.unknown), ("ok", True, (), unknown + 1))

    def test_R_P2_a_role_of_one_button_takes_one_pair_the_others_eight(self):
        for role in S.BUTTON_ROLES:
            one = role in S.ONE_PAIR_ROLES
            for value, taken in (("none", True), ("base:3", True), ("base:3, BASE:3", True),
                                 ("base:1,js2:2", not one), (NINE[:-7], not one), (NINE, False)):
                with self.subTest(role=role, value=value):
                    got = S.from_obj({"buttons": {role: value}})
                    self.assertEqual((got.buttons, got.unknown),
                                     (((role, S.parse_buttons(value)),), 0) if taken else ((), 1))

    def test_R_P2_what_is_saved_loads_the_same(self):
        # Any order, case and spacing in the file: the roles' own order, and one spelling, once it is written.
        self.write({"buttons": {"ping": " NONE", "module": "js2:15, js2:14,js2:15", "guns1": "Base:3"}, "master": 40})
        got = S.load(self.path)[0]
        want = (("guns1", (("base", 3),)), ("module", (("js2", 15), ("js2", 14))), ("ping", ()))
        self.assertEqual((got.buttons, got.unknown), (want, 0))
        S.save(self.path, got)
        self.assertEqual(S.load(self.path), (got, "ok"))
        obj = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(list(obj), ["schema", "enabled", "master", "stream_port", "effects", "buttons"])
        self.assertEqual(list(obj["buttons"].items()),
                         [("guns1", "base:3"), ("module", "js2:15,js2:14"), ("ping", "none")])
        only_none = got._replace(buttons=(("ping", ()),))              # one role set to no button is still a setting
        S.save(self.path, only_none, False)
        self.assertEqual(S.load_named(self.path), (only_none._replace(master=100.0), "ok", False))

    def test_the_settings_in_force_and_an_invalid_file_keep_them(self):
        mine = S.from_obj({"buttons": {"guns1": "base:3"}})
        self.assertEqual(S.in_force(mine, False, "AB9"), mine._replace(master=50.0))
        self.path.write_text("{broken", encoding="utf-8")
        self.assertEqual(S.load(self.path, mine), (mine._replace(enabled=False), "invalid"))

    def test_R_P2_a_set_of_another_key_keeps_them(self):
        """The dashboard's settings page writes through `scffb.py set` alone (dashboard/scdash/ffb.py, `Writer`)."""
        self.write({"buttons": {"ping": "none", "guns1": "js2:14,base:3"}})
        for key, value in (("enabled", "false"), ("gunfire.on", "false"), ("ping.strength", "30"), ("master", "70")):
            with contextlib.redirect_stdout(io.StringIO()):
                code = service.cmd_set(SimpleNamespace(data=str(self.dir), key=key, value=value))
            obj = json.loads(self.path.read_text(encoding="utf-8"))
            self.assertEqual((code, obj["buttons"]), (service.EXIT_OK, {"guns1": "js2:14,base:3", "ping": "none"}), key)


if __name__ == "__main__":
    unittest.main()
