"""Stage K4 (plan T781 §4.6, §4.7; KY-M1 to KY-M11, KY-F1 to KY-F3): the keys beside each strip row,
the keyboard-only list and the hands block, on invented lists (`a_list`). The service's side of the
step (KY-F1 to KY-F3) runs the step's own stand-in (test_actions_step's StepFiles)."""
import json
import os
import types
import unittest

import scdash_testlib as lib
from scdash import actions, board, keys as K, rules, service, views
from scdash.state import State
from test_actions_step import StepFiles

HAND, BODY = "weapon_attach_hand_right", "utility_attach_1"
TOOLS = [{"class": "grin_tractor_01", "family": "tractor", "name": "MaxLift Tractor Beam"},
         {"class": "grin_multitool_01", "family": "other", "name": "Pyro RYT Multi-Tool", "heads": [
             {"class": "grin_multitool_01_tractorbeam", "family": "tractor", "name": "TruHold Attachment"},
             {"class": "grin_multitool_01_mining", "family": "mining", "name": "OreBit Attachment"}]},
         {"class": "grin_multitool_01_default_salvage_repair", "family": "salvage_repair", "name": "Pyro RYT Multi-Tool",
          "heads": [{"class": "grin_multitool_01_mining", "family": "mining", "name": "OreBit Attachment"}]}]


def kb(raw, *parts, **kw):
    return dict({"dev": "kb", "raw": raw, "parts": list(parts), "src": "stock"}, **kw)


def pad(raw, *parts, **kw):
    return dict({"dev": "pad", "raw": raw, "parts": list(parts), "src": "stock"}, **kw)


def entry(m, i, label, *inputs, act="press"):
    return {"map": m, "id": i, "label": label, "act": act, "inputs": list(inputs)}


def a_list(extra_n=1, build="4.10.201.48085", game_read=True, lists=True):
    """An invented actions list: three groups, the activation tags, and a `lists` block."""
    acts = [{"id": "v_increase_mining_throttle", "label": "Increase Mining Laser Power", "act": "press",
             "inputs": [{"dev": "mouse", "raw": "mwheel_up", "parts": ["Mouse wheel up"], "src": "stock"}]},
            {"id": "v_toggle_mining_laser_fire", "label": "Fire Mining Laser (Toggle)", "act": "tap",
             "inputs": [{"dev": "mouse", "raw": "mouse1", "parts": ["Left mouse button"], "src": "user",
                         "was": [{"raw": "mouse2", "parts": ["Right mouse button"]}]},
                        {"dev": "pad", "src": "user", "cleared": True, "was": [{"raw": "a", "parts": ["A"]}]},
                        {"dev": "kb", "raw": "f", "parts": ["F"], "src": "stock", "mode": "delayed_press"}]}]
    mining = [entry("spaceship_mining", "x%d" % k, "Mining extra %d" % k, kb("lalt+%d" % (k % 10), "Left Alt", str(k % 10)))
              for k in range(extra_n)]
    doc = {"_meta": {"schema": 1, "generated": "2026-12-14", "game_read": game_read,
                     "build": {"version": build, "branch": "b", "change": "1", "date": "d"},
                     "activation": {"tap": {"tag": "tap"}, "press": {"tag": ""}, "delayed_press": {"tag": "hold"}}},
           "groups": [{"id": "spaceship_mining", "modes": {"live": ["mining"], "dead": ["combat"], "unknown": []},
                       "actions": acts},
                      {"id": "spaceship_targeting", "modes": {"live": ["combat"], "dead": ["mining"], "unknown": []},
                       "actions": []}],
           "lists": {"activities": {
               "mining": {"total": extra_n + 1, "items": [entry("spaceship_targeting", "v_dead", "Dead in mining",
                                                                 kb("t", "T"))] + mining},
               "combat": {"total": 1, "items": [entry("spaceship_targeting", "v_live", "Live in combat", kb("t", "T"))]},
               "travel": {"total": 1, "items": [entry("spaceship_targeting", "v_any", "Travel row", kb("y", "Y"))]}},
               "contexts": {
                   "foot": {"title": "On foot", "total": 3, "items": [
                       entry("player", "jump", "Jump", kb("space", "Space"), pad("a", "A")),
                       entry("player", "crouch", "Crouch", kb("c", "C")),
                       entry("player", "attack1", "Firearm - Attack", {"dev": "mouse", "raw": "mouse1", "parts": ["Left mouse button"], "src": "stock"}, pad("triggerr_btn", "RT"))]},
                   "ground": {"title": "Ground vehicle", "total": 1, "items": [entry("vehicle_driver", "v_brake", "Brake", kb("space", "Space"))]},
                   "tool.tractor": {"title": "Tractor beam", "total": 2, "items": [
                       entry("tractor_beam", "rot", "Rotate the held object", kb("r", "R"), act="tap"),
                       entry("tractor_beam", "inc", "Tractor Beam - Increase Distance", pad("shoulderr", "RB"),
                             {"dev": "mouse", "raw": "mwheel_up", "parts": ["Mouse wheel up"], "src": "stock"})]},
                   "tool.mining": {"title": "Mining attachment", "total": 0, "items": []},
                   "tool.other": {"title": "Multi-tool", "total": 0, "items": []}},
               "tools": TOOLS} if lists else None}
    return json.dumps(doc).encode("utf-8")


