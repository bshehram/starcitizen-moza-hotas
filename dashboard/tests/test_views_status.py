"""Stage EV of plan T1049 (T1054): the status pages' models `ship`, `me` and `game`, the band's
`readouts.ship.doors` and `.ifcs`, and the live views' `free`.

- `WithoutStageE` (R-E10): the digests of `board.build`'s payload for a model **without stage EM's keys**
  (`without_stage_e`), five scenes on every view that existed. **Pinned on commit d322b90**, the tree before this
  stage's first edit of `scdash/`, and unchanged since: `python tests/test_views_status.py --digests` prints them, run in
  a tree whose `scdash/` is the one to keep. The scenes read tracked samples and tables only (test_views_fields.py).
  From a full model the payload differs from that one in the three keys and nothing else.
- The pages cell by cell against dicts written out here (R-E20), then what is absent or not sent, the tones against
  `readouts.Warnings` (R-E9), the band's two keys (R-E19), `free` (R-E15) and the game's texts (R-E5).

Every value, name and text is invented: the frame is test_readouts_all.py's.
"""
import copy
import json
import sys
import unittest
from unittest import mock

import scdash_testlib as lib          # noqa: F401 - puts the package on the path
import test_readouts_all as tra
import test_readouts_fields as tf
import test_views_fields as tvf

from scdash import readouts as ro
from scdash import rules, service, views, words

DROP = tf.DROP
RIG = tvf.RIG
FREE_VIEWS = ("now", "travel", "combat", "mining", "salvage", "cargo", "mission")
OTHER_VIEWS = ("contracts", "refinery", "crafting", "selling", "trade", "preflight", "idle", "reference")
SAMPLE_OF = {"now": ("courier.log", 60), "travel": ("courier.log", 60), "combat": ("built_bounty.log", None),
             "cargo": ("built_hauling.log", None)}
SAMPLE = ("courier.log", 60)
FOOT = {"locomotion": "ON_FOOT", "in_vehicle": False, "crew_role": DROP}
SCENES = {"pilot": {}, "seat": {"crew_role": "GUNNER", "speed_mps": 11.0}, "foot": FOOT, "stale": {}, "none": None}


def payload(view, m, rig=None):
    return tvf.payload(view, m, rig, sample=SAMPLE_OF.get(view, SAMPLE))


def model(**kw):
    """`Readouts.sample()`'s model of the full invented frame; `r`, `o`, `f`, `c` and `texts` as test_readouts_all's."""
    texts = kw.pop("texts", True)
    return tf.sampled(tra.stand_in(**kw), texts=texts)


def full(**over):
    return model(r=tra.full(**over))


def without_stage_e(m):
    """`m` with every key stage EM added taken out: the ten at its top, and the ones inside `debug`, `game`, `texts`."""
    out = {k: copy.deepcopy(v) for k, v in m.items() if k in tf.TODAY_KEYS | tf.STAGE_B_KEYS}
    for key, inner in (("debug", [row[0] for row in ro.DEBUG_MORE]), ("game", ["mode"]), ("texts", list(ro.TEXT_CUTS_E))):
        for k in inner:
            (out.get(key) or {}).pop(k, None)
    return out


def scene_model(name):
    over = SCENES[name]
    if over is None:
        return None
    m = full(**over)
    return dict(m, stale=True) if name == "stale" else m


def digests():
    out = {}
    for scene in SCENES:
        m = scene_model(scene)
        m = m if m is None else without_stage_e(m)
        rig = RIG if scene in ("pilot", "stale") else None
        out[scene] = {view: tvf.digest(payload(view, m, rig))[:20] for view in FREE_VIEWS + OTHER_VIEWS}
    return out


