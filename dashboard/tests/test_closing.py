"""The closing state's fold (plan T539 §5.4, K1-R6, K1-R7): `scdash/closing.py`.

One test per rule of `take` (1 to 8), the three cases of "Times", `base`, `load`, `merge`, and hostile
input. Every figure is invented.
"""
import scdash_testlib  # noqa: F401  (the browser tripwire and the service fence)
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scdash import closing, recorder  # noqa: E402

NAME = "run-2026-12-09T19-26-51-963Z.jsonl"


def L(k, t, **kw):
    return dict({"t": t, "m": t - 1000, "k": k}, **kw)


def fold(*lines, base=None):
    return closing.fold(lines, base=base, name=NAME)


class Rule1NotALine(unittest.TestCase):
    def test_lines_without_a_dict_an_int_time_or_a_str_kind_are_ignored(self):
        c = closing.Closing()
        c.take(L("tel", 1000, r={"balance_auec": 250000}))
        for bad in (None, [], "x", 5, {"t": "1", "k": "tel"}, {"t": True, "k": "end"}, {"t": 1.5e3, "k": "end"},
                    {"t": 2 ** 70, "k": "end"}, {"t": -1, "k": "end"}, {"t": 3000, "k": 7}, {"t": 3000}):
            c.take(bad)
        self.assertEqual(c.items(), {"balance_auec": {"v": 250000, "t": 1000}})
        self.assertIsNone(c.recording()["end"])

    def test_any_other_line_moves_last_t(self):
        c = fold(L("tel", 1000, r={"balance_auec": 250000}), L("sync", 4000))
        self.assertEqual(c.items()["balance_auec"]["t"], 4000)


class Rule2Head(unittest.TestCase):
    def test_a_head_sets_start_and_tz_and_stops_what_held_at_the_old_last_t(self):
        c = fold(L("head", 1000, tz="-08:00"), L("tel", 2000, r={"health": 100.0}), L("sync", 3000),
                 L("head", 9000, tz=5))
        self.assertEqual(c.items(), {"health": {"v": 100.0, "t": 3000}})
        self.assertEqual(c.recording()["start"], 9000)
        self.assertEqual(c.recording()["tz"], "-08:00")       # a tz that is not a text changes nothing

    def test_a_head_runs_again_after_game_gone(self):
        c = fold(L("svc", 1000, what="game gone"), L("head", 2000), L("tel", 3000, r={"decoys": 4}))
        self.assertEqual(c.items()["decoys"], {"v": 4, "t": 3000})


class Rule3Tel(unittest.TestCase):
    def test_r_null_stops_every_reading_and_no_page_item(self):
        c = fold(L("tel", 1000, r={"health": 100.0, "decoys": 4}), L("page", 1000, where="Levski"),
                 L("tel", 2000, r=None), L("sync", 5000))
        self.assertEqual(c.items(), {"health": {"v": 100.0, "t": 2000}, "decoys": {"v": 4, "t": 2000},
                                     "page.where": {"v": "Levski", "t": 5000}})

    def test_full_stops_the_readings_it_does_not_name(self):
        c = fold(L("tel", 1000, r={"health": 100.0, "decoys": 4}), L("tel", 2000, full=1, r={"health": 90.0}),
                 L("sync", 3000))
        self.assertEqual(c.items(), {"health": {"v": 90.0, "t": 3000}, "decoys": {"v": 4, "t": 2000}})

    def test_full_true_is_not_full(self):
        c = fold(L("tel", 1000, r={"health": 100.0, "decoys": 4}), L("tel", 2000, full=True, r={"health": 90.0}))
        self.assertEqual(c.items()["decoys"], {"v": 4, "t": 2000})       # still held, at last_t
        self.assertEqual(c._cur.get("decoys"), 4)

    def test_null_stops_a_name_a_value_holds_and_bad_names_and_values_are_ignored(self):
        c = fold(L("tel", 1000, r={"health": 100.0, "decoys": 4}),
                 L("tel", 2000, r={"decoys": None, "health": [1], "page.where": "X", "x" * 161: 1, "ok": "y" * 121,
                                   "o.actor.vitals.heart_rate": 72.5}),
                 L("sync", 3000))
        self.assertEqual(c.items(), {"health": {"v": 100.0, "t": 3000}, "decoys": {"v": 4, "t": 2000},
                                     "o.actor.vitals.heart_rate": {"v": 72.5, "t": 3000}})

    def test_tel_is_not_taken_while_not_running(self):
        c = fold(L("svc", 1000, what="game gone"), L("tel", 2000, r={"balance_auec": 1}))
        self.assertEqual(c.items(), {})


