"""T207: the expected joysticks as a setting (`joysticks.expected` in config.json; dashboard/STATE.md,
"`preflight`", and config.example.json). The default is what the dashboard did with the constant,
pinned byte for byte; a list of other devices passes with them and fails red without one, in its
own words; an empty list turns the check off (no failure, no alert, the quiet word); a value that
cannot be used falls back to the default with one note; and `timeline` takes the list from
config.json. No test reads dashboard/data/: every config.json here is a temporary folder's."""
import contextlib
import hashlib
import importlib.util
import io
import json
import time
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
import test_wiring as W                    # its helpers only: its classes are not this module's names
from scdash import board, config, pipeline, timeline
from scdash.service import Service
from scdash.state import JOY_OFF_TEXT, State, match_joysticks

NAMES = timeline.load_names()
PACIFIC = timezone(timedelta(hours=-8), "PST")
MOZA = [dict(w) for w in config.EXPECTED_JOYSTICKS]

# Invented devices (no real product of anyone's): a stick, a throttle, pedals, and a keyboard that
# shows up as a game controller, as some do.
STICK = ("Example Flight Stick", "0A1B2C3D-0000-0000-0000-504944564944")
THROTTLE = ("Example Throttle Quadrant", "1F2E3D4C-0000-0000-0000-504944564944")
PEDALS = ("Example Rudder Pedals", "5A6B7C8D-0000-0000-0000-504944564944")
KEYBOARD = ("Example Gaming Keyboard", "77778888-0000-0000-0000-504944564944")
LIST = [{"label": "Stick", "name": "Example Flight Stick", "guid_prefix": None},
        {"label": "Throttle", "name": "Another Name Entirely", "guid_prefix": "1F2E3D4C"}]   # by GUID alone

HEAD = ('<2026-11-27T20:57:28.386Z> BackupNameAttachment=" Build(13220821) 27 Nov 26 (12 57 20)"  -- used by backup system\n'
        '<2026-11-27T20:57:28.386Z> FileVersion: 4.10.201.48085\n')
MENU = '<2026-11-27T20:57:52.000Z> [CSessionManager::RequestFrontEnd] Started - RequestFrontEndReason="ProcessBootRequest"!\n'


def log_with(devices):
    """A session log listing `devices` [(name, guid)] as joystick0, 1, ..., then the main menu."""
    lines = [HEAD] + ["<2026-11-27T20:57:37.%03dZ> - Connected joystick%d: %s  {%s}\n" % (700 + i, i, name, guid)
                      for i, (name, guid) in enumerate(devices)]
    return ("".join(lines) + MENU).encode("utf-8")


def read_log(test, data, joysticks=None):
    with lib.TempDir() as d:
        path = d / "Game.log"
        path.write_bytes(data)
        return pipeline.read_whole(path, NAMES, joysticks=joysticks).state


def payload(st, view=None):
    """board.build at the state's last event (and a second), the game running; with `view`, that view
    picked by hand, so its model is built whatever the rules choose."""
    now = st.session["last_t"] + 1
    user = {"view": board.pick(st, None, view, now=now)} if view else {}
    return board.build(st, None, user, now, game_running=True, tz=PACIFIC)


def texts(obj):
    """Every text in a payload part, joined: to look for a word that must not be there."""
    return json.dumps(obj, ensure_ascii=False)


def preflight_parts(st):
    """What the check shows: the state's block, the strip's state word and tone, the Preflight alerts
    and the Preflight view's model. Only parts the reference tables do not word (a place or a ship
    in the strip would move the pin at the next table regeneration)."""
    auto = payload(st)
    model = payload(st, "preflight")["model"]
    return {"preflight": st.preflight, "strip": [auto["strip"]["state"], auto["strip"]["tone"]],
            # Plan DX §5.1: without the alert's `key` (a digest the page never shows), so the pins
            # below, made before it, still hold for everything shown.
            "alerts": [{k: v for k, v in a.items() if k != "key"} for a in auto["alerts"]
                       if a["kind"] == "Preflight failed"], "model": model}


def sample_moments(name, joysticks=None):
    """The preflight parts of a sample log before its quit (the game still at the menu or in the
    world) and at its end."""
    r = pipeline.read_whole(lib.sample_path(name), NAMES, joysticks=joysticks)
    st = State(NAMES, joysticks=joysticks)
    for ev in r.events:
        if ev.kind == "quit":
            break
        st.apply(ev)
    return [preflight_parts(st), preflight_parts(r.state)]


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