def snap(**kw):
    return K.parse(a_list(**kw))


STRIP = [{"where": "Trigger", "what": "fire laser", "status": None,
          "parts": [{"what": "fire laser", "actions": [["spaceship_mining", "v_toggle_mining_laser_fire"]]}]},
         {"where": "Rocker up / down", "what": "pwr + · pwr -", "status": "flown",
          "parts": [{"what": "pwr +", "actions": [["spaceship_mining", "v_increase_mining_throttle"]]},
                    {"what": "pwr -", "actions": [["spaceship_mining", "v_missing_from_the_list"]]}]}]
BASE = {"mode": "mining", "title": "Mining mode", "items": [{k: i[k] for k in ("where", "what", "status")} for i in STRIP]}


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


class Context(unittest.TestCase):
    """§4.6's table, every row (KY-M1, KY-M2, KY-M7, KY-M11)."""

    def ctx(self, seat=None, eva=None, health="ok", type_=None, ground=False, held=None, now=1000.0, strip=True):
        return K.context(seat, eva, health, type_, ground, held, now, TOOLS, strip)

    def held(self, cls="grin_tractor_01", head=None, t=900.0):
        return {"class": cls, "id": "1", "t": t, "head": head}

    def test_ky_m1_ground(self):
        self.assertEqual(self.ctx("pilot", type_="GROUND")[0], "ground")                 # the type alone
        self.assertEqual(self.ctx("pilot", ground=True)[0], "ground")                    # a class the table calls one, no type
        self.assertEqual(self.ctx("pilot", type_="GROUND", ground=False)[0], "ground")   # a class the table does not know
        self.assertEqual(self.ctx("seat", type_="GROUND")[0], "rig")                     # a gunner there
        self.assertEqual(self.ctx("seat", type_="GROUND", strip=False)[0], "none")
        self.assertEqual(self.ctx("pilot", type_="GRAVLEV")[0], "rig")                   # GRAVLEV and BOAT are not ground
        self.assertEqual(self.ctx("pilot", type_="SPACESHIP")[0], "rig")                 # the pilot of a ship

    def test_ky_m2_tool(self):
        self.assertEqual(self.ctx("foot", held=self.held())[:2], ("tool", "tractor"))      # on foot with a MaxLift
        self.assertEqual(self.ctx(None, held=self.held())[:2], ("tool", "tractor"))        # the stream off, a tool held
        self.assertEqual(self.ctx("pilot", type_="GROUND", held=self.held())[0], "ground")  # ground wins
        self.assertEqual(self.ctx("seat", held=self.held())[0], "rig")                     # a seat stows the hand
        self.assertEqual(self.ctx("foot", held=self.held(t=1000.0 - 1800))[0], "tool")     # 1,800 s still counts
        self.assertEqual(self.ctx("foot", held=self.held(t=1000.0 - 1801))[0], "foot")     # 1,801 s: the next row
        self.assertEqual(self.ctx("foot", held=self.held("grin_tractor_01_mag"))[0], "foot")   # exact class only
        self.assertEqual(self.ctx("foot", held=self.held("drink_bottle_01"))[0], "foot")

    def test_ky_m7_multi_tool(self):
        w, fam, tool = self.ctx("foot", held=self.held("grin_multitool_01", "grin_multitool_01_tractorbeam"))
        self.assertEqual((w, fam, tool[1:]), ("tool", "tractor", ("Pyro RYT Multi-Tool", "TruHold Attachment")))
        w, fam, tool = self.ctx("foot", held=self.held("grin_multitool_01"))
        self.assertEqual((w, fam, tool[2]), ("tool", "other", None))
        self.assertEqual(self.ctx("foot", held=self.held("grin_multitool_01", "grin_multitool_01_nope"))[1], "other")
        self.assertEqual(self.ctx("foot", held=self.held("grin_multitool_01_default_salvage_repair"))[1], "salvage_repair")
        self.assertIsNone(K.tool_family("grin_multitool_01_tractorbeam", None, TOOLS))     # a head is never a tool

    def test_ky_m11_foot_and_none(self):
        self.assertEqual(self.ctx("foot", eva=False)[0], "foot")
        self.assertEqual(self.ctx("foot", eva=True, strip=False)[0], "none")       # EVA with nothing held
        self.assertEqual(self.ctx("foot", health="downed", strip=False)[0], "none")
        self.assertEqual(self.ctx("foot", health="dead", strip=False)[0], "none")
        self.assertEqual(self.ctx(None, strip=False)[0], "none")                    # no stream model
        self.assertEqual(self.ctx(None, strip=True)[0], "rig")


