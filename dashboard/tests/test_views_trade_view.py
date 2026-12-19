"""Plan T998 stage MG4 part R: the view Trade's model (`views.trade_view`, M-R1, M-R4; the contract of the
stage's brief, `.claude/scbot/notes/T998/briefs/mg4.brief.md`, rulings c and i).

`{"view": "trade", "desk", "margins", "off"}`: `desk` is Cargo's desk's head (`views._desk`'s `state`,
`can_ask`, `ask_word`, `asked`, `busy`) and `fail`, the desk's `note` exactly when it says the desk's own run failed
(`_desk_note`'s first row, "Could not ask at ..."; never a failed `routes` child's reason inside a kept answer, the
lead's ruling on T1025's finding 2, Dec 18);
`margins` is `views.margins_block`'s own return on the answer in hand; `off` one of two sentences, with the desk
off or with no hint at all (a replay). Every name and figure is invented (the helpers of test_views_desk.py
and test_views_margins.py). (The file is not `test_views_trade.py`: that name holds stage CG1b's tests of
Cargo's trade keys.)

Run: `python -m unittest discover -s dashboard/tests -p "test_views_trade_view.py"`.
"""
import copy
import json
import unittest
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_view_rules as VR
import test_views_desk as D
from scdash import board, views
from scdash import plan as P
from scdash.words import parse_time

HEAD = ("state", "can_ask", "ask_word", "asked", "busy")     # `_desk`'s five head values, as the view takes them
NEWER = "2026-12-17T07:02:30-08:00"                          # a failed run after D.ASKED, before D.NOW
OLDER = "2026-12-17T06:50:00-08:00"                          # one before it


def on(ans="default", system="Stanton", **kw):
    """The trade hint with the desk on and a schema 3 answer in hand (or `ans`), and the system a press sends."""
    h = D.hint(ans=D.answer3() if ans == "default" else ans, **kw)
    h["system"] = system
    return h


def failed(when=NEWER, reason="the PC is offline"):
    return {"when": when, "reason": reason}


class Case(D.Case):
    def view(self, trade, **kw):
        ctx = self.ctx(trade, **kw)
        return views.trade_view(ctx), ctx

    def expected_margins(self, ctx, t):
        """`margins_block` called as the contract says, by hand: the answer in hand's margins part."""
        held = views._held(t)
        part = (held or {}).get("margins")
        ans = part["obj"] if isinstance(part, dict) and isinstance(part.get("obj"), dict) else None
        fail = (part.get("reason") or "the reason is not known") if isinstance(part, dict) and ans is None else None
        return views.margins_block(ans, ((held or {}).get("for") or {}).get("system"), t.get("system"),
                                   lambda n: views._desk_here(ctx, n), fail, ctx.now,
                                   parse_time(held.get("asked")) if held else None, views._pin_key(t))