SAMPLES = sorted(p.name for p in lib.SAMPLES.glob("*.log"))

# The preflight parts of every sample, computed with the code before T207 (an export of 97d7d97's
# dashboard/, where the list was the constant config.EXPECTED_JOYSTICKS) by the same function as
# above: digests only, so that no device name of the samples is written here again. A sample added
# later is not pinned (the test says so); a change of these is a change of what the user sees.
PINNED = {
    "body_nearby.log": "88584df98c5c7d12",
    "built_bounty.log": "7dd502649ad9bdcd",
    "built_failed.log": "7dd502649ad9bdcd",
    "built_hauling.log": "7dd502649ad9bdcd",
    "built_law.log": "7dd502649ad9bdcd",
    "built_onfoot.log": "7dd502649ad9bdcd",
    "built_unknown.log": "7dd502649ad9bdcd",
    "carried_ship.log": "eab92b399ba5f021",
    "courier.log": "32e8ccc1376b5e54",
    "markers.log": "37b188d13294bbee",
    "menu_return.log": "32e8ccc1376b5e54",
    "preflight_fail.log": "7218de9567697c36",
    "preflight_no_mtq.log": "bdb9470eaae79cc8",
    "preflight_reordered.log": "88584df98c5c7d12",
    "records.log": "27e209ff08026dd7",
    "run_a.log": "32e8ccc1376b5e54",
    "ship_death.log": "88584df98c5c7d12",
}


class TheDefaultChangesNothing(unittest.TestCase):
    def test_every_sample_shows_what_it_showed_before(self):
        unpinned = [n for n in SAMPLES if n not in PINNED]
        self.assertLessEqual(len(unpinned), len(SAMPLES) - 15, "most samples are pinned: %s" % unpinned)
        for name in SAMPLES:
            if name in PINNED:
                self.assertEqual(digest(sample_moments(name)), PINNED[name], name)

    def test_the_settings_default_the_moza_pair_and_an_explicit_one_are_the_same(self):
        written = json.loads(json.dumps(MOZA))
        for w in written:
            w["guid_prefix"] = w["guid_prefix"].lower()           # read in any case, kept upper
            w["label"] = " %s " % w["label"]                     # outer spaces taken off
        with lib.TempDir() as d:
            s, notes = config.load_settings(d)
            self.assertEqual((s["joysticks"]["expected"], notes), (MOZA, []))
            (d / "config.json").write_text(json.dumps({"joysticks": {"expected": written}}), encoding="utf-8")
            s2, notes = config.load_settings(d)
            self.assertEqual((s2["joysticks"]["expected"], notes), (MOZA, []))
        for name in ("preflight_fail.log", "preflight_no_mtq.log", "preflight_reordered.log", "run_a.log"):
            want = sample_moments(name)
            self.assertEqual(sample_moments(name, s["joysticks"]["expected"]), want, name)
            self.assertEqual(sample_moments(name, s2["joysticks"]["expected"]), want, name)

    def test_the_state_block_keeps_its_four_keys(self):
        for name in ("preflight_fail.log", "run_a.log"):
            st = pipeline.read_whole(lib.sample_path(name), NAMES).state
            self.assertEqual(set(st.preflight), {"ok", "text", "order", "missing"}, name)
            self.assertEqual(set(st.to_dict()["preflight"]), {"ok", "text", "order", "missing"}, name)
        self.assertEqual(State(NAMES).preflight, {"ok": None, "text": "no joysticks logged yet", "order": None,
                                                  "missing": []})

    def test_the_moza_words(self):
        """The words the pins stand for, the ones that name no device of the samples."""
        st = pipeline.read_whole(lib.sample_path("run_a.log"), NAMES).state
        self.assertEqual(st.preflight["text"], "AB6 is joystick 1 and MTQ joystick 2, as usual")
        st = State(NAMES)
        for ev in pipeline.read_whole(lib.sample_path("preflight_no_mtq.log"), NAMES).events:
            if ev.kind == "quit":
                break
            st.apply(ev)
        a = [a for a in payload(st)["alerts"] if a["kind"] == "Preflight failed"][0]
        self.assertEqual((a["title"], a["do"]), ("Throttle not detected", "Quit the game. Check the MTQ throttle's cable; "
                                                 "when MOZA Cockpit shows it, start the game again"))