class Rule4Page(unittest.TestCase):
    def test_only_the_page_items_as_page_names_full_stops_what_is_not_carried(self):
        c = fold(L("page", 1000, where="Levski", ship="Drake Golem", balance=True, band={"fuel": "97%"}, alerts=["a:bad"]),
                 L("page", 2000, full=1, ship="Drake Golem"), L("page", 3000, ship=None, state={"x": 1}), L("sync", 4000))
        self.assertEqual(c.items(), {"page.where": {"v": "Levski", "t": 2000},
                                     "page.ship": {"v": "Drake Golem", "t": 3000}})


class Rule5GameGone(unittest.TestCase):
    def test_game_gone_stops_all_and_the_tails_no_game_page_changes_nothing(self):
        c = fold(L("head", 500), L("page", 1000, state="In flight", where="Levski"),
                 L("tel", 1000, r={"balance_auec": 250000}),
                 L("svc", 2000, what="game gone"),
                 L("page", 3000, full=1, state="No game running", where=None), L("tel", 3000, r=None),
                 L("end", 9000, why="tail over"))
        it = c.items()
        self.assertEqual(it["page.state"], {"v": "In flight", "t": 2000})
        self.assertEqual(it["page.where"], {"v": "Levski", "t": 2000})
        self.assertEqual(it["balance_auec"], {"v": 250000, "t": 2000})
        self.assertEqual(c.recording(), {"name": NAME, "start": 500, "tz": None, "game_gone": 2000, "end": 9000,
                                         "why": "tail over"})


class Rule6Running(unittest.TestCase):
    def test_game_appeared_and_service_started_run_the_fold_again(self):
        for word in ("game appeared", "service started"):
            c = fold(L("svc", 1000, what="game gone"), L("svc", 2000, what=word), L("tel", 3000, r={"decoys": 4}))
            self.assertEqual(c.items(), {"decoys": {"v": 4, "t": 3000}}, word)
        c = fold(L("svc", 1000, what="game gone"), L("svc", 2000, what="rig"), L("tel", 3000, r={"decoys": 4}))
        self.assertEqual(c.items(), {})


class Rule7End(unittest.TestCase):
    def test_end_stops_all_and_says_end_and_why(self):
        c = fold(L("tel", 1000, r={"decoys": 4}), L("end", 2000, why="service stopped"))
        self.assertEqual(c.items(), {"decoys": {"v": 4, "t": 2000}})
        self.assertEqual((c.recording()["end"], c.recording()["why"]), (2000, "service stopped"))
        c = fold(L("end", 2000, why=7))
        self.assertIsNone(c.recording()["why"])


class Rule8OtherKinds(unittest.TestCase):
    def test_other_kinds_change_nothing_but_last_t(self):
        c = fold(L("tel", 1000, r={"decoys": 4}), L("btn", 2000, d="MTQ", b=5, v=1), L("rule", 3000, take="x"),
                 L("weird", 4000, r={"decoys": 9}))
        self.assertEqual(c.items(), {"decoys": {"v": 4, "t": 4000}})


class Times(unittest.TestCase):
    def test_current_at_the_quit_is_the_game_gone_mark(self):
        c = fold(L("tel", 1000, r={"balance_auec": 250000}), L("svc", 7000, what="game gone"), L("end", 9000))
        self.assertEqual(c.items()["balance_auec"]["t"], 7000)

    def test_gone_earlier_is_the_line_that_took_it_away(self):
        c = fold(L("tel", 1000, r={"fuel_hydrogen_frac": 0.974}), L("tel", 4000, r={"fuel_hydrogen_frac": None}),
                 L("svc", 7000, what="game gone"))
        self.assertEqual(c.items()["fuel_hydrogen_frac"], {"v": 0.974, "t": 4000})

    def test_cut_short_is_the_files_last_line_and_at_overrides(self):
        c = fold(L("tel", 1000, r={"balance_auec": 250000}), L("sync", 61000))
        self.assertEqual(c.items()["balance_auec"]["t"], 61000)
        self.assertEqual(c.items(at=70000)["balance_auec"]["t"], 70000)
        self.assertEqual(c.recording()["end"], None)


