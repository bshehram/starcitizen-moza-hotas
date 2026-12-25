"""Stage BM of plan T1009 ("Stage B, the page stages", P.4 to P.6): the views' keys for 5.0's fields.

From `Readouts`' model the payload gains `readouts.ship.fight`, `.law` and `.mode.spooling`, Travel's `qt`,
`tracked` on Now, Combat and Cargo, and Now's `where`; from a model without stage B's keys
(`tf.without_stage_b`) and with no model none of them exists and the payload is the one before this
stage, byte for byte (requirement PG-1; the reader that gave such models left at stage S7, and the pins
still hold what the views make of the older readings).

- `WithoutStageB`: the digests of `board.build`'s payload for five scenes and four views (`PINNED`).
  **Pinned on commit bc14aea**, the tree before the stage's first edit, and unchanged since but four of
  Cargo's, made again at ce98784 (toggle A's two rows read `flown`: with the rig data of the
  commit before it the old pins hold). The
  scenes read tracked samples and the tracked `reference/` folder only (a RefData with `prices` in an
  empty folder, as views_baseline.py builds it), so a stage that changes one of those tables, or a view
  for such a model on purpose, pins again: `python tests/test_views_fields.py --digests` prints them, run in a
  tree whose `scdash/` is the one to keep.
- one class per key (K1 to K6), then `TextsOnlyWhereNamed` (PG-2) and `ProjectionUnchanged` (PG-3).

Every value, name and text is invented (the fixtures are test_readouts_fields.py's).
"""
import hashlib
import json
import sys
import tempfile
import unittest
from datetime import timedelta, timezone
from pathlib import Path
from unittest import mock

import scdash_testlib as lib          # noqa: F401 - puts the package on the path
import test_readouts_fields as tf

from scdash import board, config, pipeline, recorder, service
from scdash.names import LocationNames
from scdash.refdata import RefData
from scdash.state import State

TZ = timezone(timedelta(hours=-8), "PST")
VIEWS = ("now", "travel", "combat", "cargo")
# The sample log each view is built on, and how many of its events (None: all): a courier's trip with the
# quantum target set, a bounty flown in a ship, a haul with its stops. Each holds a contract.
SAMPLE_OF = {"now": ("courier.log", 60), "travel": ("courier.log", 60), "combat": ("built_bounty.log", None),
             "cargo": ("built_hauling.log", None)}
# What 4.10's stream gives beside test_readouts_fields.readings(): the band's own cells.
TODAY = {"fuel_hydrogen_frac": 0.8123, "fuel_quantum_frac": 0.4, "gear": "DEPLOYED", "vtol": "RETRACTED",
         "coupled": True, "lights_on": False, "light_amplification": True, "speed_limiter": True, "esp": True,
         "g_safe": True, "power_powerplants": True, "power_weapons": True, "power_engines": True,
         "power_shield_generators": True, "power_shield_emitters": True, "warn_qdrv": "OFF", "decoys": 24, "noise": 6,
         "speed_mps": 212.4, "vehicle_type": "SPACESHIP", "qt_state": "IDLE"}
RIG = {"operator": "GUN", "laser": None}
SCENES = {
    "pilot": {},
    "seat": {"crew_role": "GUNNER", "master_mode": "SCM"},
    "foot": {"locomotion": "ON_FOOT", "in_vehicle": False, "crew_role": tf.DROP},
    "stale": {},
    "none": None,
}

_STATES = {}


def state_of(sample, n=None):
    """The state after a sample log's first `n` events (None: all), over the tracked reference tables only."""
    key = (sample, n)
    if key not in _STATES:
        names = LocationNames.load(config.LOCATIONS_FILE)
        with tempfile.TemporaryDirectory(prefix="scdash-fields-") as empty:
            ref = RefData(folder=config.REFERENCE_DIR, prices=Path(empty) / "prices.json",
                          fleet=lib.TESTS / "fleet_fixture.json")
            st = State(names, ref)
            for ev in pipeline.read_whole(lib.SAMPLES / sample, names).events[:n]:
                st.apply(ev)
        _STATES[key] = st
    return _STATES[key]


def payload(view, m, rig=None, sample=None):
    """`board.build`'s payload with `view` picked by hand, five seconds after the state's last event; without the daylight,
    which every planet and moon has since T1144 (Cargo's sample stands at Orison) and which moves `next_change_ms`."""
    st = state_of(*(sample or SAMPLE_OF[view]))
    now = st.session["last_t"] + 5
    pk = board.pick(st, None, view, True, now, readouts=m, rig=rig)
    with mock.patch.object(board.daylight, "block", return_value=(None, None)):
        p = board.build(st, None, {"view": pk}, now, True, TZ, readouts=m, rig=rig)
    if p["view"]["name"] != view or p["problems"]:
        raise AssertionError("%s: the payload is %r with %r" % (view, p["view"], p["problems"]))
    return p