class AListOfOtherDevices(unittest.TestCase):
    def test_it_passes_with_its_devices(self):
        st = read_log(self, log_with([STICK, THROTTLE, KEYBOARD]), LIST)
        self.assertEqual(st.preflight, {"ok": True, "text": "Stick is joystick 1 and Throttle joystick 2, as usual",
                                        "order": "usual", "missing": []})
        p = payload(st)
        self.assertEqual(p["view"]["name"], "preflight")
        self.assertEqual((p["strip"]["state"], p["strip"]["tone"]), ("Main menu", "live"))
        self.assertFalse([a for a in p["alerts"] if a["level"] == "bad"])
        m = p["model"]
        self.assertEqual((m["verdict"], m["kicker"], m["title"], m["why"], m["do"]),
                         ("pass", "Preflight passed", "Both devices connected", None, None))
        self.assertNotIn("setting", m, "a list that was taken says nothing of the setting")
        self.assertEqual([(d["slot"], d["role"], d["mark"]) for d in m["devices"]],
                         [("Joystick 1", "Stick", "ok"), ("Joystick 2", "Throttle", "ok"),
                          ("Joystick 3", "keyboard", "info")])

    def test_it_fails_red_without_one(self):
        st = read_log(self, log_with([STICK, KEYBOARD]), LIST)
        self.assertEqual(st.preflight, {"ok": False, "text": "Throttle not connected; joystick 1 is Example Flight Stick",
                                        "order": "differs", "missing": ["Another Name Entirely"]})
        p = payload(st)
        self.assertEqual((p["view"]["name"], p["strip"]["state"], p["strip"]["tone"]), ("preflight", "Preflight failed", "bad"))
        a = [a for a in p["alerts"] if a["kind"] == "Preflight failed"]
        self.assertEqual(len(a), 1)
        why = "The game did not list Throttle, so the bindings on that device do nothing."
        self.assertEqual((a[0]["level"], a[0]["title"], a[0]["text"], a[0]["do"]),
                         ("bad", "Throttle not detected", why, "Quit the game. Connect Throttle, then start the game again"))
        m = p["model"]
        self.assertEqual((m["verdict"], m["title"], m["why"], m["do"]),
                         ("fail", "Throttle not detected", why, "Quit the game. Connect Throttle, then start the game again"))
        self.assertEqual(m["devices"][-1], {"slot": "Not found", "name": "Another Name Entirely", "role": "Throttle",
                                            "mark": "bad", "mark_text": "Missing"})
        for word in ("MOZA", "AB6", "MTQ", "stick base", "Stick base"):
            self.assertNotIn(word, texts([p["alerts"], m]), word)

    def test_two_missing_are_named_together(self):
        st = read_log(self, log_with([KEYBOARD]), LIST)
        self.assertEqual(st.preflight["text"], "Stick and Throttle not connected; joystick 1 is Example Gaming Keyboard")
        a = [a for a in payload(st)["alerts"] if a["kind"] == "Preflight failed"][0]
        self.assertEqual((a["title"], a["text"], a["do"]),
                         ("2 devices not detected",
                          "The game did not list 2 of your devices, so the bindings on them do nothing.",
                          "Quit the game. Connect the devices marked Missing on the Preflight view, then start the game again"))
        m = payload(st, "preflight")["model"]
        self.assertEqual([(d["name"], d["role"], d["mark"]) for d in m["devices"] if d["slot"] == "Not found"],
                         [("Example Flight Stick", "Stick", "bad"), ("Another Name Entirely", "Throttle", "bad")])

    def test_many_long_labels_stay_out_of_the_head(self):
        """Review T210 S1: the labels of several missing devices outgrew the title's and the Do-this
        box's clamps, so two or more are counted; the rows name each one."""
        names = ["Example Device Number %d" % i for i in range(8)]
        wants = [{"label": "L%d" % i + "x" * 21, "name": n, "guid_prefix": None} for i, n in enumerate(names)]
        st = read_log(self, log_with([KEYBOARD]), wants)
        a = [a for a in payload(st)["alerts"] if a["kind"] == "Preflight failed"][0]
        m = payload(st, "preflight")["model"]
        self.assertEqual((m["title"], a["title"]), ("8 devices not detected", "8 devices not detected"))
        for text in (m["title"], m["why"], m["do"], a["text"], a["do"]):
            self.assertNotIn("xxx", text)
            self.assertLess(len(text), 110, text)
        self.assertEqual(sum(1 for d in m["devices"] if d["slot"] == "Not found"), 8)

    def test_two_missing_with_one_name_read_each_label(self):
        """Review T210 S3 (its M4): two missing entries of one name take a label each, not the first's
        twice."""
        pair = [{"label": "Left", "name": STICK[0], "guid_prefix": None},
                {"label": "Right", "name": STICK[0], "guid_prefix": None}]
        st = read_log(self, log_with([KEYBOARD]), pair)
        m = payload(st, "preflight")["model"]
        self.assertEqual([d["role"] for d in m["devices"] if d["slot"] == "Not found"], ["Left", "Right"])

    def test_the_moza_rig_fails_against_another_list(self):
        """The setting is what is checked: the samples' MOZA devices are not this list's."""
        st = pipeline.read_whole(lib.sample_path("run_a.log"), NAMES, joysticks=LIST).state
        self.assertIs(st.preflight["ok"], False)
        self.assertEqual(st.preflight["missing"], ["Example Flight Stick", "Another Name Entirely"])

    def test_another_order_is_a_pass_with_the_note(self):
        st = read_log(self, log_with([KEYBOARD, THROTTLE, STICK]), LIST)
        self.assertEqual(st.preflight, {"ok": True, "order": "differs", "missing": [],
                                        "text": "Stick and Throttle both connected; listed in a different order than "
                                                "usual (Stick is joystick 3, Throttle is joystick 2)"})
        m = payload(st)["model"]
        self.assertEqual(m["verdict"], "pass")
        # review T210 S2: "this has worked" was seen on the user's rig only
        self.assertEqual(m["note"], "Listed in a different order than in your joysticks list.")
        self.assertNotIn("worked", texts([st.preflight, m]))

    def test_three_devices_and_one(self):
        three = LIST + [{"label": "Pedals", "name": PEDALS[0], "guid_prefix": None}]
        st = read_log(self, log_with([STICK, THROTTLE, PEDALS]), three)
        self.assertEqual(st.preflight["text"], "Stick is joystick 1, Throttle joystick 2 and Pedals joystick 3, as usual")
        st = read_log(self, log_with([PEDALS, THROTTLE, STICK]), three)
        self.assertTrue(st.preflight["text"].startswith("Stick, Throttle and Pedals all connected;"), st.preflight["text"])
        st = read_log(self, log_with([KEYBOARD, STICK]), LIST[:1])
        self.assertEqual(st.preflight["text"], "Stick connected; listed in a different order than usual "
                                               "(Stick is joystick 2)")
        self.assertEqual(payload(st, "preflight")["model"]["title"], "Stick connected")
        st = read_log(self, log_with([STICK, THROTTLE, PEDALS]), three)
        self.assertEqual(payload(st, "preflight")["model"]["title"], "All 3 devices connected")

    def test_two_identical_sticks_take_two_entries(self):
        pair = [{"label": "Left", "name": STICK[0], "guid_prefix": None},
                {"label": "Right", "name": STICK[0], "guid_prefix": None}]
        st = read_log(self, log_with([STICK, KEYBOARD]), pair)
        self.assertEqual((st.preflight["ok"], st.preflight["missing"]), (False, [STICK[0]]))
        self.assertEqual(st.preflight["text"], "Right not connected; joystick 1 is Example Flight Stick")
        st = read_log(self, log_with([STICK, STICK]), pair)
        self.assertEqual((st.preflight["ok"], st.preflight["order"]), (True, "usual"))

    def test_the_match_takes_as_many_as_it_can(self):
        """An entry that could take either joystick leaves the one only the other entry can take."""
        joys = [{"index": 0, "name": STICK[0], "guid": THROTTLE[1]}, {"index": 1, "name": STICK[0], "guid": STICK[1]}]
        wants = [{"label": "A", "name": STICK[0], "guid_prefix": None},
                 {"label": "B", "name": "No Such Name", "guid_prefix": "1F2E3D4C"}]
        self.assertEqual(match_joysticks(joys, wants), [1, 0])
        self.assertEqual(match_joysticks(joys, MOZA), [None, None])
        self.assertEqual(match_joysticks([], []), [])