class ShapeTest(Case):
    """The contract's shape, key for key, in its four cases."""

    def test_on_with_an_answer(self):
        t = on()
        m, ctx = self.view(t)
        self.assertEqual(list(m), ["view", "desk", "margins", "off"])
        self.assertEqual((m["view"], m["off"]), ("trade", None))
        self.assertEqual(list(m["desk"]), list(HEAD) + ["fail"])
        self.assertEqual(m["desk"]["state"], "ok")
        self.assertEqual(m["desk"]["ask_word"], "Ask again")
        self.assertEqual(m["desk"]["asked"], {"text": "Asked 7:01 AM", "age": "3 min ago", "stale": False})
        self.assertEqual((m["desk"]["can_ask"], m["desk"]["busy"], m["desk"]["fail"]), (True, None, None))
        self.assertEqual(m["margins"]["state"], "ok")
        self.assertEqual([d["key"] for d in m["margins"]["divisions"]], ["within", "out"])
        self.assertEqual(m["margins"], self.expected_margins(ctx, t))
        json.dumps(m, allow_nan=False)

    def test_on_and_never_asked(self):
        t = on(ans=None)
        m, ctx = self.view(t)
        self.assertEqual(list(m), ["view", "desk", "margins", "off"])
        self.assertEqual(m["desk"], {"state": "never", "can_ask": True, "ask_word": "Find routes", "asked": None,
                                     "busy": None, "fail": None})
        self.assertEqual(m["margins"]["state"], "never")
        self.assertEqual(m["margins"]["note"], "A press asks UEX, sc-trade.tools and SC CargoDeck for the best "
                                               "margins from Stanton; it goes online.")
        self.assertEqual(m["margins"], views.margins_block(None, None, "Stanton", None, None, ctx.now))
        self.assertIsNone(m["off"])

    def test_off(self):
        for t in (dict(on(), enabled=False), dict(on(), enabled="true"), dict(on(), enabled=1),
                  {k: v for k, v in on().items() if k != "enabled"}):
            with self.subTest(enabled=t.get("enabled", "absent")):
                m, _ = self.view(t)
                self.assertEqual(m, {"view": "trade", "desk": None, "margins": None, "off": views.TRADE_OFF})
        self.assertEqual(views.TRADE_OFF, "The trade desk is off. Turn it on in Settings, under Trade desk.")

    def test_no_hint(self):
        for t in (None, "junk", ["enabled"], 0):
            with self.subTest(trade=t):
                m, _ = self.view(t)
                self.assertEqual(m, {"view": "trade", "desk": None, "margins": None, "off": views.TRADE_NO_HINT})
        self.assertEqual(views.TRADE_NO_HINT, "A replay has no trade desk: it never goes online.")