class Strip(unittest.TestCase):
    """A view's `controls` (KY-M4, KY-M5, KY-M6, KY-M8)."""

    def test_ky_m4_inputs_changed_cleared_tag(self):
        c = K.controls_block(BASE, STRIP, "mining", snap(), "ok")
        fire = c["items"][0]["parts"][0]["actions"][0]
        self.assertEqual((fire["label"], fire["tag"]), ("Fire Mining Laser (Toggle)", "tap"))
        self.assertEqual(fire["inputs"], [
            {"dev": "mouse", "parts": ["Left mouse button"], "tag": "tap", "changed": True, "shared": False,
             "was": [["Right mouse button"]]},
            {"dev": "pad", "cleared": True, "changed": True, "was": [["A"]]},
            {"dev": "kb", "parts": ["F"], "tag": "hold", "changed": False, "shared": False}])
        self.assertEqual(c["items"][1]["parts"][1], {"what": "pwr -", "actions": []})   # not in the list: left out
        for i, it in enumerate(c["items"]):                                              # today's keys unmoved
            self.assertEqual({k: it[k] for k in ("where", "what", "status")}, BASE["items"][i])

    def test_ky_m4_shared(self):
        s = snap()
        s.acts[("spaceship_mining", "v_increase_mining_throttle")]["inputs"].append(kb("f", "F"))   # F twice now
        c = K.controls_block(BASE, STRIP, "mining", s, "ok")
        inc = c["items"][1]["parts"][0]["actions"][0]["inputs"]
        self.assertEqual([x["shared"] for x in inc], [False, True])
        self.assertTrue(c["items"][0]["parts"][0]["actions"][0]["inputs"][2]["shared"])
        self.assertNotIn("_raw", json.dumps(c))
        one = K.parse(a_list())                       # one action holding one key twice is not shared
        one.acts[("spaceship_mining", "v_increase_mining_throttle")]["inputs"].append(
            {"dev": "mouse", "raw": "mwheel_up", "parts": ["Mouse wheel up"], "src": "stock"})
        c = K.controls_block(BASE, STRIP, "mining", one, "ok")
        self.assertEqual([x["shared"] for x in c["items"][1]["parts"][0]["actions"][0]["inputs"]], [False, False])

    def test_ky_m5_extra_cut_and_dead_maps(self):
        c = K.controls_block(BASE, STRIP, "mining", snap(extra_n=23), "ok")
        self.assertEqual((len(c["extra"]["items"]), c["extra"]["total"]), (16, 23))   # the dead entry left out
        self.assertNotIn("Dead in mining", [x["what"] for x in c["extra"]["items"]])
        self.assertEqual(c["extra"]["title"], "Keyboard and mouse only")
        c = K.controls_block(dict(BASE, mode="combat"), STRIP, "combat", snap(), "ok")
        self.assertEqual([x["what"] for x in c["extra"]["items"]], ["Live in combat"])
        c = K.controls_block(dict(BASE, mode="travel"), STRIP, "travel", snap(), "ok")   # no operator mode
        self.assertEqual(c["extra"]["total"], 1)
        c = K.controls_block(dict(BASE, mode="salvage"), STRIP, "salvage", snap(), "ok")  # no list: null
        self.assertIsNone(c["extra"])

    def test_ky_m6_words(self):
        s = snap()
        self.assertEqual(K.keys_word(None), "none")
        self.assertEqual(K.keys_word(s, "4.10.201.48085"), "ok")
        self.assertEqual(K.keys_word(s, "4.11.0.1"), "old")
        self.assertEqual(K.keys_word(s, None), "ok")                       # the installed build not known
        self.assertEqual(K.keys_word(snap(game_read=False)), "old")
        self.assertEqual(K.keys_word(s, None, [1, 2], [1, 3], True), "old")
        self.assertEqual(K.keys_word(s, None, None, None, True), "ok")     # missing then, missing now
        self.assertEqual(K.keys_word(s, None, [1, 2], None, False), "ok")  # no record of it: not judged
        c = K.controls_block(BASE, STRIP, "mining", None, "none")
        self.assertEqual((c["keys"], c["extra"]), ("none", None))
        self.assertEqual([i["parts"] for i in c["items"]], [None, None])
        self.assertEqual([{k: i[k] for k in ("where", "what", "status")} for i in c["items"]], BASE["items"])
        self.assertEqual(K.controls_block(BASE, STRIP, "mining", snap(), "old")["keys"], "old")
        self.assertIsNone(K.parse(b"not json"))
        self.assertIsNone(K.parse(None))

    def test_ky_m8_every_string_is_the_lists_or_the_services(self):
        raw = a_list(extra_n=3)
        listed = set(strings(json.loads(raw)))
        own = {"mode", "title", "items", "where", "what", "status", "parts", "actions", "label", "tag", "inputs",
               "dev", "changed", "shared", "was", "cleared", "axis", "keys", "extra", "total", "context", "since_s",
               "name", "head", "groups", "ok", "On the controller", "Keyboard and mouse only", "Mining mode"}
        own |= set(K.CONTEXTS) | set(K.DEVS) | {"fire laser", "pwr + · pwr -", "pwr +", "pwr -", "Trigger",
                                               "Rocker up / down", "flown"}
        s = K.parse(raw)
        held = {"class": "grin_multitool_01", "id": "900000000021", "t": 990.0, "head": "grin_multitool_01_mining"}
        _, fam, tool = K.context("foot", False, "ok", None, False, held, 1000.0, s.lists["tools"])
        blocks = [K.controls_block(BASE, STRIP, "mining", s, "ok"), K.hands_block("tool", s, "ok", tool, fam, 10, None),
                  K.hands_block("foot", s, "ok")]
        for b in blocks:
            for x in strings(b):
                self.assertTrue(x in listed or x in own, x)
            self.assertNotIn("900000000021", json.dumps(b))
            self.assertNotIn("grin_", json.dumps(b))