class TheCheckOff(unittest.TestCase):
    OFF = {"ok": True, "text": JOY_OFF_TEXT, "order": None, "missing": [], "off": True}

    def test_no_failure_no_alert_and_the_quiet_view(self):
        for data in (log_with([KEYBOARD]), log_with([STICK, THROTTLE]), h.without_quit(lib.sample_bytes("preflight_fail.log"))):
            st = read_log(self, data, [])
            self.assertEqual(st.preflight, self.OFF)
            p = payload(st)
            self.assertNotEqual(p["strip"]["state"], "Preflight failed")
            self.assertFalse([a for a in p["alerts"] if a["kind"] == "Preflight failed"])
            m = payload(st, "preflight")["model"]
            self.assertEqual((m["verdict"], m["kicker"], m["title"], m["do"], m["note"]),
                             ("off", "Preflight", "Joystick check off", None, None))
            self.assertEqual(m["why"], "No joysticks are expected: joysticks.expected is empty in config.json.")
            self.assertTrue(m["devices"] and all(d["mark"] == "info" for d in m["devices"]), m["devices"])
        self.assertEqual(st.to_dict()["preflight"], self.OFF)

    def test_off_before_the_first_joystick_line_and_set_by_it(self):
        """Before any joystick line `ok` is null, as with a list; the first line sets it, so the rig
        reader's gate (waiting for `ok`) opens with the list as it does on a pass."""
        st = State(NAMES, joysticks=[])
        self.assertEqual(st.preflight, dict(self.OFF, ok=None))
        events = pipeline.read_whole(lib.sample_path("preflight_fail.log"), NAMES).events
        for ev in events:
            st.apply(ev)
            if ev.kind == "joystick":
                break
        self.assertIs(st.preflight["ok"], True)

    def test_a_service_reads_it_from_config_json(self):
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        inst.data.mkdir(parents=True, exist_ok=True)
        (inst.data / "config.json").write_text(json.dumps({"joysticks": {"expected": []}}), encoding="utf-8")
        inst.write_log(h.without_quit(lib.sample_bytes("preflight_fail.log")))    # still at the menu
        settings, notes = config.load_settings(inst.data)
        self.assertEqual(notes, [])
        settings.update(process_check_seconds=0.001, port=0)
        svc = Service(inst.data, inst.log, settings, probe=_Probe(), names=lib.NAMES, clock=_Clock(time.time()))
        self.addCleanup(svc.close)
        self.assertEqual(svc.expected_joysticks, [])
        svc.start_reading()
        for _ in range(50):
            if not svc.tick():
                break
        sent = json.loads(svc.hub.latest)
        self.assertEqual(sent["state"]["preflight"], self.OFF)
        self.assertFalse([a for a in sent["board"]["alerts"] if a["kind"] == "Preflight failed"])
        self.assertNotEqual(sent["board"]["strip"]["state"], "Preflight failed")

    def test_the_page_says_off_quietly(self):
        """The strip's Joysticks cell: the word Off, no icon, in the dash's gray (`sticks--none`, since
        `ok` is read as null), never the green Pass; the Preflight view's head an "off" of its own."""
        js = (lib.DASHBOARD / "web" / "app.js").read_text(encoding="utf-8")
        block = js[js.index("const pf = st.preflight || {};"):js.index("// ---", js.index("const pf = st.preflight || {};"))]
        self.assertIn('const off = pf.off === true;', block)
        self.assertIn('const ok = off ? null : pf.ok;', block)
        self.assertIn('if (off) { ui.sticks.append("Off"); }', block)
        self.assertIn('ok === false ? "" : " sticks--none"', block)
        self.assertIn('m.verdict === "off" ? "off"', js)
        self.assertIn('d.v === "off" ? "stick"', js)