class DeskTest(Case):
    """One desk, two views: the five head values are `_desk`'s; `fail` is ruling c."""

    HINTS = (("an answer", lambda: on()),
             ("never asked", lambda: on(ans=None)),
             ("asking, an answer in hand", lambda: on(state="asking", since="2026-12-17T07:03:40-08:00")),
             ("asking, none in hand", lambda: on(ans=None, state="asking", since="2026-12-17T07:03:40-08:00")),
             ("failed, none in hand", lambda: on(ans=None, failed=failed())),
             ("failed after the answer", lambda: on(failed=failed())),
             ("failed before the answer", lambda: on(failed=failed(OLDER))),
             ("routes failed, margins answered", lambda: on(ans=D.answer3(routes={"exit": 2, "reason": "no ship"}))),
             ("no ship", lambda: dict(on(ans=None), ship=None, ship_how=None)))

    OWN_FAILS = ("failed, none in hand", "failed after the answer")     # the hints whose run itself failed, newest

    def hints(self):
        for name, make in self.HINTS:
            t = make()
            yield name, t

    def test_the_head_is_the_desk_s_own(self):
        for name, t in self.hints():
            with self.subTest(name):
                m, ctx = self.view(t)
                d = views._desk(ctx)
                self.assertEqual({k: m["desk"][k] for k in HEAD}, {k: d[k] for k in HEAD})
                self.assertEqual(m["desk"]["fail"], d["note"] if name in self.OWN_FAILS else None)
                if name in self.OWN_FAILS:
                    self.assertEqual(d["note_kind"], "failed")
                    self.assertTrue(d["note"].startswith("Could not ask at "), d["note"])

    def test_busy(self):
        m, _ = self.view(on(state="asking", since="2026-12-17T07:03:40-08:00"))
        self.assertEqual(m["desk"]["busy"], {"since": "2026-12-17T07:03:40-08:00", "text": "Asking", "when": "7:03 AM"})
        self.assertFalse(m["desk"]["can_ask"])
        self.assertEqual(m["margins"]["state"], "ok", "the answer in hand stays drawn under the busy words")

    def test_fail_with_no_answer_in_hand(self):
        m, ctx = self.view(on(ans=None, failed=failed()))
        self.assertEqual(views._desk(ctx)["note_kind"], "failed")
        self.assertEqual(m["desk"]["fail"], "Could not ask at 7:02 AM: the PC is offline")
        self.assertEqual((m["desk"]["state"], m["margins"]["state"]), ("failed", "never"))

    def test_fail_with_an_older_answer_and_a_newer_failed_run(self):
        m, _ = self.view(on(failed=failed()))
        self.assertEqual(m["desk"]["fail"], "Could not ask at 7:02 AM: the PC is offline")
        self.assertEqual((m["desk"]["state"], m["margins"]["state"]), ("ok", "ok"), "the older answer stays")

    def test_no_fail_when_the_failed_run_is_older_than_the_answer(self):
        m, ctx = self.view(on(failed=failed(OLDER)))
        self.assertNotEqual(views._desk(ctx)["note_kind"], "failed")
        self.assertIsNone(m["desk"]["fail"])

    def test_a_kept_answer_s_failed_routes_child_gives_no_fail(self):
        """The lead's ruling on T1025's finding 2 (Dec 18): a failed `routes` child inside a kept answer is Cargo's
        "failed" note, never Trade's `fail`; the margins it kept are drawn."""
        reason = "the trade reader does not know this ship"
        m, ctx = self.view(on(ans=D.answer3(routes={"exit": 2, "reason": reason})))
        d = views._desk(ctx)
        self.assertEqual((d["note_kind"], d["note"]), ("failed", reason), "Cargo's desk words the routes child's failure")
        self.assertIsNone(m["desk"]["fail"])
        self.assertNotIn(reason, json.dumps(m))
        self.assertEqual((m["desk"]["state"], m["margins"]["state"]), ("ok", "ok"))

    def test_a_newer_failed_run_over_a_kept_answer_whose_routes_failed(self):
        """The desk's own failed run, newer than that answer, is Trade's `fail`, whatever the answer's children did."""
        m, _ = self.view(on(ans=D.answer3(routes={"exit": 2, "reason": "the trade reader does not know this ship"}),
                            failed=failed()))
        self.assertEqual(m["desk"]["fail"], "Could not ask at 7:02 AM: the PC is offline")
        m, _ = self.view(on(ans=D.answer3(routes={"exit": 2, "reason": "no ship"}), failed=failed(OLDER)))
        self.assertIsNone(m["desk"]["fail"], "an older failed run is not the desk's news")

    def test_stale(self):
        m, _ = self.view(on(), now=D.NOW + views.DESK_STALE_S)
        self.assertTrue(m["desk"]["asked"]["stale"])

    def test_trade_takes_no_other_desk_note(self):
        """Ruling i: with no ship the desk's note is one of three sentences, on Cargo's desk only."""
        t = dict(on(ans=None), ship=None, ship_how=None)
        m, ctx = self.view(t, ship=False, seated=False)
        d = views._desk(ctx)
        self.assertEqual(d["note_kind"], "no_ship")
        self.assertIsNone(m["desk"]["fail"])
        self.assertNotIn(d["note"], json.dumps(m))