PINNED = {
    "pilot": {
        "now": "355ec07bfab250a0600a", "travel": "7cf346f4006981c69437", "combat": "5f5e1b2f615ab8b9dac3",
        "mining": "146503d29bc6ec24b701", "salvage": "e5dc6dca19d56c6971fb", "cargo": "616cda41855bf04277bd",
        "mission": "020ecc094856239cc58d", "contracts": "106c5e2be7f2872901c8", "refinery": "8263c6c2bdbf5d31f539",
        "crafting": "da4ef777eb113e0633ce", "selling": "5f5b44549da30c86e1d6", "trade": "5834309b3d61dac406ac",
        "preflight": "70f192c7ec9df7c7d943", "idle": "4bad30c3eec5aecf6878", "reference": "761b9c616dd09957d13d"},
    "seat": {
        "now": "7f625859d4272e198b22", "travel": "e8f6b598bcd44469de15", "combat": "2cd1162361760c433705",
        "mining": "0b305e306b77c9d43a92", "salvage": "6dedfc013494bac8adae", "cargo": "b76b3905416c76f9030f",
        "mission": "d13b0ce9b3ffe515b926", "contracts": "b670577f58c1bf8abe3b", "refinery": "e39bdb8b01ab24b6c4e8",
        "crafting": "1bc589a7683cc14e1813", "selling": "9cde0af5842e343a937b", "trade": "f9b645de9aef07c6775c",
        "preflight": "f8139146cd50b28e83cb", "idle": "59e5979e319c54ac864b", "reference": "7bc7d3038c8b4a9fc608"},
    "foot": {
        "now": "7effa18e425091fd1de5", "travel": "08159e0ab5b9d69b7606", "combat": "34fa9eddf21ea7f1a3e4",
        "mining": "63eea70083ce5fb2d655", "salvage": "2502285c40334633fa12", "cargo": "db85aef6dd22b2becfe7",
        "mission": "32f54c2e6722f58d39b2", "contracts": "6c322daa441fa1388738", "refinery": "38c4d766ef06dae95a55",
        "crafting": "d8f407904c05e0340a43", "selling": "5eaaa2bbfc808e63bf92", "trade": "2dac6595de9ea4c46ce3",
        "preflight": "4a2ac29992c2809085d0", "idle": "936b07623044a4bcc4fa", "reference": "843ee231c7e1aeb15e13"},
    "stale": {
        "now": "1a40057c586156b9b8f4", "travel": "76e860672c7c3572f20c", "combat": "4c1f301c08dc7a3d2160",
        "mining": "bbdd68b066aaf1f6b618", "salvage": "df7069cfa049ef128fb0", "cargo": "7a378db502f67ad92554",
        "mission": "0f6464e2b4ce7d2fa03e", "contracts": "00a8a846a6dca6274b41", "refinery": "64d1b142061814dbb164",
        "crafting": "a9deef2ca2455b6cc621", "selling": "feb11ee1efbb5f61778d", "trade": "c0c0e22f400345668b70",
        "preflight": "d68c969157dfb4e5b612", "idle": "71e0b805a5a9f2f9358d", "reference": "85df9242f44f278e0657"},
    "none": {
        "now": "b961d7a12db302c9a613", "travel": "0efce446239043176d6d", "combat": "2287b164b90f3c4499ec",
        "mining": "30ec72401b6026a476fa", "salvage": "f2c25c98f36c82af8382", "cargo": "1e94676150829b0dc899",
        "mission": "3e94563bd1d6d94d5d60", "contracts": "5c13dc3abd7a14d19f85", "refinery": "bfdaa8606e0cecbffa6c",
        "crafting": "5dd5e983533c29c39fae", "selling": "75218c36cb6b7c9b8e6a", "trade": "bbdb460d8895ec7341b1",
        "preflight": "ee6c14451ae0e8f9f54b", "idle": "900c68b17454c94d298b", "reference": "65d8e03f17c960610069"},
}

# CIG's text of each catalog field the pages name, each its own word, so that a swapped id fails.
CIG = {fid: "%s txt" % fid for fid in ro.CIG_IDS}


def rich(**over):
    """The full frame with every catalog text there, and the twelve weapons that need `more`."""
    texts = over.pop("texts", True)
    weapons = over.pop("weapons", [tra.weapon("INVT_Gun_S%d_%s" % (i, tra.ID_A)) for i in range(12)])
    return model(r=tra.full(**over), f=CIG, o=tra.other(weapons=weapons), texts=texts)


def ctx_of(m, rig=RIG, sample=SAMPLE):
    st = tvf.state_of(*sample)
    now = st.session["last_t"] + 5
    _, facts = rules.choose(st, None, None, True, m, tvf.TZ, rig=rig)
    ctx = views.Ctx(st, None, facts, now, tvf.TZ)
    ctx.rig = rig
    return ctx


def status(name, m, rig=RIG, **attrs):
    ctx = ctx_of(m, rig)
    for k, v in attrs.items():
        setattr(ctx, k, v)
    made = views.model(ctx, name)
    json.dumps(made)
    assert made["view"] == name and made["status"]["page"] == name
    return made["status"]


def short(sec):
    """A section as rows: figure and gauge (k, label, kind, text, tone, mark[, fill]), text (.., tone), lamp (.., state, text, tone)."""
    rows = []
    for c in sec["cells"]:
        keys = {"figure": ("text", "tone", "mark"), "gauge": ("text", "tone", "mark", "fill"), "text": ("text", "tone"),
                "lamp": ("state", "text", "tone"), "weapon": ("lamps",)}[c["kind"]]
        assert set(c) - {"of"} == {"k", "label", "kind"} | set(keys), c
        rows.append((c["k"], c["label"], c["kind"]) + tuple(c[x] for x in keys))
    return rows