class Base(unittest.TestCase):
    def test_base_items_carry_forward_until_seen_again(self):
        base = {"balance_auec": {"v": 100, "t": 50}, "decoys": {"v": 2, "t": 60}, "bad": {"v": [1], "t": 1}}
        c = fold(L("head", 1000), L("tel", 2000, r={"decoys": 4}), L("end", 3000), base=base)
        self.assertEqual(c.items(), {"balance_auec": {"v": 100, "t": 50}, "decoys": {"v": 4, "t": 3000}})
        self.assertFalse(closing.Closing(base).changed)

    def test_max_items_counts_held_and_stopped_names(self):
        c = closing.Closing({"n%04d" % i: {"v": 1, "t": 1} for i in range(closing.MAX_ITEMS - 1)})
        c.take(L("tel", 2000, r={"a_new": 1, "b_new": 2}))
        self.assertIn("a_new", c.items())
        self.assertNotIn("b_new", c.items())
        c.take(L("tel", 3000, r={"n0001": 5}))                  # a name it holds already still changes
        self.assertEqual(c.items()["n0001"]["v"], 5)


class TheObject(unittest.TestCase):
    def test_as_dict_is_sorted_resets_changed_and_load_gives_it_back(self):
        c = fold(L("head", 1000, tz="-08:00"), L("tel", 2000, r={"vehicle_class": "DRAK_Golem", "balance_auec": 250000}),
                 L("svc", 5000, what="game gone"), L("end", 6000, why="tail over"))
        self.assertTrue(c.changed)
        obj = c.as_dict(7000)
        self.assertFalse(c.changed)
        self.assertEqual(list(obj["items"]), ["balance_auec", "vehicle_class"])
        self.assertEqual((obj["v"], obj["written"]), (1, 7000))
        items, rec = closing.load(json.loads(json.dumps(obj)))
        self.assertEqual((items, rec), (c.items(), c.recording()))

    def test_changed_follows_the_held_items_time(self):
        c = closing.Closing()
        c.take(L("sync", 1000))
        self.assertFalse(c.changed)
        c.take(L("tel", 2000, r={"decoys": 4}))
        c.as_dict(0)
        c.take(L("sync", 3000))
        self.assertTrue(c.changed)

    def test_a_bad_name_is_none(self):
        c = closing.fold([], name="other.jsonl")
        self.assertIsNone(c.recording()["name"])
        self.assertEqual(closing.load(c.as_dict(1)), ({}, None))


class Load(unittest.TestCase):
    GOOD = {"v": 1, "written": 9, "recording": {"name": NAME, "start": 1, "tz": "-08:00", "game_gone": None,
                                                "end": 5, "why": "tail over"},
            "items": {"balance_auec": {"v": 250000, "t": 5}}}

    def test_each_bad_part_is_dropped_alone(self):
        obj = json.loads(json.dumps(self.GOOD))
        obj["items"].update({"a": {"v": [1], "t": 1}, "b": {"v": 1, "t": True}, "c": {"v": 1, "t": 2 ** 54},
                             "d": {"t": 1}, "e": 5, "x" * 161: {"v": 1, "t": 1}, "f": {"v": None, "t": 3},
                             "g": {"v": float("nan"), "t": 1}, "h": {"v": True, "t": 4}})
        obj["recording"].update({"start": "1", "tz": 5, "end": 1.0, "why": "w" * 121})
        items, rec = closing.load(obj)
        self.assertEqual(items, {"balance_auec": {"v": 250000, "t": 5}, "f": {"v": None, "t": 3},
                                 "h": {"v": True, "t": 4}})
        self.assertEqual(rec, {"name": NAME, "start": None, "tz": None, "game_gone": None, "end": None, "why": None})

    def test_anything_else_is_empty(self):
        for bad in (None, [], "x", 1, {"v": True, "items": {}}, {"v": 2}, {"v": 1.0}, {"items": {}}):
            self.assertEqual(closing.load(bad), ({}, None), bad)
        obj = dict(self.GOOD, recording={"name": "../x.jsonl"}, items=[1])
        self.assertEqual(closing.load(obj), ({}, None))

    def test_at_most_max_items(self):
        obj = {"v": 1, "items": {"n%05d" % i: {"v": i, "t": 1} for i in range(5000)}}
        self.assertEqual(len(closing.load(obj)[0]), closing.MAX_ITEMS)