class Hands(unittest.TestCase):
    """The top-level `hands` block (§4.7)."""

    def test_rig_and_none_are_all_null(self):
        for w in ("rig", "none"):
            self.assertEqual(K.hands_block(w, snap(), "ok"), K.hands_none(w))
            self.assertEqual(set(K.hands_none(w).values()) - {w}, {None})

    def test_foot_groups_pad_first(self):
        h = K.hands_block("foot", snap(), "ok")
        self.assertEqual((h["title"], h["name"], h["head"], h["since_s"], h["total"]), ("On foot", None, None, None, 3))
        self.assertEqual([g["title"] for g in h["groups"]], ["On the controller", "Keyboard and mouse only"])
        self.assertEqual([x["what"] for x in h["groups"][0]["items"]], ["Jump", "Firearm - Attack"])
        self.assertEqual([x["dev"] for x in h["groups"][0]["items"][0]["inputs"]], ["pad", "kb"])
        self.assertEqual([x["dev"] for x in h["groups"][0]["items"][1]["inputs"]], ["pad", "mouse"])

    def test_tool_name_head_since_and_shared(self):
        s = snap()
        held = {"class": "grin_tractor_01", "id": "1", "t": 958.0, "head": None}
        w, fam, tool = K.context("foot", False, "ok", None, False, held, 1000.0, s.lists["tools"])
        h = K.hands_block(w, s, "ok", tool, fam, K.held_age(held, 1000.0), None)
        self.assertEqual((h["context"], h["title"], h["name"], h["head"], h["since_s"], h["total"]),
                         ("tool", "Tractor beam", "MaxLift Tractor Beam", None, 42, 2))
        self.assertEqual([g["title"] for g in h["groups"]], ["On the controller", "Keyboard and mouse only"])
        self.assertEqual(h["groups"][1]["items"][0]["tag"], "tap")

    def test_cut_at_sixteen_over_both_groups(self):
        s = snap()
        items = s.lists["contexts"]["foot"]["items"]
        items[:] = [entry("player", "p%d" % k, "Pad %d" % k, pad("b%d" % k, "B")) for k in range(10)] + \
                   [entry("player", "k%d" % k, "Key %d" % k, kb("k%d" % k, "K")) for k in range(10)]
        h = K.hands_block("foot", s, "ok")
        self.assertEqual(([len(g["items"]) for g in h["groups"]], h["total"]), ([10, 6], 20))

    def test_no_list(self):
        h = K.hands_block("foot", None, "none")
        self.assertEqual((h["context"], h["title"], h["keys"], h["groups"], h["total"]), ("foot", "On foot", "none", None, None))
        h = K.hands_block("ground", snap(lists=False), "ok", name="Anvil HM6 Ballista")
        self.assertEqual((h["title"], h["name"], h["keys"], h["groups"]), ("Ground vehicle", "Anvil HM6 Ballista", "none", None))

    def test_the_failed_payloads_carry_none(self):
        b = service.fallback_board(types.SimpleNamespace(plan=None, notice=None), ValueError())
        self.assertEqual(b["hands"], K.hands_none())
        rest, hands = service._lift_hands({"view": 1, "hands": K.hands_none("rig")})
        self.assertEqual((rest, hands["context"]), ({"view": 1}, "rig"))
        self.assertEqual(service._lift_hands({"view": 1})[1], K.hands_none())