class MarginsTest(Case):
    """`margins` is `margins_block`'s own return, called with what the hint and the state hold."""

    def test_equal_to_margins_block_in_every_case(self):
        cases = (on(), on(ans=None), on(system=None), on(system="Pyro"),
                 on(ans=D.answer3(system=None)), on(failed=failed()),
                 on(ans=D.answer3(routes={"exit": 2, "reason": "the trade reader does not know this ship"})),
                 on(ans=D.answer3(margins={"exit": 2, "reason": "no price data could be read (is the PC online?)"})),
                 on(ans=D.answer3(margins={"exit": 1})),
                 on(ans=D.answer3(margins=None)),
                 on(ans=D.answer()))                       # schema 2: no margins part
        for i, t in enumerate(cases):
            with self.subTest(i):
                m, ctx = self.view(t)
                self.assertEqual(m["margins"], self.expected_margins(ctx, t))

    def test_the_answer_s_system_the_hint_s_system_and_a_move(self):
        m, _ = self.view(on(system="Pyro"))                # asked in Stanton, a press now sends Pyro
        self.assertEqual(m["margins"]["system"], {"asked": "Stanton", "now": "Pyro", "text": "In Pyro, by the log's place"})
        self.assertEqual(m["margins"]["moved"], "Asked in Stanton; you are in Pyro now.")
        self.assertEqual(m["margins"]["divisions"][0]["head"], "In Stanton", "the heads keep the asked system")
        m, _ = self.view(on(system=None))
        self.assertEqual(m["margins"]["system"]["text"], "Current system: ?")

    def test_a_failed_margins_child(self):
        reason = "no price data could be read (is the PC online?)"
        m, _ = self.view(on(ans=D.answer3(margins={"exit": 2, "reason": reason})))
        self.assertEqual((m["margins"]["state"], m["margins"]["note"], m["margins"]["note_tone"]), ("failed", reason, "warn"))
        m, _ = self.view(on(ans=D.answer3(margins={"exit": 1})))
        self.assertEqual((m["margins"]["state"], m["margins"]["note"]), ("failed", "the reason is not known"))

    def test_a_kept_answer_whose_routes_failed_still_has_its_margins(self):
        m, _ = self.view(on(ans=D.answer3(routes={"exit": 2, "reason": "the trade reader does not know this ship"})))
        self.assertEqual(m["margins"]["state"], "ok")

    def test_the_pin_s_key_and_here(self):
        t = on(pin=D.margin_pin())
        m, ctx = self.view(t)
        rows = [r for d in m["margins"]["divisions"] for r in d["rows"]]
        self.assertTrue(any(r["pinned"] for r in rows))
        m2, _ = self.view(on())
        self.assertFalse(any(r["pinned"] for d in m2["margins"]["divisions"] for r in d["rows"]))
        self.assertEqual(m["margins"], self.expected_margins(ctx, t))

    def test_a_raising_margins_block_costs_the_block_only(self):
        whole, _ = self.view(on())
        with mock.patch.object(views, "margins_block", side_effect=RuntimeError("x")):
            m, _ = self.view(on())
        self.assertIsNone(m["margins"])
        self.assertEqual((m["desk"], m["off"]), (whole["desk"], None))

    def test_a_raising_desk_costs_the_desk_only(self):
        whole, _ = self.view(on())
        with mock.patch.object(views, "_desk", side_effect=RuntimeError("x")):
            m, _ = self.view(on())
        self.assertEqual((m["desk"], m["off"]), (None, None))
        self.assertEqual(m["margins"], whole["margins"])

    def test_the_hint_is_not_changed(self):
        t = on(pin=D.margin_pin())
        before = copy.deepcopy(t)
        self.view(t)
        self.assertEqual(t, before)


class ReachTest(Case):
    """M-R1: `trade` is a view: in plan.VIEWS after `crafting`, in views.MODELS, reached by `views.model` and by a
    hand pick through the board."""

    def test_the_lists(self):
        self.assertEqual(P.VIEWS[P.VIEWS.index("crafting") + 1], "trade")
        self.assertIs(views.MODELS["trade"], views.trade_view)

    def test_views_model_reaches_it(self):
        ctx = self.ctx(on())
        self.assertEqual(views.model(ctx, "trade"), views.trade_view(ctx))
        self.assertEqual(views.model(ctx, "trade", {"name": "trade"})["view"], "trade")

    def test_a_hand_pick_in_a_replay_draws_the_replay_sentence(self):
        st = VR.Play().dock().st
        pk = board.pick(st, None, "trade", True, VR.T0, user={})
        self.assertEqual(pk["view"], "trade")
        p = board.build(st, None, {"view": pk}, st.session["last_t"] + 1)
        self.assertEqual((p["view"]["name"], p["view"]["picked"]), ("trade", True))
        self.assertEqual(p["model"], {"view": "trade", "desk": None, "margins": None, "off": views.TRADE_NO_HINT})

    def test_a_hand_pick_with_the_desk_on(self):
        st = VR.Play().dock().st
        pk = board.pick(st, None, "trade", True, VR.T0, user={})
        p = board.build(st, None, {"view": pk}, D.NOW, hints={"trade": on()})
        self.assertEqual(p["model"]["view"], "trade")
        self.assertEqual((p["model"]["desk"]["state"], p["model"]["margins"]["state"], p["model"]["off"]), ("ok", "ok", None))


if __name__ == "__main__":
    unittest.main()