class Merge(unittest.TestCase):
    def test_the_newer_t_wins_and_equal_is_bs(self):
        a = {"x": {"v": 1, "t": 5}, "y": {"v": 1, "t": 9}, "z": {"v": 1, "t": 3}}
        b = {"x": {"v": 2, "t": 6}, "y": {"v": 2, "t": 8}, "z": {"v": 2, "t": 3}, "w": {"v": 2, "t": 1}}
        self.assertEqual(closing.merge(a, b), {"x": {"v": 2, "t": 6}, "y": {"v": 1, "t": 9},
                                               "z": {"v": 2, "t": 3}, "w": {"v": 2, "t": 1}})
        self.assertEqual(closing.merge(None, [1]), {})


class Hostile(unittest.TestCase):
    KINDS = (None, True, False, 0, 1, -1, 2 ** 70, 1.5, float("nan"), float("inf"), "x", "x" * 10000, [], [1, [2]],
             {}, {"a": {"b": None}})

    def test_take_and_load_never_raise(self):
        c = closing.Closing({"x": 1, 2: 3})
        for k in ("head", "tel", "page", "svc", "end", "sync", 5, None):
            for v in self.KINDS:
                line = {"t": 1000, "k": k}
                for key in ("r", "full", "what", "why", "tz", "where", "state") + closing.PAGE_ITEMS:
                    line[key] = v
                c.take(line)
                c.take({"t": v, "k": k, "r": v})
                closing.load({"v": 1, "items": {"a": v, "b": {"v": v, "t": v}}, "recording": v})
                closing.load({"v": 1, "items": v, "recording": {"name": v, "start": v, "tz": v, "end": v}})
                closing.load(v)
        c.take({"t": 1000, "k": "tel", "r": {("tuple",): 1, 5: 2, None: 3}})
        closing.load({"v": 1, "items": {1: {"v": 1, "t": 1}, "a": {"v": 1, "t": 1}}})
        self.assertIsInstance(c.as_dict(1), dict)

    def test_a_bool_is_never_a_count_or_a_time(self):
        c = fold(L("tel", 1000, r={"decoys": True}))
        self.assertIs(c.items()["decoys"]["v"], True)
        self.assertEqual(closing.load({"v": 1, "items": {"a": {"v": 1, "t": True}}}), ({}, None))

    def test_a_float_time_a_nan_a_long_text_and_many_names(self):
        c = fold(L("tel", 1000, r={"health": float("nan"), "note": "z" * 10000, "ok": 1.0}),
                 {"t": 2000.0, "k": "end"})
        self.assertEqual(c.items(), {"ok": {"v": 1.0, "t": 1000}})
        c.take(L("tel", 3000, r={"n%04d" % i: i for i in range(5000)}))
        self.assertEqual(len(c.items()), closing.MAX_ITEMS)
        self.assertIsNone(c.recording()["end"])

    def test_a_dict_that_raises_and_a_generator_that_raises(self):
        class Bad(dict):
            def get(self, *a):
                raise RuntimeError("no")

        c = closing.Closing()
        c.take(Bad(t=1, k="end"))

        def gen():
            yield L("tel", 1000, r={"decoys": 4})
            raise RuntimeError("cut")
        self.assertEqual(closing.fold(gen()).items(), {"decoys": {"v": 4, "t": 1000}})
        self.assertEqual(closing.fold(5).items(), {})


class TheNamePattern(unittest.TestCase):
    def test_it_is_recorders(self):
        self.assertEqual(closing.NAME_RE.pattern, recorder.NAME_RE.pattern)

    def test_imports_nothing_of_the_service(self):
        text = (Path(closing.__file__)).read_text(encoding="utf-8")
        imports = [ln.strip() for ln in text.splitlines() if ln.startswith(("import ", "from "))]
        self.assertEqual(imports, ["import math", "import re"])


if __name__ == "__main__":
    unittest.main()