NOW = 1765700000.0          # Dec 2025: a time every date function can word


def readout(seat, cls=None, type_=None, eva=False):
    ship = {"class": cls, "type": type_} if seat in ("pilot", "seat") else None
    return {"seat": seat, "eva": eva, "balance": None, "stale": False, "seat_entries": 0, "ship": ship}


class TheBoard(unittest.TestCase):
    """board.build: `hands` in the payload, a view's `controls` null off the rig (KY-M3), and the `ctx`
    lines of a walk up, a draw, a stow and a seat (KY-M9)."""

    def setUp(self):
        self.st = State(lib.NAMES)
        self.st.session["game"] = "in_game"
        self.keys = {"snap": snap(), "word": "ok"}

    def build(self, ro, view="mining", game_running=True):
        """The payload's `hands` (board.build) and the view's `controls` as the view would make them
        (views.Ctx as board.build makes it, `ctx.hands` set first)."""
        p = board.build(self.st, now=NOW, readouts=ro, keys=self.keys, game_running=game_running)
        ctx = views.Ctx(self.st, None, rules.Facts(self.st, None, game_running, ro), NOW)
        ctx.keys = self.keys
        ctx.hands = views.hands(ctx, view)
        self.assertEqual(ctx.hands, p["hands"] if p["view"]["name"] in views.STRIP_VIEWS or ctx.hands["context"] != "rig"
                         else dict(p["hands"], context="rig"))
        return dict(p, model={"controls": views.controls(ctx, view)}, hands=ctx.hands)

    def test_ky_m3_controls_null_off_the_rig(self):
        p = self.build(readout("foot"))
        self.assertEqual(p["hands"]["context"], "foot")
        self.assertIsNone(p["model"]["controls"])
        self.st.held = {"class": "grin_tractor_01", "id": "1", "t": NOW - 10, "head": None}
        p = self.build(readout("foot"))
        self.assertEqual((p["hands"]["context"], p["hands"]["since_s"]), ("tool", 10))
        self.assertIsNone(p["model"]["controls"])
        p = self.build(readout("pilot", "ANVL_Ballista"))             # the table calls it a ground vehicle
        self.assertEqual((p["hands"]["context"], p["hands"]["name"]), ("ground", "Anvil HM6 Ballista"))
        self.assertIsNone(p["model"]["controls"])
        p = self.build(readout("pilot", "XNAA_SanTokYai", "SPACESHIP"))
        self.assertEqual(p["hands"]["context"], "rig")
        self.assertEqual(p["model"]["controls"]["keys"], "ok")
        self.assertIsNotNone(p["next_change_ms"])

    def test_no_tool_while_the_game_is_not_running(self):
        self.st.held = {"class": "grin_tractor_01", "id": "1", "t": NOW - 10, "head": None}
        p = self.build(readout("foot"), game_running=False)
        self.assertNotEqual(p["hands"]["context"], "tool")

    def test_ky_m9_ctx_lines(self):
        lines = []
        stub = types.SimpleNamespace(reader=types.SimpleNamespace(state=self.st), _keys_pack=self.keys, _ctx_last=None,
                                     _rec_emit=lambda k, f: lines.append((k, f)))
        held = {"class": "grin_tractor_01", "id": "1", "t": NOW - 10, "head": None}
        walk = [(None, readout("foot")), (held, readout("foot")), (held, readout("foot")),
                (None, readout("foot")), (None, readout("pilot", "XNAA_SanTokYai", "SPACESHIP"))]
        seen = []
        for held, ro in walk:
            self.st.held = held
            p = self.build(ro)
            seen.append(p["hands"]["context"])
            service.Service._rec_ctx(stub, p)
        self.assertEqual(seen, ["foot", "tool", "tool", "foot", "rig"])
        self.assertEqual(lines, [("ctx", {"c": "foot", "f": None}), ("ctx", {"c": "tool", "f": "tractor"}),
                                 ("ctx", {"c": "foot", "f": None}), ("ctx", {"c": "rig", "f": None})])


