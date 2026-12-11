"""Checks K1 to K7 (plan UPDATES phase 6, stage RC1 part R): scdash/recordcheck.py's k1 to k7, the reader's
new log kinds (scdash/recordread.py's `_FactReader` and LOG_FIELDS) and the projection's `run` key. Every
recording here is made by `recorder.Recorder` itself from invented page lines in a temporary folder; the
log entries are invented, or read by `recordread.log_entries` from an invented log. No test reads the
user's data folder."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import scdash_testlib  # noqa: E402,F401  (the tests' fence)
from scdash import recordcheck, recorder, recordread, service  # noqa: E402
from test_recordread import SAMPLE_CHECKS, T0, TZ, _Log, copy_sample, run_cmd  # noqa: E402

BASE_PAGE = {"view": "now", "auto": "now", "rule": "else", "picked": False, "state": "In game", "where": "Daymar",
             "ship": "Test Ship", "mode": "SCM", "master": "SCM", "op": None, "stale": False, "verified": False,
             "balance": True, "band": None, "alerts": [], "scan": None, "held": 0, "pinned": None, "obj": None,
             "ended": None, "tally": None, "brief": None, "site": None, "manifest": None, "trades": None,
             "bought": None, "cards": None, "run": False}
K_IDS = ("K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9", "K10", "K11", "K12", "K13", "K14", "K15")   # RC2: K8 to K15 join after K7


class Rec:
    """A recording written by recorder.Recorder on a clock starting at T0: `m` in ms from its open. The
    page is open (`clients` 1) unless `clients` says otherwise; the recording closes `tail` ms after its
    last line."""

    def __init__(self, test, clients=1, drop=(), tail=30_000, **page):
        self.test, self.data, self.last, self.tail = test, test.folder(), 1, tail
        self.clock = {"wall": T0 / 1000, "mono": 10**12}
        self.r = recorder.Recorder(self.data, _Log(), clock=lambda: self.clock["wall"], mono_ns=lambda: self.clock["mono"])
        self.r.open("game appeared", {"rig": "on", "tel": "on"})
        self.base = self.clock["mono"]
        self.page(1, clients=clients, **{k: v for k, v in dict(BASE_PAGE, **page).items() if k not in drop})

    def page(self, m, **f):
        self.last = max(self.last, m)
        self.r.emit("page", self.base + m * 10**6, f)
        return self

    def svc(self, m, what):
        self.last = max(self.last, m)
        self.r.emit("svc", self.base + m * 10**6, {"what": what})
        return self

    def lost(self, m):
        """A `drop` line at `m`: lines were lost before it (review T591 F1)."""
        self.last = max(self.last, m)
        self.r.emit("drop", self.base + m * 10**6, {"d": "js1", "n": 12, "why": "queue full"})
        return self

    def press(self, m, b, d="MTQ"):
        """A press of `b` at `m` with the game in front, released 100 ms later (stage RC2's K10, K15)."""
        self.last = max(self.last, m + 100)
        self.r.emit("btn", self.base + m * 10**6, {"d": d, "b": b, "v": 1, "seq": m, "fg": "game", "est": False, "gap": 0})
        self.r.emit("btn", self.base + (m + 100) * 10**6, {"d": d, "b": b, "v": 0, "seq": m + 1, "fg": "game", "est": False, "gap": 0})
        return self

    def tel(self, m, **r):
        self.last = max(self.last, m)
        self.r.emit("tel", self.base + m * 10**6, {"r": r})
        return self

    def ctx(self, log=()):
        self.clock["wall"] = T0 / 1000 + (self.last + self.tail) / 1000     # RC2: past a sync, the PC's clock has not stepped
        self.clock["mono"] = self.base + (self.last + self.tail) * 10**6
        self.r.close("tail over")
        self.r.stop()
        self.r.join(5)
        rec = recordread.load(recordread.find_recording(None, self.data), self.data)
        self.test.assertEqual(rec.problems, [])
        return recordcheck.Context(rec, [dict(e) for e in log], None, None, TZ, ())


def L(m, kind, **f):
    return dict({"t": T0 + m, "kind": kind}, **f)


def ACC(m):
    return L(m, "contract_accepted", new=True)


def END(m, lines=("notice",), word="Complete", kind="contract_complete"):
    return L(m, kind, ends=True, end=word, lines=list(lines))


class Case(unittest.TestCase):
    def folder(self):
        d = Path(tempfile.mkdtemp(prefix="scdash-k-"))
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def v(self, fn, rec, log=()):
        r = fn(rec.ctx(log))
        return (r["verdict"], r["evidence"]) if r is not None else (None, [])


class K1(Case):
    def test_agrees_differs_never_and_not_sent(self):
        self.assertEqual(self.v(recordcheck.k1, Rec(self).page(10300, held=1), [ACC(10000)])[0], "agreed")
        v, ev = self.v(recordcheck.k1, Rec(self).page(16000, held=1), [ACC(10000)])     # 6 s: too late
        self.assertEqual(v, "differed")
        self.assertIn("(1 wanted)", ev[0])
        self.assertEqual(self.v(recordcheck.k1, Rec(self).page(10300, held=1), [])[0], None)
        self.assertEqual(self.v(recordcheck.k1, Rec(self).page(10300, held=1), [L(10000, "contract_accepted", new=False)])[0], None)
        self.assertEqual(self.v(recordcheck.k1, Rec(self, clients=0).page(10300, held=1), [ACC(10000)])[0], None)
        rec = Rec(self).page(12000, clients=0).page(13000, held=1)      # the page closed inside the window
        self.assertEqual(self.v(recordcheck.k1, rec, [ACC(10000)])[0], None)
        self.assertEqual(self.v(recordcheck.k1, Rec(self, stale=True).page(10300, held=1), [ACC(10000)])[0], None)

    def test_null_before_is_noted_and_two_accepts_in_one_poll_agree(self):
        self.assertEqual(self.v(recordcheck.k1, Rec(self, held=None).page(10300, held=1), [ACC(10000)])[0], "noted")
        self.assertEqual(self.v(recordcheck.k1, Rec(self).page(12300, held=2), [ACC(10000), ACC(12000)])[0], "agreed")
        self.assertEqual(self.v(recordcheck.k1, Rec(self).page(12300, held=1), [ACC(10000), ACC(12000)])[0], "differed")
        v, ev = self.v(recordcheck.k1, Rec(self, held=1).page(10300, held=1), [ACC(10000), END(11000)])
        self.assertEqual(v, "noted")


def PUSH(m, notice="open", cargo=True):
    return L(m, "objective_upserted", state="completed", notice=notice, cargo=cargo)


def KILL(m, level=2):
    return L(m, "vehicle_destroyed", vehicle_class="AEGS_Gladius", by_user=True, own=False, level=level, reason="Combat")


class Unseen(Case):
    """Review T591 F1: no K check says agreed or differed over a window the recording did not observe whole
    (it closed inside it, or lines were dropped there): `k_why` asks `unseen` first."""

    def cases(self, **rec):
        return ((recordcheck.k1, Rec(self, **rec), ACC), (recordcheck.k2, Rec(self, held=1, **rec), END),
                (recordcheck.k3, Rec(self, held=1, obj=[0, 2], **rec), lambda m: PUSH(m, cargo=False)),
                (recordcheck.k4, Rec(self, view="combat", tally=[0, 0, 0], **rec), KILL),
                (recordcheck.k5, Rec(self, view="cargo", manifest=[1, 2, 0, 0], **rec),
                 lambda m: L(m, "objective_complete", cargo=True, up=True)),
                (recordcheck.k6, Rec(self, **rec), lambda m: L(m, "commodity_buy")))

    def test_an_entry_after_the_recording_closed_is_not_judged(self):
        for fn, rec, entry in self.cases():            # the recording closes at 30 s; the entry at 61 s
            with self.subTest(fn.__name__):
                self.assertEqual(self.v(fn, rec, [entry(61_000)]), (None, []))

    def test_an_entry_one_second_before_the_close_is_not_judged(self):
        for fn, rec, entry in self.cases(tail=1000):
            with self.subTest(fn.__name__):
                self.assertEqual(self.v(fn, rec.page(10_000, clients=1), [entry(10_000)]), (None, []))
        rec = Rec(self, tail=1000, held=1, pinned=False).svc(10_000, "pin set")
        self.assertEqual(self.v(recordcheck.k7, rec), (None, []))

    def test_dropped_lines_in_the_window_are_not_judged(self):
        self.assertEqual(self.v(recordcheck.k1, Rec(self).page(10300, held=1), [ACC(10000)])[0], "agreed")   # the guard
        self.assertEqual(self.v(recordcheck.k1, Rec(self).page(10300, held=1).lost(11000), [ACC(10000)]), (None, []))
        self.assertEqual(self.v(recordcheck.k6, Rec(self).lost(12000), [L(10000, "commodity_buy")]), (None, []))

    def test_k7s_watch_stops_where_lines_were_dropped(self):
        rec = Rec(self, held=1).svc(10000, "pin set").page(10100, pinned=True).lost(21000).page(25000, pinned=False)
        v, ev = self.v(recordcheck.k7, rec)
        self.assertEqual(v, "agreed")
        self.assertIn("where lines were dropped", ev[0])
        rec = Rec(self, held=1).svc(10000, "pin set").page(10100, pinned=True).page(17000, pinned=False).lost(21000)
        self.assertEqual(self.v(recordcheck.k7, rec)[0], "differed")                     # a false before the gap


class K2(Case):
    def tracker(self, **f):
        return Rec(self, view="contracts", rule="contracts", held=1, **f)

    def test_agrees_with_the_count_and_the_word_and_notes_the_end_lines(self):
        for lines, said in ((["notice"], "end lines the notice"), (["push"], "end lines the push"),
                            (["notice", "push"], "end lines the notice and the push"),
                            (["push", "end_mission", "notice"], "the push and the <EndMission> line and the notice")):
            with self.subTest(lines):
                v, ev = self.v(recordcheck.k2, self.tracker().page(10400, held=0, ended="Complete"), [END(10000, lines)])
                self.assertEqual(v, "agreed")
                self.assertTrue(any(said in x for x in ev), ev)

    def test_differs_never_and_not_sent(self):
        self.assertEqual(self.v(recordcheck.k2, self.tracker(), [END(10000)])[0], "differed")          # withheld
        v, ev = self.v(recordcheck.k2, self.tracker().page(10400, held=0, ended="Failed"), [END(10000)])
        self.assertEqual(v, "differed")                                                                    # wrong word
        self.assertTrue(any("(Complete wanted)" in x for x in ev), ev)
        self.assertEqual(self.v(recordcheck.k2, self.tracker().page(10400, held=0), [])[0], None)
        self.assertEqual(self.v(recordcheck.k2, self.tracker().page(10400, held=0),
                                [L(10000, "contract_complete", ends=False, end="Complete", lines=None)])[0], None)
        self.assertEqual(self.v(recordcheck.k2, self.tracker(clients=0).page(10400, held=0), [END(10000)])[0], None)

    def test_the_word_must_change(self):
        """Review T591 S4: a word left from an earlier end, unchanged, is no answer (a page line repeating a
        value writes nothing); a word left from an earlier end that is not the end's still differs."""
        v, ev = self.v(recordcheck.k2, Rec(self, view="contracts", rule="contracts", held=2, ended="Complete").page(10400, held=1), [END(10000)])
        self.assertEqual(v, "agreed")                                                    # the count
        word = [x for x in ev if "ended row" in x]
        self.assertEqual(len(word), 1, ev)
        self.assertIn("unchanged, an earlier end's word: not judged", word[0])
        v, ev = self.v(recordcheck.k2, Rec(self, view="contracts", rule="contracts", held=2, ended="Failed").page(10400, held=1), [END(10000)])
        self.assertEqual(v, "differed")
        self.assertTrue(any("Failed (Complete wanted)" in x for x in ev), ev)
        v, ev = self.v(recordcheck.k2, Rec(self, view="contracts", rule="contracts", held=2, ended="Failed").page(10400, held=1, ended="Complete"),
                       [END(10000)])
        self.assertEqual(v, "agreed")
        self.assertTrue(any("Complete (Complete wanted)" in x for x in ev), ev)

    def test_off_the_tracker_only_the_count(self):
        v, ev = self.v(recordcheck.k2, Rec(self, held=1).page(10400, held=0), [END(10000, kind="mission_ended_push")])
        self.assertEqual(v, "agreed")
        self.assertFalse(any("ended row" in x for x in ev))


class K3(Case):
    def push(self, m, notice="open"):
        return L(m, "objective_upserted", state="completed", notice=notice, cargo=False)

    def test_agrees_differs_never_and_not_sent(self):
        self.assertEqual(self.v(recordcheck.k3, Rec(self, held=1, obj=[0, 2]).page(10200, obj=[1, 2]), [self.push(10000)])[0], "agreed")
        self.assertEqual(self.v(recordcheck.k3, Rec(self, held=1, obj=[0, 2]), [self.push(10000)])[0], "differed")
        self.assertEqual(self.v(recordcheck.k3, Rec(self, held=1, obj=[0, 2]).page(10200, obj=[1, 2]), [])[0], None)
        self.assertEqual(self.v(recordcheck.k3, Rec(self, clients=0, held=1, obj=[0, 2]), [self.push(10000)])[0], None)

    def test_a_push_no_notice_named_is_noted(self):
        v, ev = self.v(recordcheck.k3, Rec(self, held=1, obj=[0, 2]), [self.push(10000, "none")])
        self.assertEqual(v, "noted")
        self.assertIn("no notice named", ev[0])
        self.assertEqual(self.v(recordcheck.k3, Rec(self, held=1, obj=[1, 2]), [self.push(10000, "done")])[0], "noted")

    def test_the_push_and_its_notice_count_once_and_two_contracts_are_not_judged(self):
        log = [self.push(10000), L(10050, "objective_complete", cargo=False, up=False)]
        self.assertEqual(self.v(recordcheck.k3, Rec(self, held=1, obj=[0, 2]).page(10200, obj=[1, 2]), log)[0], "agreed")
        self.assertEqual(self.v(recordcheck.k3, Rec(self, held=2, obj=[0, 2]), [self.push(10000)])[0], "noted")


class K4(Case):
    def kill(self, m, level=2, reason="Combat"):
        return L(m, "vehicle_destroyed", vehicle_class="AEGS_Gladius", by_user=True, own=False, level=level, reason=reason)

    def test_agrees_differs_never_and_not_sent(self):
        v, ev = self.v(recordcheck.k4, Rec(self, view="combat", tally=[0, 0, 0]).page(10300, tally=[1, 0, 0]), [self.kill(10000)])
        self.assertEqual(v, "agreed")
        self.assertTrue(any("reason Combat" in x for x in ev), ev)
        self.assertEqual(self.v(recordcheck.k4, Rec(self, view="combat", tally=[0, 0, 0]), [self.kill(10000)])[0], "differed")
        self.assertEqual(self.v(recordcheck.k4, Rec(self, view="combat", tally=[0, 0, 0]),
                                [dict(self.kill(10000), by_user=False, own=True)])[0], None)
        self.assertEqual(self.v(recordcheck.k4, Rec(self, clients=0, view="combat", tally=[0, 0, 0]), [self.kill(10000)])[0], None)

    def test_a_crippling_line_reads_the_crippled_count(self):
        self.assertEqual(self.v(recordcheck.k4, Rec(self, view="combat", tally=[0, 0, 0]).page(10300, tally=[0, 1, 0]),
                                [self.kill(10000, level=1)])[0], "agreed")


class K5(Case):
    def done(self, m, up=True):
        return L(m, "objective_complete", cargo=True, up=up)

    def test_agrees_differs_never_and_not_sent(self):
        v, ev = self.v(recordcheck.k5, Rec(self, view="cargo", manifest=[1, 2, 0, 0]).page(10300, manifest=[1, 2, 1, 0]),
                       [self.done(10000), L(30000, "reward")])
        self.assertEqual(v, "agreed")
        self.assertTrue(any("stops 2 before, 2 after; a reward line followed" in x for x in ev), ev)
        v, ev = self.v(recordcheck.k5, Rec(self, view="cargo", manifest=[1, 2, 0, 0]), [self.done(10000)])
        self.assertEqual(v, "differed")
        self.assertTrue(any("did not follow" in x for x in ev), ev)
        self.assertEqual(self.v(recordcheck.k5, Rec(self, view="cargo", manifest=[1, 2, 0, 0]),
                                [L(10000, "objective_complete", cargo=False, up=True)])[0], None)
        self.assertEqual(self.v(recordcheck.k5, Rec(self, clients=0, view="cargo", manifest=[1, 2, 0, 0]), [self.done(10000)])[0], None)

    def test_a_notice_logged_after_its_push_is_counted_with_it(self):
        """Review T591 F2: the push completes the objective first, so its notice comes with `up` false; it
        joins the push's group, and K5 judges the pair (both orders)."""
        rec = Rec(self, view="cargo", manifest=[1, 2, 0, 0]).page(10300, manifest=[1, 2, 1, 0])
        v, ev = self.v(recordcheck.k5, rec, [PUSH(10000), self.done(10050, up=False)])
        self.assertEqual(v, "agreed")
        self.assertTrue(any("(2 entries within 5 s)" in x and "(1 wanted)" in x for x in ev), ev)
        rec = Rec(self, view="cargo", manifest=[1, 2, 0, 0])
        self.assertEqual(self.v(recordcheck.k5, rec, [PUSH(10000), self.done(10050, up=False)])[0], "differed")
        rec = Rec(self, view="cargo", manifest=[1, 2, 0, 0]).page(10300, manifest=[1, 2, 1, 0])
        self.assertEqual(self.v(recordcheck.k5, rec, [self.done(10000), PUSH(10050, notice="done")])[0], "agreed")
        rec = Rec(self, view="cargo", manifest=[1, 2, 0, 0]).page(10300, manifest=[1, 2, 1, 0])   # 6 s after: not its
        v, ev = self.v(recordcheck.k5, rec, [PUSH(10000), self.done(16000, up=False)])
        self.assertEqual(v, "noted")
        self.assertTrue(any("completed nothing new" in x for x in ev), ev)

    def test_moving_rows_are_noted_not_differed(self):
        rec = Rec(self, view="cargo", manifest=[1, 2, 0, 0]).page(10300, manifest=[1, 1, 0, 0])
        self.assertEqual(self.v(recordcheck.k5, rec, [self.done(10000)])[0], "noted")


class K6(Case):
    BUY = [L(10000, "commodity_buy")]

    def test_agrees_differs_never_and_not_sent(self):
        self.assertEqual(self.v(recordcheck.k6, Rec(self).page(10300, view="cargo", rule="bought"), self.BUY)[0], "agreed")
        self.assertEqual(self.v(recordcheck.k6, Rec(self), self.BUY)[0], "differed")
        self.assertEqual(self.v(recordcheck.k6, Rec(self).page(10300, view="cargo", rule="bought"), [])[0], None)
        self.assertEqual(self.v(recordcheck.k6, Rec(self, clients=0).page(10300, view="cargo", rule="bought"), self.BUY)[0], None)

    def test_a_hand_picked_view_or_a_plan_run_is_not_yet(self):
        self.assertEqual(self.v(recordcheck.k6, Rec(self, view="mining", picked=True), self.BUY)[0], None)
        self.assertEqual(self.v(recordcheck.k6, Rec(self, run=True), self.BUY)[0], None)
        self.assertEqual(self.v(recordcheck.k6, Rec(self, rule="leg").page(5000, run=None), self.BUY)[0], None)
        self.assertEqual(self.v(recordcheck.k6, Rec(self, held=1, rule="contract"), self.BUY)[0], None)

    def test_run_null_at_the_buy_or_a_higher_rule_is_noted_and_no_run_key_is_not_yet(self):
        self.assertEqual(self.v(recordcheck.k6, Rec(self).page(5000, run=None), self.BUY)[0], "noted")
        self.assertEqual(self.v(recordcheck.k6, Rec(self).page(5000, run=None).page(10300, view="cargo", rule="bought"),
                                self.BUY)[0], "agreed")
        self.assertEqual(self.v(recordcheck.k6, Rec(self, run=None).page(10300, view="cargo", rule="bought"), self.BUY)[0], None)
        self.assertEqual(self.v(recordcheck.k6, Rec(self, rule="ship", view="cargo"), self.BUY)[0], "noted")


class K7(Case):
    def test_agrees_differs_never_and_not_sent(self):
        rec = Rec(self).svc(10000, "pin set").page(10100, pinned=True).page(20000, view="cargo").page(25000, pinned=None)
        self.assertEqual(self.v(recordcheck.k7, rec)[0], "agreed")
        rec = Rec(self).svc(10000, "pin set").page(10100, pinned=True).page(20000, pinned=False)
        v, ev = self.v(recordcheck.k7, rec)
        self.assertEqual(v, "differed")
        self.assertIn("false at", ev[0])
        self.assertEqual(self.v(recordcheck.k7, Rec(self).svc(10000, "pin set").page(10100, pinned=False))[0], "differed")
        self.assertEqual(self.v(recordcheck.k7, Rec(self).page(10100, pinned=True))[0], None)
        self.assertEqual(self.v(recordcheck.k7, Rec(self, clients=0).svc(10000, "pin set").page(10100, pinned=True))[0], None)

    def test_an_end_or_a_clear_ends_the_watch(self):
        rec = Rec(self).svc(10000, "pin set").page(10100, pinned=True).page(20000, pinned=False)
        self.assertEqual(self.v(recordcheck.k7, rec, [END(19000)])[0], "agreed")
        rec = Rec(self).svc(10000, "pin set").page(10100, pinned=True).svc(19000, "pin cleared").page(20000, pinned=False)
        self.assertEqual(self.v(recordcheck.k7, rec)[0], "agreed")
        rec = Rec(self).page(5000, pinned=True).page(6000, pinned=None).svc(10000, "pin set")
        self.assertEqual(self.v(recordcheck.k7, rec)[0], "noted")                                    # no block drawn

    def test_a_view_that_may_show_another_contract_is_no_answer(self):
        """Review T591 F3a: Mining, Salvage, Combat and Cargo draw the pinned contract only when it is of their
        kind; with two held and no true read there, their block may be another contract's."""
        def pin(**f):
            return Rec(self, held=2, **f).svc(10000, "pin set").page(10100, pinned=True)
        self.assertEqual(self.v(recordcheck.k7, pin().page(20000, view="combat", pinned=False))[0], "agreed")
        self.assertEqual(self.v(recordcheck.k7, pin().page(20000, view="combat", pinned=False)
                                .page(22000, view="now"))[0], "differed")            # back on Now, still false
        self.assertEqual(self.v(recordcheck.k7, pin().page(20000, view="combat", pinned=False, held=1))[0], "differed")
        self.assertEqual(self.v(recordcheck.k7, pin(view="cargo").page(20000, pinned=False))[0], "differed")  # true there
        v, ev = self.v(recordcheck.k7, Rec(self, held=2, view="combat", pinned=False).svc(10000, "pin set"))
        self.assertEqual(v, "noted")
        self.assertIn("may show another contract (combat)", ev[0])
        self.assertEqual(self.v(recordcheck.k7, Rec(self, held=2, pinned=False).svc(10000, "pin set"))[0], "differed")

    def test_a_false_by_the_contracts_end_is_the_ends(self):
        """Review T591 F3b: a false from K_MS before a contract's end on is explained by the end."""
        v, ev = self.v(recordcheck.k7, Rec(self, held=1, pinned=False).svc(10000, "pin set").page(10400, held=0),
                       [END(10200)])
        self.assertEqual(v, "noted")
        self.assertIn("before a contract's end", ev[0])
        rec = Rec(self, held=1).svc(10000, "pin set").page(10100, pinned=True).page(18000, pinned=False)
        self.assertEqual(self.v(recordcheck.k7, rec, [END(20000)])[0], "agreed")
        rec = Rec(self, held=1).svc(10000, "pin set").page(10100, pinned=True).page(14000, pinned=False)
        self.assertEqual(self.v(recordcheck.k7, rec, [END(20000)])[0], "differed")      # 6 s before the end
        rec = Rec(self, held=1).svc(10000, "pin set").page(10100, pinned=True).page(16000, pinned=False)
        self.assertEqual(self.v(recordcheck.k7, rec, [END(9800)])[0], "agreed")         # the log's end just before

    def test_a_false_after_the_first_true_inside_the_five_seconds_differs(self):
        rec = Rec(self, held=1).svc(10000, "pin set").page(10100, pinned=True).page(12000, pinned=False)
        self.assertEqual(self.v(recordcheck.k7, rec)[0], "differed")


class Table(Case):
    def test_the_seven_join_the_table_after_the_m_rows(self):
        ids = [c["id"] for c in recordcheck.CHECKS]
        self.assertEqual(tuple(ids[ids.index("M13") + 1:]), K_IDS)
        self.assertTrue(all(c["bucket"] == "Auto" for c in recordcheck.CHECKS if c["id"] in K_IDS))

    def test_a_recording_without_the_keys_is_not_yet_for_every_k_check(self):
        rec = Rec(self, drop=("held", "pinned", "obj", "ended", "tally", "brief", "site", "manifest", "trades", "bought",
                              "cards", "run"))
        rec.page(10300, view="cargo", rule="bought").svc(20000, "pin set")
        ctx = rec.ctx([ACC(10000), END(11000, ["push"]), L(12000, "objective_upserted", state="completed", notice="open", cargo=True),
                       L(12050, "objective_complete", cargo=True, up=True),
                       L(13000, "vehicle_destroyed", vehicle_class="AEGS_Gladius", by_user=True, own=False, level=2, reason="Combat"),
                       L(14000, "commodity_buy")])
        for k in K_IDS:
            self.assertIsNone(getattr(recordcheck, k.lower())(ctx), k)

    def test_an_old_recording_reads_every_k_check_not_yet_and_the_rest_as_before(self):
        s = copy_sample(self)
        res = {c["id"]: c["verdict"] for c in json.loads(run_cmd(s, checks=True, json_=True))["checks"]}
        for k in K_IDS:
            self.assertEqual(res[k], "not yet", k)
        for k, v in SAMPLE_CHECKS.items():
            self.assertEqual(res[k], v, k)


# ---------------------------------------------------------------------------- the log kinds

GAME_LOG = """\
<2026-12-01T10:00:00.000Z> BackupNameAttachment=" Build(13220821) 30 Nov 26 (18 00 00)"  -- used by backup system
<2026-12-01T10:00:00.000Z> FileVersion: 4.10.201.48085
<2026-12-01T10:00:01.000Z> [Notice] <AccountLoginCharacterStatus_Character> Character: createdAt 900000000001 - updatedAt 900000000002 - geid 900000000077 - accountId 1000001 - name CanaryHandleZ - state STATE_CURRENT [Team_GameServices][Login]
<2026-12-01T10:00:05.000Z> [CSessionManager::OnClientSpawned] Spawned!
<2026-12-01T10:01:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  SecretTitleQ: " [10] to queue. New queue size: 1, MissionId: [c0000001-0000-4000-8000-0000000000c1], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]
<2026-12-01T10:01:00.010Z> [Notice] <SHUDEvent_OnNotification> Added notification "New Objective: Collect SecretParcelW from SecretPlaceV: " [11] to queue. New queue size: 2, MissionId: [c0000001-0000-4000-8000-0000000000c1], ObjectiveId: [pickup_c0000011-0000-4000-8000-0000000000c2_0] [Team_CoreGameplayFeatures][Missions][Comms]
<2026-12-01T10:01:30.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  SecretTitleQ: " [12] to queue. New queue size: 1, MissionId: [c0000001-0000-4000-8000-0000000000c1], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]
<2026-12-01T10:02:00.000Z> [Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id c0000001-0000-4000-8000-0000000000c1 - objective_id pickup_c0000011-0000-4000-8000-0000000000c2_0 - state MISSION_OBJECTIVE_STATE_COMPLETED - created 0 - flags=
<2026-12-01T10:02:00.050Z> [Notice] <SHUDEvent_OnNotification> Added notification "Objective Complete: Collect SecretParcelW from SecretPlaceV: " [13] to queue. New queue size: 1, MissionId: [c0000001-0000-4000-8000-0000000000c1], ObjectiveId: [pickup_c0000011-0000-4000-8000-0000000000c2_0] [Team_CoreGameplayFeatures][Missions][Comms]
<2026-12-01T10:02:05.000Z> [Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id c0000001-0000-4000-8000-0000000000c1 - objective_id pickup_c0000011-0000-4000-8000-0000000000c2_0 - state MISSION_OBJECTIVE_STATE_COMPLETED - created 0 - flags=
<2026-12-01T10:02:10.000Z> [Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id c0000001-0000-4000-8000-0000000000c1 - objective_id c0000099-0000-4000-8000-0000000000c9 - state MISSION_OBJECTIVE_STATE_COMPLETED - created 0 - flags=
<2026-12-01T10:03:00.000Z> [Notice] <MissionEnded> Received MissionEnded push message for: mission_id c0000001-0000-4000-8000-0000000000c1 - mission_state MISSION_STATE_COMPLETED [Team_GameServices][Missions]
<2026-12-01T10:03:00.050Z> [Notice] <EndMission> Ending mission for player. MissionId[c0000001-0000-4000-8000-0000000000c1] Player[CanaryHandleZ] PlayerId[900000000077] CompletionType[Complete] Reason[Mission Ended] [Team_MissionFeatures][Missions]
<2026-12-01T10:03:00.100Z> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Complete:  SecretTitleQ: " [14] to queue. New queue size: 1, MissionId: [c0000001-0000-4000-8000-0000000000c1], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]
<2026-12-01T10:03:00.200Z> [Notice] <SHUDEvent_OnNotification> Added notification "Awarded 48250 aUEC: " [15] to queue. New queue size: 1, MissionId: [00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]
<2026-12-01T10:04:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  OtherSecretTitleR: " [16] to queue. New queue size: 1, MissionId: [c0000002-0000-4000-8000-0000000000d1], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]
<2026-12-01T10:04:30.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Failed:  OtherSecretTitleR: " [17] to queue. New queue size: 1, MissionId: [c0000002-0000-4000-8000-0000000000d1], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]
<2026-12-01T10:05:00.000Z> [Notice] <Vehicle Destroyed> Vehicle 'AEGS_Gladius_900000000041' [900000000041] class 'AEGS_Gladius' (owner player [900000000042], driver [900000000043]) destroyed: reason [Combat] level [0] -> [2] flags [2022] killer 'CanaryHandleZ' [900000000077] authority [0] [Team_CGP4][Vehicle]
<2026-12-01T10:05:10.000Z> [Notice] <Vehicle Destroyed> Vehicle 'AEGS_Gladius_900000000044' [900000000044] class 'AEGS_Gladius' (owner player [900000000042], driver [0]) destroyed: reason [Wobble] level [0] -> [1] flags [2022] killer 'SomeoneElseY' [900000000045] authority [0] [Team_CGP4][Vehicle]
<2026-12-01T10:06:00.000Z> [Notice] <CEntityComponentCommodityUIProvider::SendCommodityBuyRequest> Sending SShopCommodityBuyRequest - playerId[900000000077] shopId[900000000008] shopName[SCShop_SecretShopU] kioskId[900000000009] price[54900.000000] shopPricePerCentiSCU[0.549000] resourceGUID[11111111-0000-4000-8000-000000000001] autoLoading[0] quantity[100000.000000 cSCU] [Team_CoreGameplayFeatures][Shops][UI]
<2026-12-01T10:06:00.400Z> [Notice] <CEntityComponentShoppingProvider::RmShopFlowResponse> Shop Flow Response - playerId[900000000077] result[Success] [Team_CoreGameplayFeatures][Shops][UI]
<2026-12-01T10:09:00.000Z> [Notice] <SystemQuit> CSystem::Quit invoked with - cause=0, reason=User Quit [Team_CoreTech][Engine]
"""
SECRETS = ("SecretTitleQ", "OtherSecretTitleR", "SecretParcelW", "SecretPlaceV", "CanaryHandleZ", "900000000077",
           "c0000001", "c0000002", "48250", "54900", "SecretShopU", "SomeoneElseY", "900000000041", "Wobble")


class LogKinds(Case):
    def entries(self):
        p = self.folder() / "Game.log"
        p.write_bytes(GAME_LOG.encode())
        es, _ok = recordread.log_entries(p)
        return es

    def test_each_kind_with_its_facts(self):
        es = self.entries()
        got = [(e["kind"], {k: v for k, v in e.items() if k not in ("t", "kind")}) for e in es
               if e["kind"] not in ("session_start", "spawned", "quit")]
        self.assertEqual(got, [
            ("contract_accepted", {"new": True}),
            ("objective_new", {"cargo": got[1][1]["cargo"]}),
            ("contract_accepted", {"new": False}),
            ("objective_upserted", {"state": "completed", "notice": "open", "cargo": got[1][1]["cargo"]}),
            ("objective_complete", {"cargo": got[1][1]["cargo"], "up": False}),
            ("objective_upserted", {"state": "completed", "notice": "done", "cargo": got[1][1]["cargo"]}),
            ("objective_upserted", {"state": "completed", "notice": "none", "cargo": got[1][1]["cargo"]}),
            ("mission_ended_push", {"state": "completed", "ends": True, "end": "Complete",
                                    "lines": ["push", "end_mission", "notice"]}),
            ("mission_ended", {"ends": False, "end": "Complete", "lines": None}),
            ("contract_complete", {"ends": False, "end": "Complete", "lines": None}),
            ("reward", {}),
            ("contract_accepted", {"new": True}),
            ("contract_failed", {"ends": True, "end": "Failed", "lines": ["notice"]}),
            ("vehicle_destroyed", {"vehicle_class": "AEGS_Gladius", "by_user": True, "own": False, "level": 2, "reason": "Combat"}),
            ("vehicle_destroyed", {"vehicle_class": "AEGS_Gladius", "by_user": False, "own": False, "level": 1, "reason": "other"}),
            ("commodity_buy", {}),
        ])
        for e in es:
            self.assertLessEqual(set(e), {"t", "kind"} | set(recordread.LOG_FIELDS[e["kind"]]))

    def test_the_plain_printout_leaves_the_objective_pushes_out(self):
        """The lead's ruling on review T591 G1: `record`'s plain printout gains part R's fields and kinds but
        not the objective pushes, which stay in the entries (`--json`) and the checks' log."""
        es = self.entries()
        rec = Rec(self).ctx().rec
        ents = recordread.entries(rec, es)
        out = recordread.render_text(rec, ents, tz=TZ)
        self.assertEqual(sum(1 for e in ents if e["src"] == "LOG" and e["data"]["kind"] == "objective_upserted"), 3)
        self.assertNotIn("objective upserted", out)
        for said in ("objective complete cargo", "commodity buy", "contract accepted new true", "by_user true"):
            self.assertIn(said, out)

    def test_nothing_private_in_the_entries_or_their_text(self):
        es = self.entries()
        blob = json.dumps(es) + "\n".join(recordread._log_text(e) for e in es)
        for s in SECRETS:
            self.assertNotIn(s, blob)

    def test_a_cargo_contract_marks_its_objectives(self):
        log = (HERE / "samples" / "courier.log")
        es, _ok = recordread.log_entries(log)
        objs = [e for e in es if e["kind"] in ("objective_new", "objective_complete")]
        self.assertTrue(objs and all(e["cargo"] is True for e in objs), objs)
        self.assertTrue(all(e["up"] is True for e in objs if e["kind"] == "objective_complete"))


# ---------------------------------------------------------------------------- the projection's `run`

class RunKey(Case):
    def test_run_is_whether_a_plan_run_is_current_never_its_name(self):
        self.assertIs(service.page_projection({"plan": {"run": "SecretRunName"}})["run"], True)
        self.assertIs(service.page_projection({"plan": {"run": None}})["run"], False)
        self.assertIsNone(service.page_projection({})["run"])
        self.assertNotIn("SecretRunName", json.dumps(service.page_projection({"plan": {"run": "SecretRunName"}})))

    def test_the_writer_takes_a_bool_or_null_and_refuses_anything_else(self):
        self.assertIn("run", recorder.PAGE_KEYS)
        for v in (True, False, None):
            self.assertEqual(recorder.PAGE_RULES["run"](v), (True, v))
        for v in ("SecretRunName", 1, [True]):
            self.assertEqual(recorder.PAGE_RULES["run"](v)[0], False)
        rec = Rec(self).page(5000, run=True).page(6000, run="SecretRunName")
        ctx = rec.ctx()
        self.assertIs(recordread.value_at(ctx.rec.page.get("run"), 5500), True)
        self.assertIs(recordread.value_at(ctx.rec.page.get("run"), 6500), True)
        self.assertNotIn(b"SecretRunName", b"".join(p.read_bytes() for p in recordread.recordings(rec.data)))


# ---------------------------------------------------------------------------- item 9's missing line (Dec 10)

class FirmLinesFirst(unittest.TestCase):
    """Item 9 of the Dec 10 3:21 PM recording printed "page differed" with no line for it: the page part's
    line was the thirteenth and `record --checks` prints eight. A firm part's lines come first, a
    recording's firm verdict first, and the printout says how many lines it left out."""

    def test_a_differed_part_leads_and_the_cut_is_said(self):
        r = recordcheck._parts(left=recordcheck.R("agreed", ["press %d" % i for i in range(12)]),
                               page=recordcheck.R("differed", ["page Main follows except at 16:06"]))
        self.assertEqual(r["evidence"][0], "page Main follows except at 16:06")
        out = recordread.render_checks([dict(r, id="9", label="Rocker", bucket="Auto")], 1)
        self.assertIn("page Main follows except at 16:06", out)
        self.assertIn("... 5 more lines (--json lists them)", out)

    def test_a_firm_recording_leads_over_recordings(self):
        from types import SimpleNamespace
        from unittest import mock
        ctxs = [SimpleNamespace(day="2026-12-10", result=recordcheck.R("agreed", ["a%d" % i for i in range(9)])),
                SimpleNamespace(day="2026-12-10", result=recordcheck.R("differed", ["the differing line"]))]
        with mock.patch.object(recordcheck, "CHECKS", (recordcheck._c("Z", "z", "Auto", lambda c: c.result),)):
            item = recordcheck.run_checks(ctxs)[0]
        self.assertEqual((item["verdict"], item["evidence"][0]), ("differed", "2026-12-10 the differing line"))


# ---------------------------------------------------------------------------- checks K8 to K15 (stage RC2)

def ENDT(m, reason="timeout", since_s=1860, record=True, deadline=30):
    return L(m, "mission_ended", ends=True, end="Failed", lines=["end_mission"], reason=reason, since_s=since_s,
             record=record, deadline=deadline, was=False, tracker=False)


class K8(Case):
    def test_a_time_out_end_words_both_readings_and_stays_noted(self):
        v, ev = self.v(recordcheck.k8, Rec(self), [ENDT(10000)])
        self.assertEqual(v, "noted")
        self.assertIn("31 min 0 s after its accept", ev[0])
        self.assertIn("deadline 30, read as minutes 30 min 0 s, as seconds 30 s", ev[0])
        self.assertIn("as minutes the end came 1 min 0 s after it; as seconds the end came 30 min 30 s after it", ev[0])

    def test_another_reason_never_comes_up_and_no_record_has_no_figure(self):
        self.assertEqual(self.v(recordcheck.k8, Rec(self), [ENDT(10000, reason="other")]), (None, []))
        self.assertEqual(self.v(recordcheck.k8, Rec(self), [ENDT(10000, reason=None)]), (None, []))
        v, ev = self.v(recordcheck.k8, Rec(self), [ENDT(10000, record=False, deadline=None)])
        self.assertEqual(v, "noted")
        self.assertIn("no record found for it", ev[0])
        self.assertNotIn("deadline", ev[0])

    def test_not_sent_is_not_yet(self):
        self.assertEqual(self.v(recordcheck.k8, Rec(self, clients=0), [ENDT(10000)]), (None, []))


class K9(Case):
    def logs(self, second):
        live = self.folder()
        (live / "logbackups").mkdir()
        first = GAME_LOG.split("<2026-12-01T10:01:30.000Z>")[0]          # the first contract still held at its end
        (live / "logbackups" / "Game Build(1) 01 Dec 26 (10 09 00).log").write_bytes(first.encode())
        (live / "Game.log").write_bytes(second.encode())
        return live

    def test_an_id_held_at_the_first_logs_end_accepted_anew_in_the_second(self):
        second = GAME_LOG.replace("2026-12-01T10:", "2026-12-01T11:")
        live = self.logs(second)
        prev = live / "logbackups" / "Game Build(1) 01 Dec 26 (10 09 00).log"
        held = recordread.held_at_end(prev)
        self.assertEqual(len(held), 1)
        rows = [{"start": 1, "end": 2, "current": False, "file": prev.name}, {"start": 3, "end": None, "current": True, "file": None}]
        self.assertEqual(recordread._log_before(live, rows, recordread.config.game_log(live)), prev)
        _es, _ok, _ks, again = recordread.log_read(live / "Game.log", prev_ids=held)
        self.assertEqual([h for _, h in again], ["accepted anew"])
        ctx = Rec(self).ctx()
        ctx.again = {"held": 1, "again": [(T0 + 10000, "accepted anew")]}
        r = recordcheck.k9(ctx)
        self.assertEqual(r["verdict"], "noted")
        self.assertIn("named again: accepted anew", r["evidence"][0])
        self.assertIn("1 held at the earlier session's end, 1 named again in this log", r["evidence"][-1])
        blob = json.dumps(r)
        for s in SECRETS:
            self.assertNotIn(s, blob)

    def test_nothing_named_again_or_not_sent_is_not_yet(self):
        ctx = Rec(self).ctx()
        ctx.again = {"held": 2, "again": []}
        self.assertIsNone(recordcheck.k9(ctx))
        ctx = Rec(self, clients=0).ctx()
        ctx.again = {"held": 1, "again": [(T0 + 10000, "an end line")]}
        self.assertIsNone(recordcheck.k9(ctx))


def K10REC(test, cls="AEGS_Gladius", op="MINE", view="mining", rule="operator", **kw):
    rec = Rec(test, **kw).tel(2000, vehicle_class=cls, crew_role="PILOT", in_vehicle=True, locomotion="SEATED").press(10000, 20)
    return rec.page(10500, op=op, view=view, rule=rule) if op else rec


class K10(Case):
    def test_agreed_differed_and_seen(self):
        self.assertEqual(self.v(recordcheck.k10, K10REC(self))[0], "agreed")
        v, ev = self.v(recordcheck.k10, K10REC(self, view="now", rule="else"))
        self.assertEqual(v, "differed")
        self.assertIn("knob 4 (MINE) in AEGS_Gladius", ev[0])
        v, ev = self.v(recordcheck.k10, K10REC(self, op="?", view="now", rule="else"))
        self.assertEqual(v, "seen")
        self.assertIn("MODE word read ?", ev[0])
        self.assertEqual(self.v(recordcheck.k10, K10REC(self, view="cargo", rule="contract"))[0], "noted")

    def test_a_ship_with_a_table_job_and_not_sent_are_not_yet(self):
        from unittest import mock
        real = recordcheck._ship_info
        with mock.patch.object(recordcheck, "_ship_info", lambda cls: dict(real(cls) or {}, job="mining")):
            self.assertEqual(self.v(recordcheck.k10, K10REC(self, cls="DRAK_Golem_Teach")), (None, []))
            self.assertEqual(self.v(recordcheck.k10, K10REC(self, cls="NOPE_Unknown_Ship")), (None, []))
        self.assertEqual(self.v(recordcheck.k10, K10REC(self, clients=0)), (None, []))
        self.assertEqual(self.v(recordcheck.k10, K10REC(self, cls="NOPE_Unknown_Ship")), (None, []))


class K11(Case):
    def test_two_kinds_agree_and_differ(self):
        log = [L(10000, "crimestat", alert="Law:warn"), L(20000, "crime_against_you", alert="Attacked:bad")]
        rec = Rec(self).page(10300, alerts=["Law:warn"])
        r = recordcheck.k11(rec.ctx(log))
        self.assertEqual(r["verdict"], "differed")
        self.assertIn("Law:warn 0 before, 1 within 5 s", r["evidence"][0])
        self.assertTrue(r["evidence"][1].endswith("Attacked:bad 0 before, 0 within 5 s"), r["evidence"])
        rec = Rec(self).page(10300, alerts=["Law:warn"]).page(20200, alerts=["Attacked:bad", "Law:warn"])
        self.assertEqual(self.v(recordcheck.k11, rec, log)[0], "agreed")

    def test_no_alert_a_full_list_or_not_sent(self):
        self.assertEqual(self.v(recordcheck.k11, Rec(self), [L(10000, "crimestat", alert=None)]), (None, []))
        full = ["Law:warn"] * 6
        self.assertEqual(self.v(recordcheck.k11, Rec(self, alerts=full), [L(10000, "fined", alert="Law:warn")])[0], "noted")
        self.assertEqual(self.v(recordcheck.k11, Rec(self, clients=0).page(10300, alerts=["Law:warn"]),
                                [L(10000, "fined", alert="Law:warn")]), (None, []))


def TRK(m):
    return L(m, "contract_accepted", new=True, first_ms=None, was=False, tracker=True)


def WRK(m, view="combat"):
    return L(m, "objective_new", cargo=False, was=True, tracker=False, worked=view)


class K12(Case):
    def test_both_halves_agree(self):
        rec = Rec(self, held=1, pinned=False).page(10300, view="contracts", rule="contracts", held=2).page(40300, view="combat", rule="contract")
        v, ev = self.v(recordcheck.k12, rec, [TRK(10000), WRK(40000)])
        self.assertEqual(v, "agreed")
        self.assertEqual(len(ev), 2)

    def test_each_half_named_when_it_differs(self):
        rec = Rec(self, held=1, pinned=False).page(40300, view="combat", rule="contract")
        v, ev = self.v(recordcheck.k12, rec, [TRK(10000), WRK(40000)])
        self.assertEqual(v, "differed")
        self.assertIn("first half, the tracker", next(e for e in ev if "contracts by contracts wanted" in e))
        rec = Rec(self, held=1, pinned=False, tail=60_000).page(10300, view="contracts", rule="contracts")
        v, ev = self.v(recordcheck.k12, rec, [TRK(10000), WRK(40000)])
        self.assertEqual(v, "differed")
        self.assertIn("second half, the worked contract's view: the page showed contracts by contracts", ev[-1])

    def test_a_pin_or_not_sent_is_not_yet(self):
        rec = Rec(self, held=1, pinned=False).page(10300, view="contracts", rule="contracts").svc(20000, "pin set")
        self.assertEqual(self.v(recordcheck.k12, rec, [TRK(10000), WRK(40000)]), (None, []))
        rec = Rec(self, held=1, pinned=False).page(10300, view="combat", rule="contract", pinned=True)
        self.assertEqual(self.v(recordcheck.k12, rec, [TRK(10000), WRK(40000)]), (None, []))
        rec = Rec(self, held=1, pinned=False, clients=0).page(10300, view="now", rule="else")
        self.assertEqual(self.v(recordcheck.k12, rec, [TRK(10000), WRK(40000)]), (None, []))

    def test_the_condition_is_the_rules_own(self):
        from types import SimpleNamespace
        a = {"mission_id": "a", "title": None, "view": "combat", "accepted": 100.0, "t": 100.0, "worked_t": None}
        b = dict(a, mission_id="b", view="cargo", accepted=200.0, t=200.0)
        st = SimpleNamespace(current_contracts=lambda: [b, a])
        self.assertIs(recordread._tracker_now(st), True)
        a["worked_t"] = 300.0                                   # worked after the newest accept
        self.assertIs(recordread._tracker_now(st), False)
        a["worked_t"], b["view"] = None, "combat"               # one view only
        self.assertIs(recordread._tracker_now(st), False)


class K13(Case):
    def test_three_accepts_three_lines_and_the_longest(self):
        log = [dict(TRK(10000), first_ms=2000), dict(TRK(12000), first_ms=75_000), dict(TRK(14000), first_ms=30_000)]
        v, ev = self.v(recordcheck.k13, Rec(self), log)
        self.assertEqual(v, "noted")
        self.assertEqual(len(ev), 4)
        self.assertIn("the longest of 3: 1 min 15 s", ev[-1])
        self.assertIn("its first objective notice 12 ms later", self.v(recordcheck.k13, Rec(self), [dict(TRK(10000), first_ms=12)])[1][0])

    def test_an_accept_with_no_notice_and_not_sent(self):
        v, ev = self.v(recordcheck.k13, Rec(self), [TRK(10000)])
        self.assertEqual((v, len(ev)), ("noted", 1))
        self.assertIn("no objective notice for it followed", ev[0])
        self.assertEqual(self.v(recordcheck.k13, Rec(self, clients=0), [TRK(10000)]), (None, []))

    def test_the_reader_times_the_first_notice(self):
        p = self.folder() / "Game.log"
        p.write_bytes(GAME_LOG.encode())
        es, _ok, ks, _a = recordread.log_read(p)
        got = [k.get("first_ms") for e, k in zip(es, ks) if e["kind"] == "contract_accepted" and e["new"]]
        self.assertEqual(got, [10, None])


def KILLC(m, listed, cls="VNCL_Blade_PU_AI_VAN"):
    return dict(KILL(m), vehicle_class=cls, listed=listed, lists=None if listed is None else 2)


class K14(Case):
    def test_a_class_in_a_list_and_one_in_none(self):
        v, ev = self.v(recordcheck.k14, Rec(self), [KILLC(10000, True), KILLC(20000, False, "AEGS_Gladius")])
        self.assertEqual(v, "noted")
        self.assertIn("VNCL_Blade_PU_AI_VAN destroyed by you: in a group's list", ev[0])
        self.assertIn("AEGS_Gladius destroyed by you: in no group's list of the leading contract's 2 group lists", ev[1])

    def test_no_encounter_or_not_sent(self):
        self.assertEqual(self.v(recordcheck.k14, Rec(self), [KILLC(10000, None)]), (None, []))
        self.assertEqual(self.v(recordcheck.k14, Rec(self, clients=0), [KILLC(10000, True)]), (None, []))

    def test_the_lists_come_from_the_whole_table(self):
        briefs = {"contracts": {"Sub_X": {"sub_of": "Top_X"}, "Top_X": {"encounter": "e1", "deadline": 300}, "None_X": {"encounter": None}},
                  "encounters": {"e1": {"classes": [["A_One", "A_Two"], None, ["B_One"]]}}}
        self.assertEqual(recordread._class_lists(briefs, "Sub_X"), [["A_One", "A_Two"], ["B_One"]])
        self.assertIsNone(recordread._class_lists(briefs, "None_X"))
        self.assertEqual(recordread._brief_row(briefs, "Sub_X")["deadline"], 300)
        f = self.folder() / "briefs.json"
        f.write_text(json.dumps(briefs), encoding="utf-8")
        self.assertEqual(recordread.load_briefs(f)["encounters"]["e1"]["classes"][2], ["B_One"])


class K15(Case):
    def rec(self, **kw):
        return (Rec(self, **kw).tel(2000, locomotion="ON_FOOT", crew_role="UNSPECIFIED")
                .tel(42000, locomotion="SEATED", crew_role="PILOT", vehicle_class="DRAK_Golem").press(50000, 5))

    def test_noted_with_the_presses_and_the_seat(self):
        v, ev = self.v(recordcheck.k15, self.rec(tail=200_000), [L(10000, "channel_joined", own=True)])
        self.assertEqual(v, "noted")
        self.assertIn("1 press in 3 min, the first 40 s after (MTQ 5)", ev[0])
        self.assertIn("locomotion ON_FOOT then SEATED, crew_role UNSPECIFIED then PILOT; seated 32 s after, in DRAK_Golem", ev[0])

    def test_not_own_short_or_not_sent_is_not_yet(self):
        self.assertEqual(self.v(recordcheck.k15, self.rec(tail=200_000), [L(10000, "channel_joined", own=False)]), (None, []))
        self.assertEqual(self.v(recordcheck.k15, self.rec(), [L(10000, "channel_joined", own=True)]), (None, []))  # ends inside 3 min
        self.assertEqual(self.v(recordcheck.k15, self.rec(tail=200_000, clients=0), [L(10000, "channel_joined", own=True)]), (None, []))

    def test_the_reader_reads_own_from_the_owner(self):
        add = ("<2026-12-01T10:00:20.000Z> [Notice] <SHUDEvent_OnNotification> Added notification \"You have joined channel "
               "'Drake Golem : %s'.\n<2026-12-01T10:00:20.000Z> : \" [11] to queue. New queue size: 1, MissionId: "
               "[00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]\n")
        login = ("<2026-12-01T10:00:02.000Z> [Notice] <Legacy login response> [CIG-net] User Login Success - "
                 "Handle[CanaryHandleZ] - Time[900000000001] [Team_GameServices][Login]\n")
        text = GAME_LOG.replace("<2026-12-01T10:01:00.000Z>", login + (add % "CanaryHandleZ") + (add % "SomeoneElseY").replace(
            "10:00:20", "10:00:40") + "<2026-12-01T10:01:00.000Z>", 1)
        p = self.folder() / "Game.log"
        p.write_bytes(text.encode())
        es, _ok = recordread.log_entries(p)
        self.assertEqual([e["own"] for e in es if e["kind"] == "channel_joined"], [True, False])
        self.assertNotIn("Drake Golem", json.dumps(es))


class RC2Reader(Case):
    """Stage RC2's facts from an invented log: the time-out word, the law notice's alert word, and nothing
    private anywhere in the facts or in the eight checks' results over them."""

    def test_the_time_out_word_and_the_alert_word(self):
        text = GAME_LOG.replace("Reason[Mission Ended]", "Reason[Delivery Window Expired]")
        text = text.replace("<2026-12-01T10:09:00.000Z>", "<2026-12-01T10:07:00.000Z> [Notice] <SHUDEvent_OnNotification> Added "
                            "notification \"CrimeStat Rating Increased: \" [3] to queue. New queue size: 2, MissionId: "
                            "[00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]\n"
                            "<2026-12-01T10:09:00.000Z>")
        p = self.folder() / "Game.log"
        p.write_bytes(text.encode())
        es, _ok, ks, _a = recordread.log_read(p, briefs={"contracts": {}, "encounters": {}})
        end = next(k for e, k in zip(es, ks) if e["kind"] == "mission_ended")
        self.assertEqual((end["reason"], end["since_s"], end["record"], end["deadline"]), ("timeout", 120, False, None))
        law = [k["alert"] for e, k in zip(es, ks) if e["kind"] == "crimestat"]
        self.assertEqual(law, ["Law:warn"])
        self.assertEqual(es, recordread.log_entries(p)[0])              # the printed entries stay RC1's
        p.write_bytes(GAME_LOG.encode())
        self.assertEqual(next(k for e, k in zip(*recordread.log_read(p)[::2]) if e["kind"] == "mission_ended")["reason"], "other")
        blob = json.dumps([es, ks])
        for s in SECRETS + ("Delivery Window Expired",):
            self.assertNotIn(s, blob)

    def test_nothing_private_in_the_checks_results(self):
        p = self.folder() / "Game.log"
        p.write_bytes(GAME_LOG.replace("Reason[Mission Ended]", "Reason[Time expired]").encode())
        es, _ok, ks, _a = recordread.log_read(p)
        log = [dict(e, **k) for e, k in zip(es, ks)]
        ctx = Rec(self, tail=600_000).ctx([dict(e, t=T0 + 1000 + (e["t"] - es[0]["t"])) for e in log])
        ctx.again = {"held": 1, "again": [(T0 + 5000, "an end line")]}
        out = [getattr(recordcheck, k.lower())(ctx) for k in K_IDS[7:]]
        self.assertEqual(out[0]["verdict"], "noted")                    # K8 came up
        blob = json.dumps(out)
        for s in SECRETS + ("Time expired",):
            self.assertNotIn(s, blob)


if __name__ == "__main__":
    unittest.main()