def sections(st):
    return {s["key"]: s for s in st["sections"]}


def cell(st, sec, k):
    return next(c for c in sections(st)[sec]["cells"] if c["k"] == k)


def fig(k, label, text, tone=None, mark=None):
    return (k, label, "figure", text, tone, mark)


def lamp(k, label, state, text=DROP, tone=None):
    return (k, label, "lamp", state, {"on": "ON", "off": "OFF", "unknown": None}[state] if text is DROP else text, tone)


class WithoutStageE(unittest.TestCase):
    """R-E10: the payload for a model without stage EM's keys is the one before this stage."""

    maxDiff = None

    def test_the_payload_is_the_one_pinned(self):
        self.assertEqual(digests(), PINNED)

    def test_the_scenes_differ(self):
        for view in FREE_VIEWS:
            self.assertEqual(len({PINNED[s][view] for s in SCENES}), len(SCENES), view)

    def test_from_a_full_model_only_three_keys_differ(self):
        for scene, m in (("pilot", scene_model("pilot")), ("foot", scene_model("foot")), ("stale", scene_model("stale")),
                         ("doors open", full(doors_open="OPENED"))):
            for view in FREE_VIEWS + OTHER_VIEWS:
                got, old = payload(view, m, RIG), payload(view, without_stage_e(m), RIG)
                self.assertEqual("free" in got["model"], view in FREE_VIEWS, (scene, view))
                got["model"].pop("free", None)
                if m["ship"] is not None:
                    self.assertEqual({"doors", "ifcs"} & set(old["readouts"]["ship"]), set())
                    del got["readouts"]["ship"]["doors"], got["readouts"]["ship"]["ifcs"]
                self.assertEqual(got, old, (scene, view))