class Refresh(StepFiles):
    """KY-F1 to KY-F3: the saved profile and the hand table are inputs of the step."""

    def test_ky_f1_build_on_a_change_keep_otherwise(self):
        self.built()
        n = len(self.calls())
        self.run_step()
        self.assertEqual(len(self.calls()), n)                                     # kept
        for change in (lambda: self.saved.write_text("<ActionMaps/>\n", encoding="utf-8"),
                       lambda: self.lists.write_text('{"tools": []}\n', encoding="utf-8")):
            self.plan(copy=self.give(lib_list()))
            change()
            self.run_step()
            self.assertEqual(len(self.calls()), n + 1, "built again")
            n += 1
            self.assertEqual(self.record()["inputs"], self.stats())

    def test_ky_f1_a_record_from_before_k4_builds(self):
        self.built()
        rec = self.record()
        rec["inputs"] = {k: v for k, v in rec["inputs"].items() if k in actions.OLD_INPUTS}
        service.write_json(self.recordfile, rec)
        self.assertIsNotNone(actions.read_record(self.recordfile))            # still a record
        n = len(self.calls())
        self.plan(copy=self.give(lib_list()))
        self.run_step()
        self.assertEqual(len(self.calls()), n + 1)

    def test_ky_f2_f3_once_after_the_game_never_while_it_runs(self):
        alive = [False]
        s = self.step()
        s._game = lambda: alive[0]
        self.plan(copy=self.give(lib_list()))
        s.start()
        s.thread.join(30)
        n = len(self.calls())
        self.assertFalse(s.saved_changed())
        self.saved.write_text("<ActionMaps/>\n", encoding="utf-8")
        self.assertTrue(s.saved_changed())
        alive[0] = True
        self.assertFalse(s.rerun())                                                # KY-F3
        alive[0] = False
        self.assertTrue(s.rerun())                                                 # KY-F2
        s.thread.join(30)
        self.assertEqual(len(self.calls()), n + 1)
        self.assertFalse(s.saved_changed())
        self.assertTrue(s.rerun())                                                 # nothing changed: kept, no child
        s.thread.join(30)
        self.assertEqual(len(self.calls()), n + 1)

    def test_ky_f2_the_service_reruns_only_on_a_change(self):
        calls = []
        step = types.SimpleNamespace(saved_changed=lambda: changed[0], rerun=lambda: calls.append(1) or True)
        changed = [False]
        stub = types.SimpleNamespace(_actions=step, game_running=False, log=self.log, _error=self.error)
        service.Service._keys_after_game(stub)
        changed[0] = True
        stub.game_running = True
        service.Service._keys_after_game(stub)                                     # KY-F3
        stub.game_running = False
        service.Service._keys_after_game(stub)
        self.assertEqual(calls, [1])


def lib_list():
    import test_actions_step as T
    return T.a_list()


if __name__ == "__main__":
    unittest.main()