class RefusedValues(unittest.TestCase):
    def load(self, joysticks, **more):
        with lib.TempDir() as d:
            (d / "config.json").write_text(json.dumps(dict({"joysticks": joysticks}, **more)), encoding="utf-8")
            return config.load_settings(d)

    def entry(self, **kw):
        e = {"label": "Stick", "name": STICK[0], "guid_prefix": "0A1B2C3D"}
        e.update(kw)
        return e

    def test_each_falls_back_to_the_default_with_one_note(self):
        cases = {
            "too many": [self.entry(label="S%d" % i) for i in range(config.JOYSTICKS_MAX + 1)],
            "a label too long": [self.entry(label="L" * (config.JOYSTICK_LABEL_CHARS + 1))],
            "a name too long": [self.entry(name="N" * (config.JOYSTICK_NAME_CHARS + 1))],
            "a prefix not hex": [self.entry(guid_prefix="0A1B2C3G")],
            "a prefix too short": [self.entry(guid_prefix="0A1B2C3")],
            "a prefix too long": [self.entry(guid_prefix="0A1B2C3D0")],
            "a prefix with a dash": [self.entry(guid_prefix="0A1B-2C3")],
            "a prefix not a text": [self.entry(guid_prefix=12345678)],
            "the wrong type: a text": "Example Flight Stick",
            "the wrong type: an object": {"label": "Stick"},
            "the wrong type: a number": 5,
            "the wrong type: null": None,
            "an entry not an object": ["Example Flight Stick"],
            "a label not a text": [self.entry(label=5)],
            "an empty label": [self.entry(label="   ")],
            "no name": [{"label": "Stick", "guid_prefix": "0A1B2C3D"}],
            "a name with a control character": [self.entry(name="Example\u0007Stick")],
            "a name with a bidi mark": [self.entry(name="Example ‮Stick")],
            "another key": [dict(self.entry(), guid="0A1B2C3D")],
            "one label twice": [self.entry(label="Stick"), self.entry(label="stick", name=THROTTLE[0])],
        }
        for why, value in cases.items():
            s, notes = self.load({"expected": value}, port=12345)
            self.assertEqual(s["joysticks"]["expected"], MOZA, why)
            self.assertEqual(len(notes), 1, (why, notes))
            self.assertIn("setting 'joysticks.expected' refused", notes[0], why)
            self.assertIn("using the default list (AB6, MTQ)", notes[0], why)
            self.assertEqual(s["port"], 12345, "the rest of the file is kept: %s" % why)
        for value in cases.values():
            self.assertIsNone(config.judge_joysticks(value)[0])

    def test_the_block_not_an_object(self):
        for value in ([], "off", None, 0):
            s, notes = self.load(value)
            self.assertEqual((s["joysticks"]["expected"], len(notes)), (MOZA, 1), value)
            self.assertIn("setting 'joysticks' is not an object", notes[0])

    def test_the_note_names_no_value_from_the_file(self):
        _, notes = self.load({"expected": [self.entry(name="Secret Device Name", guid_prefix="SECRET!!")]})
        self.assertNotIn("Secret", notes[0])
        self.assertIn("entry 1's guid_prefix", notes[0])

    def test_what_is_taken(self):
        top = [self.entry(label="S%d" % i, name="N" * config.JOYSTICK_NAME_CHARS) for i in range(config.JOYSTICKS_MAX)]
        top[0]["label"] = "L" * config.JOYSTICK_LABEL_CHARS
        s, notes = self.load({"expected": top})
        self.assertEqual((len(s["joysticks"]["expected"]), notes), (config.JOYSTICKS_MAX, []))
        s, notes = self.load({"expected": [{"label": " Stick ", "name": " %s " % STICK[0], "_note": "mine"},
                                           self.entry(label="Throttle", guid_prefix="1f2e3d4c")], "_about": "x"})
        self.assertEqual(notes, [])
        self.assertEqual(s["joysticks"]["expected"], [{"label": "Stick", "name": STICK[0], "guid_prefix": None},
                                                      {"label": "Throttle", "name": STICK[0], "guid_prefix": "1F2E3D4C"}])
        s, notes = self.load({"expected": []})
        self.assertEqual((s["joysticks"]["expected"], notes), ([], []))
        s, notes = self.load({"expected": [], "expectd": 1})
        self.assertEqual((s["joysticks"]["expected"], notes), ([], ["unknown setting 'joysticks.expectd' ignored"]))
        s, notes = self.load({})
        self.assertEqual((s["joysticks"]["expected"], notes), (MOZA, []))

    def test_the_default_is_never_shared(self):
        with lib.TempDir() as d:
            s, _ = config.load_settings(d)
        s["joysticks"]["expected"][0]["label"] = "changed"
        s["joysticks"]["expected"].clear()
        self.assertEqual(config.DEFAULTS["joysticks"]["expected"], MOZA)
        self.assertEqual(config.default_joysticks(), MOZA)
        self.assertEqual(config.expected_joysticks({"joysticks": {"expected": "not a list"}}), MOZA)
        self.assertEqual(config.expected_joysticks({}), MOZA)

    def test_the_example_explains_it(self):
        ex = json.loads(config.EXAMPLE_CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(ex["joysticks"], {"expected": MOZA})
        for words in ("An empty list", "turns the check off", "Off", "timeline", "Connected joystick",
                      "guid_prefix", "At most 8 entries", "run `stop` and `start`"):
            self.assertIn(words, ex["_joysticks"], words)


class TheFixRound(unittest.TestCase):
    """Review T210's N1, N4 and N6."""

    def test_a_refused_list_is_said_quietly_on_the_preflight_view(self):
        """N1: the default stands in for a refused list, and the view says so in one quiet line that
        names nothing from the file; a list that was taken, or none, adds no key to the model."""
        st = pipeline.read_whole(lib.sample_path("preflight_fail.log"), NAMES).state
        self.assertNotIn("setting", payload(st, "preflight")["model"])
        for value in ({"expected": [{"label": "S", "name": "Secret Device", "guid_prefix": "XYZ"}]}, []):
            with lib.TempDir() as d:
                (d / "config.json").write_text(json.dumps({"joysticks": value}), encoding="utf-8")
                s, notes = config.load_settings(d)
            self.assertEqual((s["joysticks"]["expected"], config.joysticks_refused(s), len(notes)), (MOZA, True, 1))
            st = State(NAMES, joysticks=config.expected_joysticks(s), joysticks_refused=config.joysticks_refused(s))
            for ev in pipeline.read_whole(lib.sample_path("preflight_fail.log"), NAMES).events:
                if ev.kind == "quit":
                    break
                st.apply(ev)
            m = payload(st, "preflight")["model"]
            self.assertEqual(m["setting"], "Your joysticks list in config.json was refused, so the default list is "
                                           "used. The service's log says why.")
            self.assertNotIn("Secret", texts(m))
            self.assertFalse([a for a in payload(st)["alerts"] if "refused" in texts(a)], "not an alert")
        with lib.TempDir() as d:
            self.assertFalse(config.joysticks_refused(config.load_settings(d)[0]))
        js = (lib.DASHBOARD / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn('if (m.setting) out.push(B("setting", "pfnote", m.setting, (d) => h("p", "", t("span", "", d, 2))));', js)

    def test_the_service_hands_the_refusal_to_the_view(self):
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        inst.data.mkdir(parents=True, exist_ok=True)
        (inst.data / "config.json").write_text(json.dumps({"joysticks": {"expected": "Example"}}), encoding="utf-8")
        inst.write_log(h.without_quit(lib.sample_bytes("preflight_fail.log")))
        settings, _ = config.load_settings(inst.data)
        settings.update(process_check_seconds=0.001, port=0)
        svc = Service(inst.data, inst.log, settings, probe=_Probe(), names=lib.NAMES, clock=_Clock(time.time()))
        self.addCleanup(svc.close)
        svc.start_reading()
        for _ in range(50):
            if not svc.tick():
                break
        sent = json.loads(svc.hub.latest)
        self.assertEqual(sent["board"]["view"]["name"], "preflight")
        self.assertIn("was refused", sent["board"]["model"]["setting"])
        self.assertNotIn("setting", sent["state"]["preflight"])

    def test_a_summary_says_the_check_was_off(self):
        """N4: a session summary with the check off reads so, not just ok: true; the default's
        summary keeps its keys."""
        from scdash.summary import build_summary
        st = read_log(self, log_with([STICK]), [])
        self.assertIs(build_summary(st, complete=True)["preflight"]["off"], True)
        st = pipeline.read_whole(lib.sample_path("run_a.log"), NAMES).state
        self.assertEqual(set(build_summary(st, complete=True)["preflight"]), {"ok", "text", "order", "missing", "joysticks"})

    def test_a_label_must_show(self):
        """N6: a label of a combining mark or a zero-width space alone is refused (the quick timer's
        rule); one with a letter in it is taken."""
        for label in ("́", "́́", "​", "   "):
            self.assertIsNone(config.judge_joysticks([{"label": label, "name": "N"}])[0], repr(label))
        self.assertEqual(config.judge_joysticks([{"label": "Á", "name": "N"}])[0][0]["label"], "Á")
        self.assertIsNone(config.judge_joysticks([{"label": "A", "name": "́"}])[0], "a name must show too")


class TheRestartNotice(W.WiringCase):
    """Review T210 S4 (its M5): a change of the list while the service runs needs a restart, and the
    live look says so; the running list is left as it was."""

    def test_a_changed_list_is_named_by_the_live_look(self):
        W.write_config(self.inst.data, {"joysticks": {"expected": []}})
        svc = self.started(W.RUN_A, running=False)
        W.write_config(self.inst.data, {"joysticks": {"expected": LIST}})
        svc._next_theme_check = 0.0
        svc.tick()
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertIn("config.json changed joysticks: a restart is needed for that", log)
        self.assertEqual(svc.expected_joysticks, MOZA, "the running list is untouched")


class TheTimeline(unittest.TestCase):
    def test_run_takes_the_list(self):
        path = lib.sample_path("run_a.log")
        reader, summary = timeline.run(path, NAMES, joysticks=[])
        text = timeline.render_text(reader, summary)
        self.assertIn("          OFF: %s\n" % JOY_OFF_TEXT, text)
        self.assertIs(timeline.render_json(reader, summary)["header"]["preflight"]["off"], True)
        reader, summary = timeline.run(path, NAMES, joysticks=LIST)
        self.assertIn("FAIL: Stick and Throttle not connected; joystick 1 is MOZA AB6 FFB Base",
                      timeline.render_text(reader, summary))
        reader, summary = timeline.run(path, NAMES)
        self.assertIn("PASS: AB6 is joystick 1 and MTQ joystick 2, as usual", timeline.render_text(reader, summary))

    def cli(self, config_obj, *args):
        """`scdash.py timeline <run_a.log> <args>` in this process, with config.DATA_DIR a temporary
        folder holding `config_obj` (None: no file): (exit code, stdout, stderr)."""
        spec = importlib.util.spec_from_file_location("scdash_cli_joysticks_test", str(h.SCRIPT))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        out, err = io.StringIO(), io.StringIO()
        with lib.TempDir() as d:
            if config_obj is not None:
                (d / "config.json").write_text(json.dumps(config_obj), encoding="utf-8")
            with mock.patch.object(config, "DATA_DIR", d), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["timeline", str(lib.sample_path("run_a.log"))] + list(args))
        return code, out.getvalue(), err.getvalue()

    def test_the_command_reads_config_json(self):
        code, out, err = self.cli({"joysticks": {"expected": []}})
        self.assertEqual((code, err), (0, ""))
        self.assertIn("OFF: %s" % JOY_OFF_TEXT, out)
        code, out, err = self.cli({"joysticks": {"expected": LIST}}, "--json")
        self.assertEqual((code, err), (0, ""))
        pf = json.loads(out)["header"]["preflight"]
        self.assertEqual((pf["ok"], pf["missing"]), (False, ["Example Flight Stick", "Another Name Entirely"]))
        code, out, err = self.cli(None)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("PASS: AB6 is joystick 1 and MTQ joystick 2, as usual", out)

    def test_a_refused_list_is_the_default_said_on_stderr(self):
        code, out, err = self.cli({"joysticks": {"expected": [{"label": "S", "name": "N", "guid_prefix": "XYZ"}]}}, "--json")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["header"]["preflight"]["ok"], "stdout stays JSON, the default list")
        self.assertRegex(err, r"^config: setting 'joysticks.expected' refused \(entry 1's guid_prefix")


class _Probe:
    def __init__(self):
        self.calls = 0

    def running(self):
        self.calls += 1
        return True


class _Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def anchor(self):
        return {"rate": 1.0, "real": 0, "virtual": 0}


if __name__ == "__main__":
    unittest.main()