class Pages(unittest.TestCase):
    """R-E20: every cell of plan 7.1 to 7.3, in the designed order and words."""

    maxDiff = None

    def test_ship(self):
        st = status("ship", rich())
        self.assertEqual({k: v for k, v in st.items() if k != "sections"},
                         {"page": "ship", "title": "Invented Golem", "sub": "Invented Maker · Spaceship · In flight",
                          "stale": False, "note": None})
        self.assertEqual([(s["key"], s["title"], s["tier"]) for s in st["sections"]],
                         [("flight", "Flight", 1), ("doors", "Doors", 1), ("ship", "Ship", 1), ("power", "Power", 2),
                          ("lamps", "Warning lamps", 2), ("assists", "Assists", 2), ("weapons", "Weapons", 2),
                          ("settings", "Settings", 3)])
        s = sections(st)
        self.assertEqual(short(s["flight"]), [
            fig("alt", "Altitude", "alt txt"), fig("radar_alt", "Above ground", "radar_alt txt"), fig("climb", "Climb", "vsi txt"),
            fig("heading", "Heading", "heading txt"), lamp("landed", "Landed", "off", "IN FLIGHT"),
            fig("g", "G-force", "g_current txt"), fig("g_peak", "Peak G", "g_max txt"), fig("density", "Air density", "atmo_density txt"),
            ("boost", "Boost", "gauge", "74%", None, None, 0.74), ("boost_out", "Boost output", "gauge", "0%", None, None, 0.0)])
        self.assertEqual(short(s["doors"]), [("open", "Doors", "text", "Closed", None)])
        self.assertEqual(short(s["ship"]), [("type", "Type", "text", "Spaceship", None),
                                            ("transformation", "Transformation", "text", "Deployed", None)])
        self.assertEqual(short(s["power"]), [
            lamp("powerplants", "Power plants", "on"), lamp("engines", "Engines", "on"), lamp("weapons", "Weapons", "on"),
            lamp("coolers", "Coolers", "on"), lamp("life_support", "Life support", "on"),
            lamp("gravity_generators", "Gravity generators", "off"), lamp("sensors", "Sensors", "on"),
            lamp("shield_generators", "Shield generators", "on"), lamp("shield_emitters", "Shield emitters", "on")])
        self.assertEqual(short(s["lamps"]), [
            lamp(k, label, "on" if tone else "off", "ann_%s txt" % k, tone) for k, label, tone in (
                ("pwr", "Power", None), ("wpn", "Weapons", None), ("thr", "Thrusters", "bad"), ("shld", "Shields", None),
                ("cool", "Cooling", None), ("qdrv", "Quantum drive", None), ("radr", "Radar", "warn"), ("prox", "Proximity", None),
                ("hit", "Hit", "bad"), ("misl", "Missile", None))])
        self.assertEqual(short(s["assists"]), [
            lamp("coupled", "Coupled", "on"), lamp("esp", "ESP", "off"), lamp("gravity_compensation", "Gravity compensation", "on"),
            lamp("g_safe", "G-safe", "on"), lamp("cruise", "Cruise control", "off"), lamp("speed_limiter", "Speed limiter", "on"),
            lamp("proximity_assist", "Proximity assist", "off"), lamp("proximity_assist_landing", "Proximity (landing)", "off"),
            lamp("stability", "Stability assist", "on"), lamp("ifcs_core", "IFCS core", "on"),
            lamp("wind_compensation", "Wind compensation", "off"), lamp("command_behaviour", "Control surfaces", "off")])
        lit = [{"label": x, "state": "on"} for x in ("Power", "Ready", "Preset")]
        self.assertEqual(short(s["weapons"]), [("preset", "Preset", "text", "Invented Preset", None), fig("ready", "Ready", "12 of 12")]
                         + [("w%d" % i, "INVT Gun S%d" % i, "weapon", lit) for i in range(8)])
        self.assertEqual(s["weapons"]["more"], 4)
        many = sections(status("ship", rich(weapons=[tra.weapon()] * 20)))["weapons"]
        self.assertEqual((len(many["cells"]), many["more"]), (10, 12), "past the model's sixteen too")
        self.assertEqual(short(s["settings"]), [
            lamp("spacebrake_boost", "Spacebrake uses boost", "on"), lamp("g_safe_off_by_boost", "G-safe off in boost", "on"),
            lamp("hud_scm", "Advanced HUD in SCM", "on"), lamp("hud_nav", "Advanced HUD in NAV", "on"),
            lamp("hud_labels", "HUD labels", "on"), lamp("course_prediction", "Course prediction", "on"),
            lamp("gimbals_locked", "Gimbals locked", "on"), lamp("staggered_fire", "Staggered fire", "off"),
            lamp("precision_lines", "Precision lines", "off"), lamp("single_pips", "Single pip", "off"), lamp("lag_pips", "Lag pips", "off"),
            lamp("fading_pips", "Fading pips", "off"), lamp("magnified_ui", "Magnified weapon view", "off"),
            lamp("fallback_convergence", "Fallback convergence", "off")])

    def test_the_two_switched_assists_read_their_switch(self):
        """T1083: G-safe and the speed limiter as the band's lamps; T1084: no assist is ever said to be not installed."""
        def cells(**over):
            return {c[0]: c[3:5] for c in short(sections(status("ship", full(**over)))["assists"])}
        base = cells()
        for k in ("g_safe", "speed_limiter"):
            self.assertEqual(cells(**{k + "_available": False}), dict(base, **{k: ("off", "OFF")}), k)
            self.assertEqual(cells(**{k: False}), dict(base, **{k: ("on", "ON")}), k)
            self.assertEqual(cells(**{k + "_available": DROP})[k], ("unknown", None), k)
        self.assertEqual(cells(esp=True)["esp"], ("on", "ON"))
        for k in (k for k, _label in views.ASSIST_CELLS if k not in views.SWITCHED_ASSISTS):
            for switch in (True, False, DROP):
                self.assertEqual(cells(**{k: True, k + "_available": switch})[k], ("on", "ON"), (k, switch))
                self.assertEqual(cells(**{k: False, k + "_available": switch})[k], ("off", "OFF"), (k, switch))
                self.assertEqual(cells(**{k: DROP, k + "_available": switch})[k], ("unknown", None), (k, switch))

    def test_me(self):
        st = status("me", rich())
        self.assertEqual((st["title"], st["sub"], st["note"], st["stale"]), ("Seated · Pilot", None, None, False))
        self.assertEqual([(s["key"], s["title"], s["tier"], short(s)) for s in st["sections"]], [
            ("vitals", "Vitals", 1, [
                ("health", "Health", "gauge", "health txt", None, None, 1.0), ("oxygen", "Oxygen", "gauge", "oxygen txt", None, None, 1.0),
                ("hunger", "Hunger", "gauge", "hunger txt", None, None, 0.979), ("thirst", "Thirst", "gauge", "thirst txt", None, None, 0.769),
                fig("body_temp", "Body temp", "body_temp txt"), fig("heart_rate", "Heart rate", "heart_rate txt"),
                ("intoxication", "Intoxication", "text", "intoxication txt", None)]),
            ("surroundings", "Surroundings", 1, [
                ("air", "Air", "text", "breathable txt", None), fig("pressure", "Pressure", "pressure txt"),
                fig("ext_temp", "Outside temperature", "ext_temp txt"), fig("radiation", "Radiation", "ambient_radiation txt"),
                fig("gravity", "Gravity", "gravity txt")]),
            ("seat", "Seat", 2, [
                ("state", "State", "text", "Seated", None), ("role", "Role", "text", "Pilot", None),
                ("operator", "Operator mode", "text", "Guns", None), lamp("armistice", "Armistice", "on"),
                fig("crime", "CrimeStat", "2", "warn")])])

    def test_game(self):
        st = status("game", rich(debug_universe_ms=tra.UNIVERSE_MS // 86400000 * 86400000 + (14 * 3600 + 14 * 60 + 7) * 1000))
        self.assertEqual((st["title"], st["sub"], st["note"], st["stale"]), ("In game", None, None, False))
        at = words.clock(tra.GAME_MS / 1000, tvf.TZ)
        self.assertRegex(at, r"^\d{1,2}:\d\d:\d\d [AP]M$")
        self.assertEqual([(s["key"], s["title"], s["tier"], short(s)) for s in st["sections"]], [
            ("client", "Client", 1, [
                fig("fps", "Frame rate", "fps txt"), fig("frame_ms", "Frame time", "frame_ms txt"), fig("main_ms", "Main thread", "main_ms txt"),
                fig("render_ms", "Render thread", "render_ms txt"), fig("gpu_ms", "GPU", "gpu_ms txt"),
                ("vram", "Video memory", "gauge", "vram txt", None, None, 0.82), fig("universe", "Universe clock", "2:14:07 PM"),
                ("state", "State", "text", "In game", None), ("mode", "Mode", "text", "SC_Default", None),
                lamp("menu", "Pause menu", "off", "CLOSED")]),
            ("network", "Network", 2, [fig("ping", "Ping", "ping txt"), fig("loss", "Packet loss", "packet_loss txt"),
                                       fig("received", "Received", "850 kb/s"), fig("sent", "Sent", "64 kb/s")]),
            ("server", "Server", 2, [fig("fps", "Frame rate", "server_fps txt"), fig("min_ms", "Shortest frame", "21.4 ms"),
                                     fig("max_ms", "Longest frame", "96.8 ms"), fig("hitches", "Hitches", "3")]),
            ("stream", "Stream", 2, [fig("sequence", "Game frame", "139,121"), fig("clock", "Game clock", at),
                                     ("last_event", "Last event", "text", "None yet", None),
                                     ("force_feedback", "Force feedback", "text", "Not sent by the game yet", None),
                                     ("events", "Events", "text", "None yet", None)])])
        self.assertEqual(cell(st, "client", "vram")["of"], "of 10,240 MB")


class AbsentAndNotSent(unittest.TestCase):
    """R-E20's other half: an absent message leaves its section (and its part of `free`) out; a value not sent is `?`."""

    def keys(self, name, m):
        st = status(name, m)
        return [s["key"] for s in st["sections"]], st["note"]

    def test_each_absent_message(self):
        ship = ["flight", "doors", "ship", "power", "lamps", "assists", "weapons", "settings"]
        for gone, names in (("flight", ro.FLIGHT_READ), ("doors", ("doors_open", "doors_locked")),
                            ("power", ["power_" + f for f in ro.POWER_FLAGS]), ("lamps", ["warn_" + n for n in ro.LAMP_NAMES]),
                            ("assists", ro.ASSISTS_READ), ("weapons", ro.WEAPONS_READ)):
            m = rich(**{n: DROP for n in names})
            self.assertEqual(self.keys("ship", m), ([k for k in ship if k != gone], None), gone)
            free = payload("combat", m, RIG)["model"]["free"]["sections"]
            self.assertNotIn(gone, [s["key"] for s in free])
        m = rich(**{n: DROP for n in ro.ASSISTS_READ + ro.WEAPONS_READ})
        self.assertNotIn("settings", self.keys("ship", m)[0])
        self.assertEqual(len(sections(status("ship", rich(**{n: DROP for n in ro.WEAPONS_READ})))["settings"]["cells"]), 6)

    def test_no_ship_no_player_no_debug_no_model(self):
        self.assertEqual(self.keys("ship", rich(**FOOT)), ([], "No ship: you are on foot"))
        self.assertEqual(self.keys("ship", rich(**dict(FOOT, locomotion="EVA"))), ([], "No ship: you are in EVA"))
        self.assertEqual(self.keys("me", rich(**{n: DROP for n in ro.PLAYER_READ if n not in ("locomotion",)}))[1], None)
        gone = rich()
        gone.update(vitals=None, surroundings=None, me=None)
        self.assertEqual(self.keys("me", gone), ([], "No reading of you yet"))
        debug = {row[1]: DROP for row in ro.DEBUG + ro.DEBUG_MORE}
        st = status("game", rich(**debug))
        self.assertEqual(([s["key"] for s in st["sections"]], st["note"]), (["client", "stream"], "The game's Debug Info option is off"))
        self.assertEqual([c["k"] for c in st["sections"][0]["cells"]], ["state", "mode", "menu"])
        for name in ("ship", "me", "game"):
            for m in (None, without_stage_e(full())):
                self.assertEqual(status(name, m), {"page": name, "title": None, "sub": None, "stale": False,
                                                   "note": "No readings from the game", "sections": []})
            self.assertIs(status(name, dict(rich(), stale=True))["stale"], True)

    def test_a_value_not_sent(self):
        st = status("ship", rich(boost_reserves_frac=DROP, landed=DROP, warn_radr=DROP, esp=DROP, doors_open=DROP, power_sensors=DROP))
        self.assertEqual((cell(st, "flight", "boost")["text"], cell(st, "flight", "boost")["fill"]), (None, None))
        for sec, k in (("flight", "landed"), ("lamps", "radr"), ("assists", "esp"), ("power", "sensors")):
            self.assertEqual((cell(st, sec, k)["state"], cell(st, sec, k)["text"]), ("unknown", None), k)
        self.assertIsNone(cell(st, "doors", "open")["text"])
        self.assertEqual(st["sub"], "Invented Maker · Spaceship")
        st = status("game", rich(debug_universe_ms=DROP, debug_server_hitches=DROP))
        self.assertEqual((cell(st, "client", "universe")["text"], cell(st, "server", "hitches")["text"]), (None, None))

    def test_a_catalog_text_missing(self):
        m = rich()
        for fid in ro.CIG_IDS:
            cut = dict(m, cig={k: v for k, v in m["cig"].items() if k != fid})
            for name in ("ship", "me", "game"):
                was, now = status(name, m), status(name, cut)
                pairs = [(a, b) for s, t in zip(was["sections"], now["sections"]) for a, b in zip(s["cells"], t["cells"]) if a != b]
                for a, b in pairs:
                    self.assertEqual((a["text"], b), ("%s txt" % fid, dict(a, text=None)))
                self.assertLessEqual(len(pairs), 1)
                if pairs:
                    break
            self.assertEqual(len(pairs), 1, "%s is drawn by one cell" % fid)

    def test_no_max_no_fill(self):
        c = cell(status("me", rich(health_max=DROP, thirst_max=0.0)), "vitals", "health")
        self.assertEqual((c["text"], c["fill"], c["tone"]), ("health txt", None, None))

    def test_texts_off_and_an_unarmed_ship_and_a_preset_without_a_name(self):
        st = status("ship", rich(texts=False, weapons=[]))
        self.assertEqual((st["title"], st["sub"]), ("Drake Golem", "Spaceship · In flight"))
        self.assertEqual(short(sections(st)["weapons"]), [("preset", "Preset", "text", "Preset 1", None), fig("ready", "Ready", "0 of 0")])
        self.assertEqual(sections(st)["weapons"]["more"], 0)

    def test_a_turret_boost_rates_and_words(self):
        st = status("ship", rich(in_turret=True, turret_light_amplification=True, boost_engaged=True))
        self.assertEqual(short(sections(st)["ship"])[-1], lamp("turret_lamp", "Turret light amplification", "on"))
        self.assertEqual((cell(st, "flight", "boost")["tone"], cell(st, "flight", "boost")["mark"]), (None, "ENGAGED"))
        c = cell(status("ship", rich(boost_engaged=True, boost_critical=True)), "flight", "boost")
        self.assertEqual((c["tone"], c["mark"]), ("bad", "CRITICAL"))
        self.assertEqual([views._rate(x) for x in (0, 1, 999_499, 999_500, 1_200_000, None)],
                         ["0 kb/s", "1 kb/s", "999 kb/s", "1.0 Mb/s", "1.2 Mb/s", None])
        self.assertEqual([views._ms_text(x) for x in (0.0, 99.9, 100.0, 1240.0, None)], ["0.0 ms", "99.9 ms", "100 ms", "1,240 ms", None])
        self.assertEqual([views._utc_clock(x) for x in (1000, 43200000, 86399000, 0, None)],
                         ["12:00:01 AM", "12:00:00 PM", "11:59:59 PM", None, None])
        m = rich()
        m["stream"].update(events=dict(m["stream"]["events"], enter_seat=1200, downed=1), last_event="downed", force_feedback=12)
        s = sections(status("game", m))["stream"]
        self.assertEqual([c["text"] for c in s["cells"][2:]], ["Downed", "Sent: 12 samples", "Entered a seat 1,200 · Downed 1"])

    def test_the_weapons_names(self):
        class Ref:
            rows = {"A_B_S1": {"name": "Invented Cannon", "size": 1}, "C": {"name": "Invented Arm", "size": None}, "D": {"name": None}}

            def ship_weapon(self, name):
                return self.rows[name]
        self.assertEqual([views._weapon_label(Ref(), x) for x in ("A_B_S1", "C", "D_S2", None)],
                         ["Invented Cannon S1", "Invented Arm", "D S2", "Weapon"])
        self.assertEqual([views._weapon_label(object(), x) for x in ("A_B_S1", None)], ["A B S1", "Weapon"])

    def test_the_operator_mode_is_the_bands_else_the_streams(self):
        for rig, want in ((RIG, "Guns"), ({"operator": "QTM"}, "Quantum navigation"), ({"operator": "?"}, None), (None, "Mining")):
            self.assertEqual(cell(status("me", rich(operator_mode="MINING"), rig), "seat", "operator")["text"], want, rig)
        self.assertEqual([c["k"] for c in sections(status("me", rich(**FOOT), None))["seat"]["cells"]], ["state", "armistice", "crime"])

    def test_the_stats_panels_limits(self):
        over = dict(debug_ping_ms=300.0, debug_loss_pct=2.0, debug_server_fps=4.0, debug_vram_used_mb=9300)
        st = status("game", rich(**over))
        got = [(cell(st, s, k)["tone"], cell(st, s, k)["mark"]) for s, k in
               (("network", "ping"), ("network", "loss"), ("server", "fps"), ("client", "vram"))]
        self.assertEqual(got, [("bad", "VERY HIGH"), ("warn", "HIGH"), ("bad", "VERY LOW"), ("warn", "NEAR FULL")])
        self.assertEqual(cell(status("game", rich(**over), stats_limits={"ping": {"warn": 400, "bad": 500}}), "network", "ping")["tone"], None)
        self.assertIsNone(cell(status("game", rich(game_state="FRONT_END", **over)), "server", "fps")["tone"], "no server in the menu")


class Tones(unittest.TestCase):
    """R-E9: a cell's tone and its warning come from the one table, at each limit's two edges."""

    MARKS = {"warn": "LOW", "bad": "VERY LOW"}
    CELLS = {w: ("vitals", w) for w in ("oxygen", "health", "body_temp", "hunger", "thirst", "intoxication")}
    CELLS["radiation"] = ("surroundings", "radiation")

    def test_each_limit(self):
        for wid, (name, pairs, extra) in tra.Warnings.LEVELS.items():
            for value, want in pairs:
                m = tra.warned(**dict(extra, **{name: value}))
                mark = {"body_temp": "COLD" if wid == "body_temp" and value < 37 else "HOT", "radiation": {"warn": "HIGH", "bad": "VERY HIGH"}.get(want),
                        "intoxication": None, "missile": None}.get(wid, self.MARKS.get(want)) if want else None
                self.assertEqual(views._limit_tone(wid, m), (want, mark), (wid, value))
                w = ro.Warnings()
                lit = {x["id"]: x["level"] for x in [w.step(m) for _ in range(3)][-1]}
                self.assertEqual(lit.get(wid), want, "what Warnings lights when it is held")
                if wid in self.CELLS:
                    sec, k = self.CELLS[wid]
                    self.assertEqual(cell(status("me", m), sec, k)["tone"], want, (wid, value))

    def test_the_crimestat_is_toned_as_the_bands(self):
        self.assertEqual([cell(status("me", rich(crime_stat=n)), "seat", "crime")["tone"] for n in range(6)],
                         [None, "warn", "warn", "bad", "bad", "bad"])


class Band(unittest.TestCase):
    """R-E19: `readouts.ship.doors` and `.ifcs`."""

    def ship(self, **over):
        return payload("now", full(**over), RIG)["readouts"]["ship"]

    def test_doors(self):
        """The lock state never shows: it stands still per ship, whatever the locks do [seen, Dec 19, 2026]."""
        o = "OPEN"
        for opened, lock, landed, want in (
                ("CLOSED", "LOCKED", False, None), ("OPENED", "LOCKED", False, (o, "warn")), ("CLOSED", "UNLOCKED", False, None),
                ("OPENED", "UNLOCKED", False, (o, "warn")), ("OPENED", "LOCKED", True, (o, None)), ("CLOSED", "UNLOCKED", DROP, None),
                (DROP, "UNLOCKED", False, (None, None)), ("CLOSED", DROP, False, None), ("OPENED", DROP, False, (o, "warn")),
                (DROP, DROP, False, None)):
            want = want and {"text": want[0], "tone": want[1]}
            self.assertEqual(self.ship(doors_open=opened, doors_locked=lock, landed=landed)["doors"], want, (opened, lock, landed))

    def test_ifcs(self):
        """T1083: both lamps show the pilot's switch (the stream's `.enabled`), not whether the assist acts now (`.active`)."""
        def row(safe, limit):
            return [{"k": k, "label": label, "state": s} for k, label, s in (("g_safe", "G-SAFE", safe), ("limit", "LIMIT", limit)) if s]
        for over, want in (({}, ("on", "on")), ({"g_safe_available": False}, ("off", "on")),
                           ({"speed_limiter_available": False}, ("on", "off")),
                           # in a jump, in a boost, with the engines off: G-safe not acting, its switch on
                           ({"g_safe": False}, ("on", "on")), ({"g_safe": DROP}, ("on", "on")),
                           # in a jump the limiter acts with its switch off [seen, Dec 19]
                           ({"speed_limiter": True, "speed_limiter_available": False}, ("on", "off")),
                           ({"g_safe_available": DROP}, (None, "on")), ({"speed_limiter_available": DROP}, ("on", None))):
            self.assertEqual(self.ship(**over)["ifcs"], row(*want), over)
        self.assertIsNone(self.ship(**{n: DROP for n in ro.ASSISTS_READ})["ifcs"])


class Free(unittest.TestCase):
    """R-E15: `free` on the seven views."""

    def test_the_table(self):
        seat, foot = rich(), rich(**FOOT)
        ship, me = sections(status("ship", seat)), sections(status("me", foot, None))
        for view in FREE_VIEWS:
            keys = ["weapons", "lamps", "flight", "doors"] if view == "combat" else ["flight", "doors"]
            self.assertEqual(payload(view, seat, RIG)["model"]["free"], {"stale": False, "sections": [ship[k] for k in keys]}, view)
            for m in (foot, rich(**dict(FOOT, locomotion="EVA"))):
                self.assertEqual(payload(view, m)["model"]["free"],
                                 {"stale": False, "sections": [me["vitals"], me["surroundings"]]}, view)
            self.assertIs(payload(view, dict(seat, stale=True), RIG)["model"]["free"]["stale"], True)
            self.assertIsNone(payload(view, dict(foot, vitals=None))["model"]["free"], "neither")
            for m in (None, without_stage_e(seat)):
                self.assertNotIn("free", payload(view, m, RIG)["model"])
        for view in OTHER_VIEWS:
            self.assertNotIn("free", payload(view, seat, RIG)["model"], view)
        for name in ("ship", "me", "game"):
            self.assertNotIn("free", views.model(ctx_of(seat), name))


class GameTexts(unittest.TestCase):
    """R-E5: the game's texts at the Ship page's title, its sub's maker and the preset's cell (Combat's `free` too)."""

    def test_each_at_its_place_and_nowhere_else(self):
        m = tf.sampled(tra.canary_reader())
        texts = (tra.SHIP_C, tra.MAKER_C, tra.PRESET_C)
        never = ("CanarySeat", tra.ID_A, tra.ID_B) + tf.PRIVATE_CANARIES
        st = status("ship", m)
        self.assertEqual(st["title"], tra.SHIP_C)
        self.assertTrue(st["sub"].startswith(tra.MAKER_C + " · "))
        self.assertEqual(cell(st, "weapons", "preset")["text"], tra.PRESET_C)
        self.assertEqual(sum(json.dumps(st).count(w) for w in texts), 3)
        for name in ("me", "game"):
            self.assertFalse([w for w in texts + never if w in json.dumps(status(name, m))], name)
        for view in FREE_VIEWS + OTHER_VIEWS:
            p = payload(view, m, RIG)
            if view == "combat":
                preset = p["model"]["free"]["sections"][0]["cells"][0]
                self.assertEqual(preset.pop("text"), tra.PRESET_C)
            self.assertFalse([w for w in texts + never if w in json.dumps(p)], view)
            self.assertFalse([w for w in texts + never + ("CanaryWeaponYew",) if w in json.dumps(service.page_projection(p))], view)


NOW_FOR_LIMITS = 1797000000.0


class TheLimitsReachThePage(unittest.TestCase):
    """Plan T1049 7.3: the Game page judges by the pairs the user set in the stats pop-up (board and service's wiring)."""

    def test_the_boards_hint_is_the_views_limits(self):
        from scdash import board
        from scdash.state import State
        seen = []
        real = views.Ctx

        class Seen(real):
            def __setattr__(self, k, v):
                if k == "stats_limits" and v is not None:
                    seen.append(v)
                real.__setattr__(self, k, v)
        pair = {"ping": {"warn": 400, "bad": 500}}
        with mock.patch.object(views, "Ctx", Seen):
            board.build(State(), now=NOW_FOR_LIMITS, hints={"stats_limits": pair})
            self.assertEqual(seen, [pair])
            board.build(State(), now=NOW_FOR_LIMITS, hints={})
            self.assertEqual(seen, [pair])


if __name__ == "__main__":
    if "--digests" in sys.argv[1:]:
        print(json.dumps(digests(), indent=1))
    else:
        unittest.main()