def scene_model(name):
    """The model of one of SCENES, without stage B's keys."""
    over = SCENES[name]
    if over is None:
        return None
    m = tf.without_stage_b(tf.sampled(tf.SdkStandIn(r=tf.readings(**dict(TODAY, **over)))))
    return dict(m, stale=True) if name == "stale" else m


NEWER = {"brief": ("taken",), "catalog_revs": ("shops",), "model": ("site",)}


def older(p):
    """The payload without what came after the pins: `brief.taken`, where a board contract is taken (T1076), the shop
    catalog's revision and Now's `site`, the place's services (T1079), all of 2026-12-19; and `daylight` (plan T1108)
    and `guild` (plan T1127), both of 2026-12-23 and null on every one of these boards (`payload`, `digest`)."""
    if isinstance(p, dict):
        return {k: older({x: y for x, y in v.items() if x not in NEWER.get(k, ())} if isinstance(v, dict) else v) for k, v in p.items()}
    return [older(x) for x in p] if isinstance(p, list) else p


def digest(p):
    p = dict(p)
    if p.pop("daylight") is not None:
        raise AssertionError("a daylight clock on a board away from Nyx I")
    if p.pop("guild") is not None:
        raise AssertionError("a guild job on a board away from Nyx I")
    return hashlib.sha256(json.dumps(older(p), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def digests():
    out = {}
    for scene in SCENES:
        m = scene_model(scene)
        rig = RIG if scene in ("pilot", "stale") else None
        out[scene] = {view: digest(payload(view, m, rig)) for view in VIEWS}
    return out


PINNED = {
    "pilot": {
        "now": "b8f26a42220df090d2db155e2ea226e54042d820b2ac2cb9aa4cb1e41adfb494",
        "travel": "c1decd688046fc93966b8fdc70173862f2ed7699394a4b73da5541a89307d2a0",
        "combat": "e3040f6ec6338c8f852125d359beb2838e73e4dc7bfae5fd3bd57eed2700427a",
        "cargo": "00b15db3446a828e2cbce4be727dc61654828b3e8798960163c94583fc04d6ed",
    },
    "seat": {
        "now": "ec3616bf82841aa6b6ea4e087a32158e975ddc4016b77d86dc609034b869cbe8",
        "travel": "e5d053587978fd5a41d50e2f13e5a5012cd9ccc08cceefed1890fc79ed27d602",
        "combat": "f2d9b1cf5111679d4bc8ad8b098ba54c9a434847701323fb36bc416f9c568511",
        "cargo": "fbb540f0932cec64aafb27a9e25a4e208cab7938280beff4d27ac928c0e90b28",
    },
    "foot": {
        "now": "bece3d35dbd0ecf8534575a992dfc4f6dce865da0dfed9c85d2ef188bd22dcbc",
        "travel": "ec59a445f9db7397fc5e645e981887676bddc648e902834e4e9b17bfeba7f8ec",
        "combat": "59f6c77950795d4c54ee9bd521da630b46f769f020f91442b468a225c162a472",
        "cargo": "65042f1d7f86444c0650368ba68f1db7de5d25eaf94cfd00c338bef16e514a41",
    },
    "stale": {
        "now": "80a30dbfd9d9673801f5ff821061140fabb5130dffe2d565b251697530a36f4a",
        "travel": "36374488676f1a874ae34040b9ae1dae9b2c5637040674b9cd55bd22e5850798",
        "combat": "fe236cf4424e4b81f84b609038e2a33c23b25d6caed23b3c4f04f20669081ef9",
        "cargo": "f00e475b4a3efc9fcda327cdf6f19c7d352b81bae5a4d3e59c6b383170271b4b",
    },
    "none": {
        "now": "b961d7a12db302c9a613463b401f304a164072275595efbf0e3d6757230ce0f8",
        "travel": "0efce446239043176d6dddbfa9b67a79efccf6550f96293d1620cf344a68f218",
        "combat": "2287b164b90f3c4499ecfd56f09dc65620033fb8c7ad100b747a0cd1516320b1",
        "cargo": "1e94676150829b0dc8999917822f6813a5f0069644f33846632632e023d7e43d",
    },
}


class WithoutStageB(unittest.TestCase):
    """PG-1: pinned on commit bc14aea, before the stage's first edit (the module's docstring)."""

    maxDiff = None

    def test_the_payload_is_the_one_before_the_stage(self):
        self.assertEqual(digests(), PINNED)

    def test_the_scenes_differ(self):
        """So the pins can fail: the scenes' payloads are not one payload, and the band is in them."""
        for view in VIEWS:
            self.assertEqual(len({PINNED[s][view] for s in SCENES}), len(SCENES), view)
        self.assertEqual(payload("now", scene_model("pilot"), RIG)["readouts"]["ship"]["mode"]["text"], "SCM/GUN")


def model(tracked=tf.DROP, hierarchy=("Stanton", "Invented Moon", "Invented Outpost"), c=None, f=None, texts=True,
          **readings):
    """The SDK path's model of the plan's invented frame, with these readings changed."""
    return tf.sampled(tf.SdkStandIn(r=tf.readings(**readings), o=tf.other(hierarchy=hierarchy, tracked=tracked), c=c, f=f),
                      texts=texts)


NEW_SHIP_KEYS = {"fight", "law"}
STAGE_EV = {"free", "doors", "ifcs"}            # plan T1049's keys beside these: test_views_status.py pins them


class TheNewKeys(unittest.TestCase):
    """PG-1, the keys by name: absent without stage B's keys and with no model; there, even when null, in every model of `Readouts`."""

    MODEL_KEYS = {"now": {"tracked", "where"}, "travel": {"qt"}, "combat": {"tracked"}, "cargo": {"tracked"}}

    def test_the_keys_each_path_has(self):
        gone = {k: tf.DROP for k in tf.ro.STAGE_B}
        bare = model(c={}, hierarchy=None, game_state="IN_GAME", **{k: v for k, v in gone.items() if k != "game_state"})
        for view in VIEWS:
            today = payload(view, scene_model("pilot"), RIG)
            for m in (model(), bare):
                p = payload(view, m, RIG)
                self.assertEqual(set(p), set(today))
                self.assertEqual(set(p["model"]) - set(today["model"]) - STAGE_EV, self.MODEL_KEYS[view], view)
                self.assertEqual(set(p["readouts"]["ship"]) - set(today["readouts"]["ship"]) - STAGE_EV, NEW_SHIP_KEYS)
                self.assertEqual(set(p["readouts"]["ship"]["mode"]) - set(today["readouts"]["ship"]["mode"]), {"spooling"})
            self.assertFalse(self.MODEL_KEYS[view] & set(today["model"]), "never null: not there")
            self.assertEqual({k: v for k, v in p["model"].items() if k in self.MODEL_KEYS[view]},
                             {k: None for k in self.MODEL_KEYS[view]}, "nothing sent: null")

    def test_no_band_on_foot(self):
        p = payload("combat", model(locomotion="ON_FOOT", in_vehicle=False, crew_role=tf.DROP))
        self.assertIsNone(p["readouts"]["ship"])
        self.assertTrue(p["model"]["on_foot"])
        self.assertEqual(p["model"]["tracked"]["title"], "Invented Contract", "Combat on foot has the block too")


class Fight(unittest.TestCase):
    """K1, `readouts.ship.fight`."""

    def fight(self, **readings):
        f = readings.pop("f", None)      # the shields powered and in SCM unless a case says otherwise: only then is a face toned
        return payload("now", model(f=f, **dict(self.UP, **readings)))["readouts"]["ship"]["fight"]

    def test_the_plans_example(self):
        self.assertEqual(self.fight(), {
            "shields": {"text": "82%", "fill": 0.82, "tone": None,
                        "faces": [{"k": "F", "fill": 1.0, "tone": None}, {"k": "B", "fill": 0.4, "tone": "warn"},
                                  {"k": "L", "fill": 0.9, "tone": None}, {"k": "R", "fill": 0.9, "tone": None}],
                        "low": {"text": "B 40%", "tone": "warn"}},
            "hull": {"text": "97%", "fill": 0.97, "tone": None}})

    def test_one_face_is_the_gauge_alone(self):
        s = self.fight(shield_faces=[0.2])["shields"]
        self.assertEqual((s["faces"], s["low"], s["tone"]), (None, None, None))

    def test_two_faces_are_front_and_back(self):
        s = self.fight(shield_faces=[0.49, 0.5])["shields"]
        self.assertEqual(s["faces"], [{"k": "F", "fill": 0.49, "tone": "warn"}, {"k": "B", "fill": 0.5, "tone": None}])
        self.assertEqual(s["low"], {"text": "F 49%", "tone": "warn"})

    def test_a_faces_tone_and_the_first_of_the_lowest(self):
        s = self.fight(shield_faces=[0.25, 0.2499, 0.9, 0.2499])["shields"]
        self.assertEqual([x["tone"] for x in s["faces"]], ["warn", "bad", None, "bad"])
        self.assertEqual(s["low"], {"text": "B 25%", "tone": "bad"})
        self.assertIsNone(s["tone"], "the level is never toned by a face")

    def test_full_faces_name_the_front(self):
        for v in (1.0, 0.6, 0.0):                  # equal faces: none is the weakest (the lead's ruling, Dec 18)
            self.assertIsNone(self.fight(shield_faces=[v] * 4)["shields"]["low"], v)

    UP = {"power_shield_generators": True, "power_shield_emitters": True, "master_mode": "SCM", "master_mode_spooled": True}

    def test_down_is_red_and_names_no_face(self):
        f = tf.fields(shields={"v": 0.0, "text": "0%"})
        s = self.fight(f=f, shield_level=0.0, shield_faces=[0.0] * 4, **self.UP)["shields"]
        self.assertEqual((s["text"], s["fill"], s["tone"], s["low"]), ("0%", 0, "bad", None))
        self.assertEqual([x["tone"] for x in s["faces"]], ["bad"] * 4)

    def test_a_zero_the_game_makes_itself_is_plain(self):
        """T1048: the game takes the shields to 0 in NAV and with their power off; red is for a zero while they should be up."""
        for what, over, tone in (("in SCM, powered", {}, "bad"),
                                 ("the master mode not known", {"master_mode": tf.DROP, "master_mode_spooled": tf.DROP}, "bad"),
                                 ("in NAV, powered", {"master_mode": "NAVIGATION"}, None),
                                 ("in NAV, off", {"master_mode": "NAVIGATION", "power_shield_generators": False}, None),
                                 ("in SCM, off", {"power_shield_generators": False, "power_shield_emitters": False}, None),
                                 ("the power not sent", {"power_shield_generators": tf.DROP}, None)):
            s = self.fight(f={}, shield_level=0.0, shield_faces=[0.0], **dict(self.UP, **over))["shields"]
            self.assertEqual((s["text"], s["fill"], s["tone"]), ("0%", 0, tone), what)

    def test_the_faces_are_toned_only_while_the_shields_should_be_up(self):
        """T1054: falling in NAV, or with their power off, they pass through amber and red: the same condition as the level's."""
        for what, over, tones in (("in SCM, powered", {}, ["warn", "bad", None, None]),
                                  ("in NAV, powered", {"master_mode": "NAVIGATION"}, [None] * 4),
                                  ("in SCM, off", {"power_shield_generators": False}, [None] * 4),
                                  ("the power not sent", {"power_shield_emitters": tf.DROP}, [None] * 4)):
            s = self.fight(shield_faces=[0.4, 0.1, 0.9, 1.0], **over)["shields"]
            self.assertEqual([x["tone"] for x in s["faces"]], tones, what)
            self.assertEqual(s["low"], {"text": "B 10%", "tone": tones[1]}, what)

    def test_a_low_level_is_not_toned(self):
        s = self.fight(f={}, shield_level=0.1, shield_faces=[0.1])["shields"]
        self.assertEqual((s["text"], s["tone"]), ("10%", None), "red only when the shields are down")

    def test_cigs_own_text_is_the_one_shown(self):
        f = tf.fields(shields={"v": 0.82, "text": "82.4%"})      # not what our own percent would be (review T1042)
        self.assertEqual(self.fight(f=f)["shields"]["text"], "82.4%")

    def test_the_levels_percent_without_cigs_text(self):
        for level, text in ((0.825, "83%"), (0.8249, "82%"), (0.285, "29%"), (0.004, "1%"), (0.0, "0%"), (1.0, "100%")):
            self.assertEqual(self.fight(f={}, shield_level=level)["shields"]["text"], text, level)

    def test_a_level_not_known(self):
        s = self.fight(f={}, shield_level=1.2, shield_faces=[])["shields"]
        self.assertEqual(s, {"text": None, "fill": 0, "tone": None, "faces": None, "low": None})

    def test_no_shields_message(self):
        got = self.fight(shield_level=tf.DROP, shield_faces=tf.DROP)
        self.assertIsNone(got["shields"])
        self.assertEqual(got["hull"]["text"], "97%")

    def test_the_hull(self):
        self.assertEqual(self.fight(hull_health=tf.DROP)["hull"], {"text": None, "fill": 0, "tone": None})
        for v, text, tone in ((0.5, "50%", None), (0.4999, "50%", "warn"), (0.25, "25%", "warn"), (0.2499, "25%", "bad"),
                              (0.0, "0%", "bad")):
            self.assertEqual(self.fight(hull_health=v)["hull"], {"text": text, "fill": v, "tone": tone}, v)


class Law(unittest.TestCase):
    """K2, `readouts.ship.law`."""

    def law(self, **readings):
        return payload("now", model(**readings))["readouts"]["ship"]["law"]

    def test_the_plans_example(self):
        self.assertEqual(self.law(), {"armistice": True, "crime": {"text": "CS 2", "tone": "warn"}})

    def test_the_crime_marks(self):
        for n, want in ((1, {"text": "CS 1", "tone": "warn"}), (3, {"text": "CS 3", "tone": "bad"}),
                        (5, {"text": "CS 5", "tone": "bad"})):
            self.assertEqual(self.law(crime_stat=n, armistice=False), {"armistice": False, "crime": want})

    def test_a_clean_record_and_no_reading_are_no_mark(self):
        for n in (0, tf.DROP, 9, True):
            self.assertEqual(self.law(crime_stat=n), {"armistice": True, "crime": None}, repr(n))
            for a in (False, tf.DROP, 1):
                self.assertIsNone(self.law(crime_stat=n, armistice=a), repr((n, a)))


class Spooling(unittest.TestCase):
    """K3, `readouts.ship.mode.spooling`."""

    def mode(self, rig=RIG, cls="DRAK_Golem", **readings):
        r = dict({"master_mode": "NAVIGATION", "master_mode_spooled": False}, **readings)
        m = model(vehicle_class=cls, **r)
        st = state_of(*SAMPLE_OF["now"])
        return board.build(st, None, {}, st.session["last_t"] + 5, True, TZ, readouts=m, rig=rig)["readouts"]["ship"]["mode"]

    def test_true_while_the_drawn_master_spools(self):
        self.assertEqual(self.mode(), {"text": "NAV/GUN", "master": "NAV", "operator": "GUN", "spooling": True})

    def test_false_once_spooled_and_when_not_sent(self):
        for v in (True, tf.DROP):
            self.assertIs(self.mode(master_mode_spooled=v)["spooling"], False)

    def test_false_where_no_master_is_drawn(self):
        self.assertEqual(self.mode(rig={"operator": "MINE", "laser": None}),
                         {"text": "MINING", "master": None, "operator": "MINING", "spooling": False})
        got = self.mode(cls="TMBL_Cyclone")
        self.assertEqual((got["master"], got["spooling"]), (None, False), "a ground vehicle has no master mode")


class Qt(unittest.TestCase):
    """K4, Travel's `qt`."""

    maxDiff = None
    REST = {"busy": False, "stale": False, "dest": None, "spool": None, "calibration": None, "eta": None,
            "distance": None, "note": None}

    def qt(self, **kw):
        return payload("travel", model(**kw))["model"]["qt"]

    def test_the_plans_example(self):
        self.assertEqual(self.qt(), {"state": "traveling", "word": "Traveling", "busy": True, "stale": False,
                                     "dest": "Invented Station", "spool": None, "calibration": None,
                                     "eta": "5:12", "distance": "41.2 Gm", "note": None})

    def drive(self, state, spool, calibration, master="NAVIGATION", **kw):
        return self.qt(qt_state=state, qt_spool_frac=spool, qt_calibration_frac=calibration, master_mode=master,
                       master_mode_spooled=True, **kw)

    def test_the_jump_starting(self):
        """T1048: ALIGNING is the moment between the key and the jump: its word and the target, never the bars."""
        for spool, calibration in ((1.0, 1.0), (0.645, 0.0), (1.2, 0.5)):
            self.assertEqual(self.drive("ALIGNING", spool, calibration, qt_eta_s=tf.DROP, qt_distance_m=tf.DROP),
                             dict(self.REST, state="aligning", word="Jump starting", busy=True, dest="Invented Station"))

    def test_the_drive_at_work_in_nav(self):
        """T1048: the bars while either ratio is between 0 and 1, in IDLE and COOLDOWN; "Ready" only with both at 1."""
        def part(v, text):
            return {"text": text, "fill": v}
        zero, full = part(0.0, "0%"), part(1.0, "100%")
        for state, spool, cal, word, busy, bars in (
                ("IDLE", 0.0, 0.0, "Idle", False, None),
                ("IDLE", 0.645, 0.0, "Spooling", True, (part(0.645, "65%"), zero)),
                ("IDLE", 0.3, 0.7, "Spooling", True, (part(0.3, "30%"), part(0.7, "70%"))),
                ("IDLE", 0.9999, 1.0, "Spooling", True, (part(0.9999, "100%"), full)),
                ("IDLE", 1.0, 0.0, "Spooled", False, None),
                ("IDLE", 1.0, 0.38, "Calibrating", True, (full, part(0.38, "38%"))),
                ("IDLE", 1.0, 1.0, "Ready", False, None),
                ("COOLDOWN", 0.0, 0.0, "Cooling down", False, None),
                ("COOLDOWN", 0.2, 0.0, "Cooling down", False, (part(0.2, "20%"), zero)),
                ("COOLDOWN", 1.0, 0.6, "Cooling down", False, (full, part(0.6, "60%"))),
                ("COOLDOWN", 1.0, 1.0, "Cooling down", False, None)):
            spooling, calibrating = bars or (None, None)
            self.assertEqual(self.drive(state, spool, cal), dict(self.REST, state=state.lower(), word=word, busy=busy,
                                                                 spool=spooling, calibration=calibrating), (state, spool, cal))

    def test_one_ratio_not_known(self):
        got = self.drive("IDLE", 0.5, 1.2)
        self.assertEqual((got["word"], got["spool"], got["calibration"]),
                         ("Spooling", {"text": "50%", "fill": 0.5}, {"text": None, "fill": 0}))
        got = self.drive("IDLE", tf.DROP, 1.0)
        self.assertEqual((got["word"], got["spool"], got["calibration"]), ("Idle", None, None), "never Ready on one ratio")

    def test_no_bars_and_no_ready_outside_nav(self):
        for master in ("SCM", tf.DROP):
            for spool, cal in ((0.0, 0.0), (0.5, 0.5), (1.0, 1.0)):
                self.assertEqual(self.drive("IDLE", spool, cal, master=master), dict(self.REST, state="idle", word="Idle"),
                                 (master, spool, cal))

    def test_at_rest(self):
        for raw, state, word in (("OFF", "off", "Off"), ("IDLE", "idle", "Idle"), ("COOLDOWN", "cooldown", "Cooling down"),
                                 ("WARPING", None, "?")):
            self.assertEqual(self.qt(qt_state=raw), dict(self.REST, state=state, word=word), raw)

    def test_a_number_without_cigs_text(self):
        got = self.qt(f=tf.fields(qt_eta=None))
        self.assertEqual((got["eta"], got["distance"], got["note"]), ("?", "41.2 Gm", None))
        got = self.qt(f={})
        self.assertEqual((got["eta"], got["distance"], got["note"]), ("?", "?", None))

    def test_neither_number(self):
        got = self.qt(qt_eta_s=tf.DROP, qt_distance_m=tf.DROP, qt_destination=tf.DROP)
        self.assertEqual((got["eta"], got["distance"], got["dest"], got["note"]),
                         (None, None, None, "no time or distance for this target"))

    def test_one_number_alone(self):
        got = self.qt(qt_distance_m=tf.DROP, f=tf.fields(qt_dist=None))
        self.assertEqual((got["eta"], got["distance"], got["note"]), ("5:12", None, None))

    def test_stale_keeps_the_last_values(self):
        got = payload("travel", dict(model(), stale=True))["model"]["qt"]
        self.assertEqual((got["stale"], got["eta"], got["word"]), (True, "5:12", "Traveling"))

    def test_null_with_no_drive_and_on_foot(self):
        gone = {k: tf.DROP for k in tf.ro.STAGE_B if k.startswith("qt_")}
        self.assertIsNone(self.qt(**gone))
        self.assertIsNone(self.qt(locomotion="ON_FOOT", in_vehicle=False, crew_role=tf.DROP))

    def test_the_texts_setting_off(self):
        got = self.qt(texts=False)
        self.assertEqual((got["dest"], got["eta"]), (None, "5:12"))

    def test_the_logs_destination_is_untouched(self):
        own, sdk = payload("travel", scene_model("pilot")), payload("travel", model())
        self.assertIsNotNone(own["model"]["dest"])
        self.assertEqual(own["model"]["dest"], sdk["model"]["dest"])


class Tracked(unittest.TestCase):
    """K5, `tracked` on Now, Combat and Cargo."""

    maxDiff = None

    def tracked(self, view="now", sample=None, **kw):
        return payload(view, model(**kw), sample=sample)["model"]["tracked"]

    def test_the_plans_example_on_each_view(self):
        for view, title in (("now", "ENTRY LVL. COURIER NEEDED IN STANTON"), ("combat", "Terrorist Rel Hosk to be Neutralized"),
                            ("cargo", "Opportunity for Independent Cargo Hauler")):
            self.assertEqual(self.tracked(view), {
                "wait": False, "stale": False, "revision": 3, "giver": "Invented Giver", "title": "Invented Contract",
                "objective": "Deliver 3/5 boxes to Invented Place", "progress": "2 of 5 done", "left": "14:32 left",
                "out": False, "same": False, "also": "The log's newest contract: " + title}, view)

    def test_waiting_for_the_details(self):
        got = self.tracked(tracked={"revision": 4}, c={})
        self.assertEqual({k: got[k] for k in got if k != "also"},
                         {"wait": True, "stale": False, "revision": 4, "giver": None, "title": None, "objective": None,
                          "progress": None, "left": None, "out": False, "same": False})
        self.assertEqual(got["also"], "The log's newest contract: ENTRY LVL. COURIER NEEDED IN STANTON")

    def test_the_texts_and_counts_not_there(self):
        got = self.tracked(c=tf.contract(giver_name=tf.DROP, title="", current_objective=tf.DROP,
                                         objectives_completed=0, objectives_total=0))
        self.assertEqual((got["wait"], got["giver"], got["title"], got["objective"], got["progress"]),
                         (False, None, None, None, None))
        self.assertIsNone(self.tracked(c=tf.contract(objectives_total=10_000))["progress"], "a count out of range")
        self.assertEqual(self.tracked(c=tf.contract(objectives_completed=0))["progress"], "0 of 5 done")

    def test_the_time_left(self):
        for s, want, out in ((59, "0:59 left", False), (3599, "59:59 left", False), (3600, "1:00:00 left", False),
                             (8072, "2:14:32 left", False), (0, None, True), (-5, None, True)):
            got = self.tracked(c=tf.contract(ends_at_unix_ms=tf.GAME_MS + s * 1000))
            self.assertEqual((got["left"], got["out"]), (want, out), s)
        got = self.tracked(c=tf.contract(ends_at_unix_ms=tf.DROP))
        self.assertEqual((got["left"], got["out"]), (None, False), "no limit")

    def test_the_same_contract_as_the_logs(self):
        got = self.tracked(c=tf.contract(title="Entry lvl. courier needed in Stanton"))
        self.assertEqual((got["same"], got["also"]), (True, None))

    def test_a_long_title_is_compared_as_it_is_cut(self):
        st = state_of(*SAMPLE_OF["cargo"])
        lead, long = st.current_contracts()[0], "Invented Long Contract Title For Testing Of Two Lines Of It Here And Then Some"
        kept, lead["title"] = lead["title"], long
        try:
            got = self.tracked("cargo", c=tf.contract(title=long))
            self.assertEqual((len(got["title"]), got["same"], got["also"]), (60, True, None))
            got = self.tracked("cargo")
            self.assertEqual(got["also"], "The log's newest contract: " + long[:59].rstrip() + "\u2026")
        finally:
            lead["title"] = kept

    def test_no_contract_in_the_log(self):
        got = self.tracked(sample=("run_a.log", None))
        self.assertEqual((got["same"], got["also"], got["title"]), (False, None, "Invented Contract"))

    def test_stale(self):
        got = payload("now", dict(model(), stale=True))["model"]["tracked"]
        self.assertEqual((got["stale"], got["left"]), (True, "14:32 left"))

    def test_null_with_nothing_tracked_and_with_the_texts_off(self):
        self.assertIsNone(self.tracked(c={}))
        self.assertIsNone(self.tracked(texts=False))

    def test_the_views_own_contract_is_unchanged(self):
        for view in ("now", "combat", "cargo"):
            own = payload(view, scene_model("pilot"))["model"]["contract"]
            self.assertIsNotNone(own)
            self.assertEqual(payload(view, model())["model"]["contract"], own, view)


class Where(unittest.TestCase):
    """K6, Now's `where`."""

    def where(self, **kw):
        return payload("now", model(**kw))["model"]["where"]

    def test_the_plans_example(self):
        self.assertEqual(self.where(), {
            "name": "Invented Outpost", "system": "Stanton system",
            "law": {"name": "Invented Law", "armistice": True, "crime": {"text": "CrimeStat 2", "tone": "warn"}}})

    def test_on_foot_the_same(self):
        self.assertEqual(self.where(locomotion="ON_FOOT", in_vehicle=False, crew_role=tf.DROP), self.where())

    def test_the_law_line(self):
        got = self.where(jurisdiction=tf.DROP, crime_stat=4)
        self.assertEqual(got["law"], {"name": None, "armistice": True, "crime": {"text": "CrimeStat 4", "tone": "bad"}})
        got = self.where(armistice=False, crime_stat=0)
        self.assertEqual(got["law"], {"name": "Invented Law", "armistice": False, "crime": None})
        self.assertIsNone(self.where(jurisdiction=tf.DROP, armistice=False, crime_stat=0)["law"])

    def test_the_word_system_once(self):
        """T1048: 5.0 names the system "... System" itself; the word is added only to a name without it."""
        for name, want in (("Invented", "Invented system"), ("Invented System", "Invented System"),
                           ("INVENTED SYSTEM", "INVENTED SYSTEM"), ("invented system", "invented system"),
                           ("Inventedsystem", "Inventedsystem system")):
            self.assertEqual(self.where(hierarchy=(name, "Invented Moon", "Invented Outpost"))["system"], want)

    def test_no_system_name(self):
        self.assertEqual(self.where(hierarchy=("", "Invented Outpost"))["system"], None)

    def test_null_with_no_place_or_stale_or_the_texts_off(self):
        self.assertIsNone(self.where(hierarchy=("Stanton",)), "one name is the system alone")
        self.assertIsNone(self.where(hierarchy=()))
        self.assertIsNone(self.where(texts=False))
        self.assertIsNone(payload("now", dict(model(), stale=True))["model"]["where"])

    def test_the_logs_location_is_unchanged(self):
        own = payload("now", scene_model("pilot"))["model"]["location"]
        self.assertIsNotNone(own)
        self.assertEqual(payload("now", model())["model"]["location"], own)


# PG-2: where each text the game sent may be in the payload, by view: the canary of the fixture
# (test_readouts_fields.canary_reader) and the key plan P.5 names.
TRACKED_TEXTS = (("tracked.giver", "CanaryGiverAlder"), ("tracked.title", "CanaryTitleBirch"),
                 ("tracked.objective", "CanaryObjectiveMaple"))
NAMED = {
    "now": TRACKED_TEXTS + (("where.name", tf.CANARY_PLACE), ("where.system", tf.CANARY_SYSTEM + " system"),
                            ("where.law.name", "CanaryLawCedar")),
    "travel": (("qt.dest", "CanaryDestinationPine"),),
    "combat": TRACKED_TEXTS,
    "cargo": TRACKED_TEXTS,
}


def canary_model(**readings):
    reader = tf.canary_reader()
    reader.snap["readings"].update(readings)
    return tf.sampled(reader)


class TextsOnlyWhereNamed(unittest.TestCase):
    """PG-2 (it replaces test_readouts_fields' "the page's JSON carries none of the new keys yet")."""

    def test_each_text_is_at_its_key_and_nowhere_else(self):
        foot = {"locomotion": "ON_FOOT", "in_vehicle": False}
        for what, m in (("seated", canary_model()), ("aligning", canary_model(qt_state="ALIGNING")),
                        ("on foot", canary_model(**foot)), ("stale", dict(canary_model(), stale=True))):
            for view in VIEWS:
                p = payload(view, m, RIG)
                for path, want in NAMED[view]:
                    at, (*steps, last) = p["model"], path.split(".")
                    for s in steps:
                        at = at.get(s) if isinstance(at, dict) else None
                    if what in ("seated", "aligning"):
                        self.assertEqual(at[last], want, (what, view, path))
                    if isinstance(at, dict):
                        at.pop(last)
                left = json.dumps(p, ensure_ascii=False)
                for v in tf.CANARY_TEXTS + tf.PRIVATE_CANARIES:
                    self.assertNotIn(v, left, (what, view))

    def test_the_fixture_has_every_canary_and_every_key_is_listed(self):
        named = {v for rows in NAMED.values() for _, v in rows}
        self.assertEqual(len(named), len(tf.CANARY_TEXTS))
        for v in tf.CANARY_TEXTS:
            self.assertTrue(any(v in n for n in named), v)


class ProjectionUnchanged(unittest.TestCase):
    """PG-3: a recording's `page` line is the one an `own` payload gives, its keys alike, and no text in it."""

    def test_the_page_line(self):
        for view in VIEWS:
            own = service.page_projection(payload(view, scene_model("pilot"), RIG))
            got = service.page_projection(payload(view, canary_model(), RIG))
            self.assertEqual((list(got), list(got["band"])), (list(own), list(own["band"])), view)
            self.assertLessEqual(set(got), recorder.PAGE_KEYS, "no key the recorder would refuse (review T1042)")
            self.assertEqual(set(got["band"]), recorder.BAND_KEYS)
            for v in tf.CANARY_TEXTS + tf.PRIVATE_CANARIES:
                self.assertNotIn(v, json.dumps(got))


if __name__ == "__main__":
    if "--digests" in sys.argv[1:]:
        print(json.dumps(digests(), indent=1))
    else:
        unittest.main()
