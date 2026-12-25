"""Plan T693 stage B3b-1: scdash/ffb.py alone (dashboard/STATE.md, "Force feedback").

The status reader (the 10 s rule, 5 s ahead, the one retry, the last good parse kept over one unlucky
read but never over a missing file or a whole file that breaks a rule), the settings reader held to
`scffb.settings.load` on a table of files, the block's rules and its word table (every row), a status's
numbers outside 0..100 read null, `status.ffb`'s words (`look_words`), the change's arguments (P2) and
the writer, run for real on temporary folders (`python ffb/scffb.py set`). This file is the only one in
the dashboard that imports code from `ffb/`. All data is invented; nothing here touches ffb/data/."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib  # noqa: F401 - the path to scdash
from scdash import config, ffb

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "ffb" / "scffb.py"
if str(ROOT / "ffb") not in sys.path:
    sys.path.insert(0, str(ROOT / "ffb"))
from scffb import settings as scffb_settings  # noqa: E402 - held to read_settings

WALL = 1_800_000_000.5


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def status(**kw):
    out = {"schema": 1, "version": "0.1.0", "written": iso(WALL - 1), "state": "active", "why": "", "dry": False,
           "switch": None, "knob": None, "muted": None, "cap": 75, "master": 90, "settings": "ok",
           "effects": {"gear": {"on": True, "strength": 70, "playing": False, "last": None},
                       "boost": {"on": False, "strength": 60, "playing": False, "last": None}}}
    out.update(kw)
    return out


class Folder(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def put(self, name, content):
        data = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
        (self.dir / name).write_bytes(data)


# ------------------------------------------------------------------------------- the word table

ROWS = [  # (state, why, dry, settings word) -> (known, word, kind, text): the brief's table, every row
    (("active", "", False, "ok"), (True, "Live", "live", "Effects play now.")),
    (("active", "", True, "ok"), (True, "Dry run", "dry", "Effects are worked out and none is sent to the base.")),
    (("ready", "not seated", False, "ok"), (True, "Not seated", "rest", "Plays once you sit in a ship's pilot or crew seat.")),
    (("ready", "not pilot", False, "ok"), (True, "Not pilot", "rest", "Plays only from a pilot or crew seat.")),
    (("ready", "not a spaceship", False, "ok"), (True, "Not a ship", "rest", "Plays only in a spaceship.")),
    (("ready", "game not in front", False, "ok"), (True, "Not in front", "rest", "Plays while the game's window is in front.")),
    (("ready", "no fresh data", False, "ok"), (True, "Stale data", "rest", "The game's readings have stopped.")),
    (("ready", "internal error", False, "ok"), (True, "Code error", "rest", "The service's own code failed. Nothing plays while that lasts.")),
    (("off", "settings", False, "ok"), (True, "Off", "rest", "Off by this switch.")),
    (("off", "settings", False, "default"), (True, "Off", "rest", "Off by this switch.")),
    (("off", "settings", False, "invalid"), (True, "Bad settings", "rest", "Off: the settings file could not be read.")),
    (("waiting", "stream", False, "ok"), (True, "No stream", "rest", "Waiting for the game's telemetry stream.")),
    (("waiting", "rig", False, "ok"), (True, "No rig", "rest", "Windows' game controllers could not be read.")),
    (("waiting", "sdk file", False, "ok"), (True, "No SDK", "rest", "MOZA's SDK file is missing.")),
    (("waiting", "cockpit", False, "ok"), (True, "No Cockpit", "rest", "Waiting for MOZA Cockpit's device service.")),
    (("waiting", "base", False, "ok"), (True, "No base", "rest", "Waiting for the AB6 base.")),
    (("waiting", "base mode", False, "ok"), (True, "Base mode", "rest", "The base's force feedback mode takes no effects from the service.")),
    (("fault", "sdk file changed", False, "ok"), (True, "SDK changed", "fault", "Stopped: MOZA's SDK file is not the pinned one.")),
    (("fault", "base faults", False, "ok"), (True, "Base faults", "fault", "Stopped after repeated faults of the base. Off, then On, starts it again.")),
    (("idle", "", False, "ok"), (True, "No game", "rest", "The game is not running.")),
    # dry true keeps any other state's row
    (("ready", "not seated", True, "ok"), (True, "Not seated", "rest", "Plays once you sit in a ship's pilot or crew seat.")),
    (("waiting", "base", True, "ok"), (True, "No base", "rest", "Waiting for the AB6 base.")),
]
UNKNOWN = (False, "?", "unknown", "The service's status is not known.")
NO_ROW = [("muted", "knob on 3"), ("muted", ""), ("off", "switch"), ("active", "x"), ("ready", ""), ("idle", "x"),
          ("ready", "Not seated"), ("waiting", None), ("ready", "a" * 60), ("fault", ["base faults"])]


class WordTable(unittest.TestCase):
    def test_every_row(self):
        for (state, why, dry, word), want in ROWS:
            with self.subTest(state=state, why=why, dry=dry, word=word):
                b = ffb.block(True, status(state=state, why=why, dry=dry), word, {} if word == "ok" else None)
                self.assertEqual((b["known"], b["word"], b["kind"], b["text"]), want)

    def test_a_pair_with_no_row_and_no_status_are_not_known(self):
        for state, why in NO_ROW:
            with self.subTest(state=state, why=why):
                b = ffb.block(True, status(state=state, why=why), "ok", {})
                self.assertEqual((b["known"], b["word"], b["kind"], b["text"]), UNKNOWN)
        for dry in (None, "true", 1):
            b = ffb.block(True, status(dry=dry), "ok", {})
            self.assertEqual(b["word"], "?", dry)
        b = ffb.block(True, None, "ok", {})
        self.assertEqual((b["known"], b["word"], b["kind"], b["text"]), UNKNOWN)


# ------------------------------------------------------------------------------- the status file

class ReadStatus(Folder):
    def look(self, wall=WALL, last=None, sleep=None):
        return ffb.status_look(self.dir, wall, last, sleep or (lambda s: None))

    def test_fresh(self):
        self.put("status.json", status())
        obj, word = self.look()
        self.assertEqual((obj["state"], word), ("active", "fresh"))
        self.assertEqual(ffb.read_status(self.dir, WALL)["state"], "active")

    def test_missing_and_each_unreadable_kind(self):
        self.assertEqual(self.look(), (None, "missing"))
        bad = [b"{not json", b"[]", b"\xff\xfe", json.dumps(status(schema="1")).encode(),
               json.dumps(status(schema=1.0)).encode(), json.dumps(status(schema=2)).encode(),
               json.dumps(status(schema=True)).encode(), json.dumps(status(state="sleeping")).encode(),
               json.dumps(status(state=None)).encode(), json.dumps(status(written="2026-12-13 18:00:00Z")).encode(),
               json.dumps(status(written=iso(WALL)[:-1])).encode(), json.dumps(status(written=17)).encode(),
               b"{" + b" " * (ffb.MAX_BYTES + 1) + b"}"]
        for data in bad:
            with self.subTest(data=data[:40]):
                self.put("status.json", data)
                self.assertEqual(self.look(), (None, "unreadable"))
        (self.dir / "status.json").unlink()
        (self.dir / "status.json").mkdir()
        self.assertEqual(self.look(), (None, "unreadable"), "not a regular file")

    def test_the_ten_second_rule_and_five_ahead(self):  # P7
        for age, want in ((9, "fresh"), (11, "stale"), (60, "stale"), (-4, "fresh"), (-6, "stale")):
            with self.subTest(age=age):
                self.put("status.json", status(written=iso(WALL - age)))
                self.assertEqual(self.look()[1], want)
                b = ffb.block(True, self.look()[0], "ok", {})
                self.assertEqual(b["word"], "Live" if want == "fresh" else "?")

    def test_one_failed_open_is_tried_again_after_50_ms(self):
        self.put("status.json", status())
        real, calls, slept = ffb.winutil.open_shared, [], []

        def flaky(path):
            calls.append(path)
            if len(calls) == 1:
                raise PermissionError(13, "held")
            return real(path)
        with mock.patch.object(ffb.winutil, "open_shared", flaky):
            obj, word = self.look(sleep=slept.append)
        self.assertEqual((word, slept, len(calls)), ("fresh", [0.05], 2))
        with mock.patch.object(ffb.winutil, "open_shared", side_effect=PermissionError(13, "held")):
            self.assertEqual(self.look(), (None, "unreadable"))

    def test_the_last_good_parse_covers_an_unlucky_read_never_a_missing_file(self):
        good = status()
        self.put("status.json", b"{half a fi")
        self.assertIs(self.look(last=good)[0], good, "kept while its own written is within 10 s")
        self.assertEqual(self.look(wall=WALL + 10, last=good), (None, "unreadable"), "11 s old: not kept")
        (self.dir / "status.json").unlink()
        self.assertEqual(self.look(last=good), (None, "missing"), "the file gone after a Live: not known (P7)")

    def test_only_a_failed_read_is_covered_never_a_whole_file_that_breaks_a_rule(self):  # review T738, F-A
        good = status()
        for data in (b"{half a fi", b"", b"\xff\xfe", b'{"schema": 1, "state": "act'):
            with self.subTest(torn=data):
                self.put("status.json", data)
                self.assertIs(self.look(last=good)[0], good, "bytes that are not JSON (a torn read): covered")
        with mock.patch.object(ffb.winutil, "open_shared", side_effect=PermissionError(13, "held")):
            self.assertIs(self.look(last=good)[0], good, "an open that fails twice: covered")
        broken = [b"[]", b"null", b'"x"', b"17", b"[" * 5000 + b"]" * 5000,
                  json.dumps(status(state="paused")).encode(), json.dumps(status(state=None)).encode(),
                  json.dumps(status(schema=2)).encode(), json.dumps(status(schema="1")).encode(),
                  json.dumps(status(schema=True)).encode(), json.dumps(status(written="2026-12-13 18:00:00Z")).encode(),
                  json.dumps(status(written=17)).encode(), b"{" + b" " * (ffb.MAX_BYTES + 1) + b"}"]
        for data in broken:
            with self.subTest(broken=data[:40]):
                self.put("status.json", data)
                self.assertEqual(self.look(last=good), (None, "unreadable"), "whole, and not a status: at once")
        self.put("status.json", status())
        with mock.patch.object(ffb, "_read_upto", return_value=b" " * (ffb.MAX_BYTES + 1)):
            self.assertEqual(self.look(last=good), (None, "unreadable"), "grown past 64 KB after the stat")
        (self.dir / "status.json").unlink()
        (self.dir / "status.json").mkdir()
        self.assertEqual(self.look(last=good), (None, "unreadable"), "not a regular file")


# ----------------------------------------------------------------------------- the settings file

SETTINGS_TABLE = [b"{not json", b"[]", b'"x"', b"null", b'{"schema": 2}', b'{"schema": true}', b'{"schema": "1"}',
                  b'{"schema": 1.0}', b'{"schema": null}', b"{}", b"\xef\xbb\xbf{}", b"\xff{}", b"[" * 5000 + b"]" * 5000,
                  b'{"enabled": 1}', b'{"enabled": "true"}', b'{"enabled": null}', b'{"enabled": false}',
                  b'{"enabled": true, "master": 250}', b'{"master": "80"}', b'{"master": NaN}', b'{"master": -5}',
                  b'{"master": 80.5}', b'{"master": true}', b'{"master": Infinity}',
                  b'{"effects": {"boost": {"on": 1, "strength": 250}}}',
                  b'{"effects": {"boost": {"on": false, "strength": "80"}, "gear": {"strength": NaN}}}',
                  b'{"effects": {"boost": 5, "gear": {"on": true}}}', b'{"effects": []}',
                  b'{"effects": {"vtol": {"on": "yes", "strength": 30}, "zzz": {"on": true}}}',
                  b'{"stream_port": 99999, "other": 1}', b"{" + b" " * (64 * 1024) + b"}"]


class ReadSettings(Folder):
    def test_held_to_scffb_settings_load(self):
        names = getattr(scffb_settings, "NAMES", None) or [n for n, _ in scffb_settings.DEFAULTS.effects]
        self.assertEqual(ffb.read_settings(self.dir), ("default", None))
        self.assertEqual(scffb_settings.load(self.dir / "settings.json")[1], "default")
        for data in SETTINGS_TABLE:
            with self.subTest(data=data[:50]):
                self.put("settings.json", data)
                theirs, their_word = scffb_settings.load(self.dir / "settings.json")
                word, obj = ffb.read_settings(self.dir)
                self.assertEqual(word, their_word)
                if word != "ok":
                    self.assertIsNone(obj)
                    continue
                raw = json.loads(data.decode("utf-8"))
                if "enabled" in raw:
                    self.assertIs(obj["enabled"], theirs.enabled)
                if "master" in obj:
                    self.assertEqual(obj["master"], theirs.master)
                for name, mine in obj["effects"].items():
                    if name in names:
                        if "on" in mine:
                            self.assertIs(mine["on"], theirs.effect(name).on)
                        if "strength" in mine:
                            self.assertEqual(mine["strength"], theirs.effect(name).strength)
        (self.dir / "settings.json").unlink()
        (self.dir / "settings.json").mkdir()
        self.assertEqual(ffb.read_settings(self.dir)[0], scffb_settings.load(self.dir / "settings.json")[1])

    def test_only_what_the_file_names(self):
        self.put("settings.json", {"master": "80", "effects": {"boost": {"on": 1, "strength": 250}, "gear": {"strength": "x"}}})
        self.assertEqual(ffb.read_settings(self.dir),
                         ("ok", {"effects": {"boost": {"on": False, "strength": 100}, "gear": {}}}))

    def test_the_pinned_defaults_are_scffbs(self):
        self.assertIs(ffb.DEFAULT_ENABLED, scffb_settings.DEFAULTS.enabled)
        self.assertEqual(ffb.DEFAULT_MASTER, scffb_settings.DEFAULTS.master)


# ------------------------------------------------------------------------------------- the block

def names(b):
    return [e["name"] for e in b["effects"]]


class Block(unittest.TestCase):
    def test_not_installed_is_none(self):
        self.assertIsNone(ffb.block(False, status(), "ok", {}))

    def test_enabled_comes_from_the_file_alone(self):
        cases = [("ok", {"enabled": False}, False), ("ok", {"enabled": True}, True), ("ok", {"effects": {}}, True),
                 ("default", None, True), ("invalid", None, None)]
        for word, named, want in cases:
            for st in (status(), status(state="off", why="settings"), None):
                with self.subTest(word=word, named=named, st=st is not None):
                    b = ffb.block(True, st, word, named)
                    self.assertIs(b["enabled"], want)
                    self.assertEqual(b["settings"], word)

    def test_master(self):
        self.assertEqual(ffb.block(True, status(master=50), "ok", {"master": 80})["master"], 80)
        self.assertEqual(ffb.block(True, status(master=50), "ok", {})["master"], 50)
        self.assertEqual(ffb.block(True, None, "ok", {})["master"], 100)
        self.assertEqual(ffb.block(True, status(master=float("nan")), "default", None)["master"], 100)
        self.assertEqual(ffb.block(True, status(master=50), "invalid", None)["master"], 50)
        self.assertIsNone(ffb.block(True, None, "invalid", None)["master"])

    def test_a_statuss_number_outside_0_to_100_is_null_never_clamped(self):  # review T738, M27
        for value in (150, 100.5, -5, -0.5, 10 ** 400, float("inf"), float("-inf"), float("nan"), True, "70", None):
            with self.subTest(strength=value):
                effs = {"gear": {"on": True, "strength": value}}
                self.assertIsNone(ffb.block(True, status(effects=effs), "ok", {})["effects"][0]["strength"])
                self.assertIsNone(ffb.block(True, status(effects=effs), "invalid", None)["effects"][0]["strength"])
                named = {"effects": {"gear": {"strength": 40}}}
                self.assertEqual(ffb.block(True, status(effects=effs), "ok", named)["effects"][0]["strength"], 40)
        for value, want in ((0, 0), (100, 100), (0.5, 0.5), (70.0, 70)):
            with self.subTest(strength=value):
                effs = {"gear": {"on": True, "strength": value}}
                got = ffb.block(True, status(effects=effs), "ok", {})["effects"][0]["strength"]
                self.assertEqual((got, type(got)), (want, type(want)))
        for value in (150, 100.5, -5, 10 ** 400):
            with self.subTest(master=value):
                self.assertEqual(ffb.block(True, status(master=value), "ok", {})["master"], 100, "the default")
                self.assertIsNone(ffb.block(True, status(master=value), "invalid", None)["master"])

    def test_cap(self):
        for cap, want in ((75, 75), (7.6, 7.6), (75.0, 75), (100, 100), (500, None), (0, None), (-1, None),
                          (float("nan"), None), (float("inf"), None), (True, None), ("75", None), (None, None)):
            with self.subTest(cap=cap):
                self.assertEqual(ffb.block(True, status(cap=cap), "ok", {})["cap"], want)
        self.assertIsNone(ffb.block(True, None, "ok", {})["cap"])

    def test_effects_in_the_statuss_order_the_files_values_winning(self):
        named = {"effects": {"boost": {"on": True}, "gear": {"strength": 10}}}
        b = ffb.block(True, status(), "ok", named)
        self.assertEqual(b["effects"], [
            {"name": "gear", "label": "Gear", "text": "A thunk as the gear moves", "on": True, "strength": 10},
            {"name": "boost", "label": "Boost", "text": "A rumble while you boost", "on": True, "strength": 60}])
        b = ffb.block(True, status(), "ok", {})
        self.assertEqual([(e["on"], e["strength"]) for e in b["effects"]], [(True, 70), (False, 60)])

    def test_the_effect_list_is_whatever_the_status_lists(self):
        many = {"e%02d" % i: {"on": True, "strength": i} for i in range(20)}
        self.assertEqual(names(ffb.block(True, status(effects=many), "ok", {})), sorted(many))
        self.assertEqual(ffb.block(True, status(effects={}), "ok", {})["effects"], [])
        self.assertEqual(ffb.block(True, status(effects=[1]), "ok", {})["effects"], [])
        lots = {"e%02d" % i: {"on": True, "strength": 1} for i in range(ffb.MAX_EFFECTS + 8)}
        self.assertEqual(len(ffb.block(True, status(effects=lots), "ok", {})["effects"]), ffb.MAX_EFFECTS)

    def test_with_no_fresh_status_the_files_complete_entries(self):
        named = {"effects": {"vtol": {"on": False, "strength": 30}, "gear": {"on": True}, "boost": {"on": True, "strength": 5}}}
        b = ffb.block(True, None, "ok", named)
        self.assertEqual([(e["name"], e["on"], e["strength"]) for e in b["effects"]], [("vtol", False, 30), ("boost", True, 5)])
        self.assertEqual(ffb.block(True, None, "default", None)["effects"], [])
        self.assertEqual(ffb.block(True, None, "invalid", None)["effects"], [])

    def test_an_invalid_file_gives_the_statuss_values(self):
        b = ffb.block(True, status(), "invalid", {"effects": {"gear": {"on": False, "strength": 1}}})
        self.assertEqual([(e["on"], e["strength"]) for e in b["effects"]], [(True, 70), (False, 60)])

    def test_labels_and_texts(self):
        effs = {"boost": {"on": True, "strength": 1, "label": "Kick", "text": "A kick (short), 10%/s - o'clock."},
                "gear": {"on": True, "strength": 1, "label": "<b>Gear</b>", "text": "x" * 61},
                "hull_groan": {"on": True, "strength": 1},
                "vtol": {"on": True, "strength": 1, "label": "x" * 25, "text": ""},
                "thrust": {"on": True, "strength": 1, "label": "", "text": 5}}
        got = [(e["label"], e["text"]) for e in ffb.block(True, status(effects=effs), "ok", {})["effects"]]
        self.assertEqual(got, [("Kick", "A kick (short), 10%/s - o'clock."), ("Gear", "A thunk as the gear moves"),
                               ("Hull groan", ""), ("VTOL", ""), ("Thrust", "A fine buzz that grows as you pull G")])

    def test_p6_nothing_of_either_file_but_through_the_rules(self):
        effs = {"__proto__": {"on": True, "strength": 1}, "a" * 40: {"on": True, "strength": 1},
                "Boost": {"on": True, "strength": 1}, "boost": {"on": "yes", "strength": float("nan"), "label": "<script>"},
                "gear": 7}
        b = ffb.block(True, status(why="a" * 60, cap=500, master=float("nan"), effects=effs), "ok", {})
        self.assertEqual((b["word"], b["cap"], b["master"]), ("?", None, 100))
        self.assertEqual(b["effects"], [
            {"name": "boost", "label": "Boost", "text": "A rumble while you boost", "on": None, "strength": None},
            {"name": "gear", "label": "Gear", "text": "A thunk as the gear moves", "on": None, "strength": None}])
        json.dumps(b, allow_nan=False)
        self.assertEqual(set(b), {"known", "word", "kind", "text", "enabled", "settings", "master", "cap", "effects"})


# ------------------------------------------------------------------------------------ status.ffb

class LookWords(unittest.TestCase):  # review T738, M36
    def test_state_and_why_only_when_they_are_words_the_service_writes(self):
        self.assertEqual(ffb.look_words(False, status(), "fresh", "ok"),
                         {"installed": False, "status": None, "state": None, "why": None, "settings": None})
        self.assertEqual(ffb.look_words(True, status(state="ready", why="not seated"), "fresh", "ok"),
                         {"installed": True, "status": "fresh", "state": "ready", "why": "not seated", "settings": "ok"})
        for why in ("", "a" * 32, "sdk file changed"):
            with self.subTest(why=why):
                self.assertEqual(ffb.look_words(True, status(why=why), "fresh", "ok")["why"], why)
        for why in ("a" * 33, "Not seated", "<b>x</b>", "not-seated", "base\nfaults", "x\u00e9", 5, None, ["base"],
                    {"base": 1}):
            with self.subTest(why=why):
                self.assertIsNone(ffb.look_words(True, status(why=why), "fresh", "ok")["why"])
        for state in ("paused", "Active", 1, None, ["idle"]):
            with self.subTest(state=state):
                self.assertIsNone(ffb.look_words(True, status(state=state), "fresh", "ok")["state"])
        self.assertEqual(ffb.look_words(True, None, "missing", "default"),
                         {"installed": True, "status": "missing", "state": None, "why": None, "settings": "default"})


# ------------------------------------------------------------------------------------ the change

class ParseChange(unittest.TestCase):
    def test_the_table(self):
        self.assertEqual(ffb.parse_change("enabled", "on"), (None, "enabled", "true"))
        self.assertEqual(ffb.parse_change("enabled", "off"), (None, "enabled", "false"))
        self.assertEqual(ffb.parse_change("master", 0), (None, "master", "0"))
        self.assertEqual(ffb.parse_change("master", 100), (None, "master", "100"))
        self.assertEqual(ffb.parse_change("hull_groan.on", "off"), ("hull_groan", "hull_groan.on", "false"))
        self.assertEqual(ffb.parse_change("boost.strength", 70), ("boost", "boost.strength", "70"))

    def test_p2_every_other_key_and_value(self):
        for key, value in [("stream_port", 1), ("cap", 50), ("schema", 1), ("--data", "x"), ("../x.on", "on"),
                           ("Boost.on", "on"), ("boost.on ", "on"), (" boost.on", "on"), ("boost.on\n", "on"),
                           ("boost.off", "on"), ("boost.on.on", "on"), ("-x.on", "on"), ("a" * 33 + ".on", "on"),
                           ("master", 101), ("master", -1), ("master", 80.5), ("master", 80.0), ("master", True),
                           ("master", "80"), ("master", None), ("enabled", True), ("enabled", "true"),
                           ("enabled", "ON"), ("enabled", 1), ("boost.on", ["on"]), ("boost.strength", "-1"),
                           (None, "on"), (["enabled"], "on"), ("", "on")]:
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    ffb.parse_change(key, value)


class Writing(unittest.TestCase):
    """The writer, run for real on a temporary folder (needs ffb/scffb/ to import: E1's state)."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.w = ffb.Writer(SCRIPT, self.dir)

    def held(self):
        return json.loads((self.dir / "settings.json").read_text(encoding="utf-8"))

    def test_ok_refused_invalid(self):
        self.assertEqual(self.w.set("enabled", "false"), "ok")
        self.assertIs(self.held()["enabled"], False)
        self.assertEqual(self.w.set("boost.strength", "40"), "ok")
        self.assertEqual(self.held()["effects"]["boost"]["strength"], 40)
        self.assertEqual(self.w.set("hull_groan_zz.on", "true"), "refused")
        (self.dir / "settings.json").write_bytes(b"{not json")
        self.assertEqual(self.w.set("enabled", "true"), "invalid")
        self.assertEqual((self.dir / "settings.json").read_bytes(), b"{not json")

    def test_the_command_and_its_streams(self):
        with mock.patch.object(ffb.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertEqual(self.w.set("master", "80"), "ok")
        args, kw = run.call_args
        self.assertEqual(args[0], [sys.executable, str(SCRIPT), "set", "--data", str(self.dir), "master", "80"])
        self.assertEqual(kw["cwd"], str(config.REPO_ROOT))
        self.assertEqual((kw["stdin"], kw["stdout"], kw["stderr"]), (subprocess.DEVNULL,) * 3)
        self.assertEqual(kw["timeout"], ffb.SET_TIMEOUT_SECONDS)
        self.assertEqual(kw["creationflags"], getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for code, want in ((1, "invalid"), (2, "refused"), (3, "failed"), (-1, "failed")):
            with mock.patch.object(ffb.subprocess, "run", return_value=subprocess.CompletedProcess([], code)):
                self.assertEqual(self.w.set("master", "80"), want)
        for exc in (OSError("no"), subprocess.TimeoutExpired("x", 3), ValueError("x")):
            with mock.patch.object(ffb.subprocess, "run", side_effect=exc):
                self.assertEqual(self.w.set("master", "80"), "failed")

    def test_a_time_out_is_failed(self):
        slow = self.dir / "slow.py"
        slow.write_text("import time\ntime.sleep(10)\n", encoding="utf-8")
        w = ffb.Writer(slow, self.dir, timeout=0.5)
        began = time.monotonic()
        self.assertEqual(w.set("master", "80"), "failed")
        self.assertLess(time.monotonic() - began, 5)

    def test_no_argument_beginning_with_a_dash_is_run(self):
        for key, value in (("--data", "x"), ("master", "-1"), ("", "1"), ("master", "")):
            self.assertEqual(self.w.set(key, value), "refused")
        self.assertEqual(self.w.runs, 0)


# ------------------------------------------------------------------- why there is no stream (T981 A5)

OLD_STREAM = (True, "No stream", "rest", "Waiting for the game's telemetry stream.")


class EffectWords(unittest.TestCase):
    def test_every_effect_of_the_service_has_a_line_the_page_can_show(self):
        """The window named 26 of the 33 and said nothing of them until Dec 25."""
        import re
        src = (scdash_testlib.DASHBOARD.parent / "ffb" / "scffb" / "effects.py").read_text(encoding="utf-8")
        listed = re.findall(r'"([a-z_]+)"', re.search(r"^EFFECTS = \((.*?)\)\n", src, re.S | re.M).group(1))
        self.assertGreater(len(listed), 30)
        self.assertEqual(set(ffb.EFFECT_WORDS), set(listed))
        for name, (label, text) in ffb.EFFECT_WORDS.items():
            with self.subTest(name):
                self.assertEqual(ffb._own_words(label, 24, 1), label)
                self.assertEqual(ffb._own_words(text, 60, 1), text)


class StreamWhy(unittest.TestCase):
    """Plan T981 stage A5: `waiting` / `stream` worded by the status's `sources.stream_why`."""

    def words(self, **kw):
        b = ffb.block(True, status(state="waiting", why="stream", **kw), "ok", {})
        return (b["known"], b["word"], b["kind"], b["text"])

    def test_the_two_words_have_their_sentences(self):
        self.assertEqual(self.words(sources={"stream": False, "stream_why": "refused"}),
                         (True, "No stream", "rest", "The game refused the telemetry passphrase."))
        self.assertEqual(self.words(sources={"stream": False, "stream_why": "off in game"}),
                         (True, "No stream", "rest", "Game Telemetry is off in the game's options."))

    def test_null_a_missing_key_and_an_older_status_read_as_today(self):
        self.assertEqual(self.words(sources={"stream": False, "stream_why": None}), OLD_STREAM)
        self.assertEqual(self.words(sources={"stream": False}), OLD_STREAM)       # an older service
        self.assertEqual(self.words(), OLD_STREAM)                                # no sources at all
        for sources in (None, [], "refused", 5, ["refused"]):
            with self.subTest(sources=sources):
                self.assertEqual(self.words(sources=sources), OLD_STREAM)

    def test_an_unknown_value_reads_as_null(self):
        for value in ("Refused", "refused ", "slow down", "waiting", "no-schema", "", 1, True, ["refused"],
                      {"state": "refused"}):
            with self.subTest(value=value):
                self.assertEqual(self.words(sources={"stream_why": value}), OLD_STREAM)
                self.assertIsNone(ffb.stream_why(status(sources={"stream_why": value})))

    def test_only_waiting_stream_takes_the_word(self):
        for state, why in (("waiting", "rig"), ("ready", "no fresh data"), ("idle", ""), ("active", "")):
            with self.subTest(state=state, why=why):
                plain = ffb.block(True, status(state=state, why=why), "ok", {})
                worded = ffb.block(True, status(state=state, why=why, sources={"stream_why": "refused"}),
                                   "ok", {})
                self.assertEqual(plain, worded)

    def test_no_new_sentence_is_longer_than_the_tables_longest(self):
        old = [row[2] for row in ffb.ROWS.values()] + [row[2] for row in
                                                       (ffb.NOT_KNOWN, ffb.LIVE, ffb.DRY, ffb.OFF,
                                                        ffb.BAD_SETTINGS)]
        longest = max(len(t) for t in old)
        self.assertEqual(longest, 73)          # "Stopped after repeated faults of the base. ..." today
        for text in ffb.STREAM_WHY_TEXTS.values():
            with self.subTest(text=text):
                self.assertLessEqual(len(text), longest)
                self.assertTrue(ffb.WORDS_RE.fullmatch(text))
        self.assertEqual(set(ffb.STREAM_WHY_TEXTS), {"refused", "off in game", "no bridge", "no game folder"})


if __name__ == "__main__":
    unittest.main()
