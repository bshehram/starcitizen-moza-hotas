"""T787 (plan T781 §4.6, stage K3; KY-S1 to KY-S4, KY-S6): the item in the user's right hand.

The log's `<AttachmentReceived>` lines on the hand's port make `item_drawn`, a head's `item_head`, a
stow `item_stowed` (events.py), and the state keeps `held` (state.py): set by a draw, its head by a
head's line within HEAD_MS, ended by the stow, replaced by another draw, cleared by the user's new body,
a quit and the session's start. The item's id never leaves the state. samples/held/held_tools.log is cut
in the shape of the user's logs (F17, F18) with an invented name and invented ids; it sits in a folder
of its own so that the tests that replay every sample (views_baseline.py) do not take it up.
"""
import json
import unittest

import scdash_testlib as lib
from scdash import board, events as E, pipeline, recordread, state as S
from scdash.state import State
from scdash.summary import build_summary

SAMPLE = "held/held_tools.log"
FIRST = '<2026-12-01T10:00:00.000Z> BackupNameAttachment=" Build(13220821) 01 Dec 26 (02 00 00)"  -- used by backup system'
LOGIN = ("<2026-12-01T10:00:10.000Z> [Notice] <Legacy login response> [CIG-net] User Login Success - "
         "Handle[Pilot_One] - Time[900000000001] [Team_GameServices][Login]")
IDS = ("900000000001", "900000000002", "900000000004", "900000000005", "900000000006", "900000000007",
       "900000000008", "900000000012", "900000000014", "900000000019")


def att(ms, cls, item_id, port, player="Pilot_One"):
    """An attachment line at 10:01:00 plus `ms` milliseconds, in the shape of the user's logs."""
    s, m = divmod(ms, 1000)
    return ("<2026-12-01T10:01:%02d.%03dZ> [Notice] <AttachmentReceived> Player[%s] Attachment[%s_%s, %s, %s] "
            "Status[persistent] Port[%s] Elapsed[61.044022] [Team_CoreGameplayFeatures][Inventory]"
            % (s, m, player, cls, item_id, cls, item_id, port))


def draw(ms, cls="grin_multitool_01", item_id="900000000021", player="Pilot_One"):
    return att(ms, cls, item_id, "weapon_attach_hand_right", player)


def head(ms, cls="grin_multitool_01_tractorbeam", item_id="900000000022", player="Pilot_One"):
    return att(ms, cls, item_id, "module_attach", player)


def stow(ms, cls="grin_multitool_01", item_id="900000000021", port="utility_attach_1", player="Pilot_One"):
    return att(ms, cls, item_id, port, player)


def body(ms, item_id="900000000023", player="Pilot_One"):
    return att(ms, "body_01_noMagicPocket", item_id, "Body_ItemPort", player)


def parse(lines):
    p = E.EventParser()
    p.begin(FIRST.encode())
    data = [x.encode("utf-8") for x in lines]
    offs, pos = [], 0
    for x in data:
        offs.append(pos)
        pos += len(x) + 1
    p.lines(data, offs)
    p.flush()
    return p.take()


def others(ms, n=E.MAX_HAND_PLAYERS + 2):
    """Draws by `n` other players, one a millisecond from `ms` (more than the parser remembers)."""
    return [draw(ms + k, "grin_tractor_01", "9000000001%02d" % k, player="Other_%d" % k) for k in range(n)]


def feed(p, lines):
    """Lines into a parser that has begun: the events they make."""
    data = [x.encode("utf-8") for x in lines]
    p.lines(data, [k * 400 for k in range(len(data))])
    p.flush()
    return p.take()


def run(lines, login=True):
    """A State fed the lines (after the session's first line and the login): (state, [held after each event])."""
    st = State(lib.NAMES)
    trace = []
    for ev in parse([FIRST] + ([LOGIN] if login else []) + list(lines)):
        st.apply(ev)
        trace.append(None if st.held is None else dict(st.held))
    return st, trace


class HandEventsTest(unittest.TestCase):
    """The event layer: which lines make which events, and which make none."""

    def kinds(self, lines):
        return [(e.kind,) + tuple(getattr(e, f) for f in ("item_class", "item_id") if hasattr(e, f))
                for e in parse([FIRST] + lines) if e.kind != "session_start"]

    def test_a_draw_its_head_and_its_stow(self):
        self.assertEqual(self.kinds([draw(0), head(0), stow(20200)]),
                         [("item_drawn", "grin_multitool_01", "900000000021"),
                          ("item_head", "grin_multitool_01_tractorbeam"),
                          ("item_stowed", "900000000021")])

    def test_lines_that_cannot_matter_make_no_event(self):
        # nothing drawn: a stow-shaped line, a head and a magazine make no event (the event flood rule)
        self.assertEqual(self.kinds([stow(0), head(1), att(2, "grin_tractor_01_mag", "900000000024", "magazine_attach")]), [])
        # an item drawn: another id on another port makes none; the stow ends the memory, so a second
        # stow of the same id, and a head after it, make none either
        self.assertEqual(self.kinds([draw(0), att(1, "grin_multitool_energy_01_mag", "900000000024", "magazine_attach"),
                                     stow(500), stow(600), head(700)]),
                         [("item_drawn", "grin_multitool_01", "900000000021"), ("item_stowed", "900000000021")])
        # the body's line still makes its own event, unchanged, and ends the parser's memory of the hand
        evs = [e for e in parse([FIRST, draw(0), body(10), stow(20)]) if e.kind != "session_start"]
        self.assertEqual([e.kind for e in evs], ["item_drawn", "body_received"])
        self.assertEqual((evs[1].player, evs[1].item_id), ("Pilot_One", "900000000023"))

    def test_a_new_session_forgets_the_hand(self):
        second = FIRST.replace("(02 00 00)", "(03 00 00)")
        evs = [e.kind for e in parse([FIRST, draw(0), second, stow(10)])]
        self.assertEqual(evs, ["session_start", "item_drawn", "session_start"])

    def test_each_player_has_a_hand_and_the_memory_is_bounded(self):
        lines = [draw(0, player="Pilot_One"), draw(1, item_id="900000000031", player="Other_Pilot"),
                 stow(2, player="Pilot_One"), stow(3, item_id="900000000031", player="Other_Pilot")]
        self.assertEqual([(e.kind, e.player) for e in parse([FIRST] + lines) if e.kind != "session_start"],
                         [("item_drawn", "Pilot_One"), ("item_drawn", "Other_Pilot"),
                          ("item_stowed", "Pilot_One"), ("item_stowed", "Other_Pilot")])
        p = E.EventParser()
        many = [draw(k, item_id="9000000001%02d" % k, player="P%d" % k) for k in range(E.MAX_HAND_PLAYERS + 5)]
        p.begin(FIRST.encode())
        data = [x.encode() for x in [FIRST] + many]
        p.lines(data, [k * 400 for k in range(len(data))])
        p.flush()
        p.take()
        self.assertEqual(len(p._drawn), E.MAX_HAND_PLAYERS)
        # the oldest players go first, but never the session's first player (P0 here; T799)
        self.assertEqual(list(p._drawn), ["P0"] + ["P%d" % k for k in range(6, E.MAX_HAND_PLAYERS + 5)])

    def test_the_sessions_first_player_is_never_forgotten(self):
        # T799 (review T795 finding 1, its check A5): the draws of more players than the memory holds,
        # after the user's, do not drop the user's, so the user's stow still makes its event
        evs = [(e.kind, getattr(e, "player", None)) for e in parse([FIRST, draw(0)] + others(10) + [stow(2000)])]
        self.assertEqual(evs[-1], ("item_stowed", "Pilot_One"))
        # a body line names the session's first player as well as a draw does
        lines = [FIRST, body(0), draw(5, "grin_tractor_01", "900000000031", player="Early_Pilot"), draw(9)]
        evs = [(e.kind, getattr(e, "player", None)) for e in parse(lines + others(10) + [stow(2000)])]
        self.assertEqual(evs[-1], ("item_stowed", "Pilot_One"))
        # a new session, and the parser's reset, forget the first player: the next session's first is kept
        second = FIRST.replace("(02 00 00)", "(03 00 00)")
        later = [draw(3000, "grin_tractor_01", "900000000031", player="Next_Pilot")] + others(3010) + \
                [stow(5000, "grin_tractor_01", "900000000031", player="Next_Pilot")]
        evs = [(e.kind, getattr(e, "player", None)) for e in parse([FIRST, draw(0), second] + later)]
        self.assertEqual(evs[-1], ("item_stowed", "Next_Pilot"))
        p = E.EventParser()
        p.begin(FIRST.encode())
        feed(p, [FIRST, draw(0)])
        p.reset()                     # and with no session line after it (a log read from an offset)
        p.begin(second.encode())
        evs = [(e.kind, getattr(e, "player", None)) for e in feed(p, later)]
        self.assertEqual(evs[-1], ("item_stowed", "Next_Pilot"))

    def test_a_port_or_an_id_out_of_range_makes_no_event(self):
        # T799 (review T795 finding 2, its mutants M13 and M14), with an item drawn so that a stow's line
        # would be passed on: a port with a character outside [A-Za-z0-9_] makes no stow, an id of 21
        # digits no draw, and an id of 20 digits makes one
        drawn = [("item_drawn", "grin_multitool_01", "900000000021")]
        for port in ("utility-attach_1", "wep_stocked-2", "wep_stocked.2"):
            self.assertEqual(self.kinds([draw(0), stow(100, port=port)]), drawn, port)
        self.assertEqual(self.kinds([draw(0, item_id="9" * 21)]), [])
        self.assertEqual(self.kinds([draw(0, item_id="9" * 20)]), [("item_drawn", "grin_multitool_01", "9" * 20)])
        self.assertEqual(self.kinds([draw(0), stow(100, item_id="9" * 21)]), drawn)

    def test_malformed_and_overlong_lines_make_nothing(self):
        bad = [
            draw(0).replace("Port[weapon_attach_hand_right]", "Port[weapon-attach]"),
            draw(0).replace(", grin_multitool_01, ", ", grin-multitool, "),
            draw(0).replace(", 900000000021]", ", 9000x0000021]"),
            draw(0).replace(" Status[persistent]", ""),
            draw(0).replace("Attachment[grin_multitool_01_900000000021, ", "Attachment["),
            draw(0, player="P" * 10000),                                      # a 10,000-character name
            draw(0).replace(" Elapsed[", " " + "x" * 10000 + " Elapsed["),     # a valid line padded after its port
            draw(0).replace("Attachment[grin_multitool_01_", "Attachment[" + "g" * 10000),
            draw(0).replace("Port[weapon_attach_hand_right]", "Port[weapon_attach_hand_right" + "_" * 10000 + "]"),
        ]
        self.assertGreater(min(len(x) for x in bad[5:]), 10000)
        for line in bad:
            evs = [e for e in parse([FIRST, line]) if e.kind != "session_start"]
            self.assertEqual(evs, [], line[:160])

    def test_round_trip(self):
        for e in parse([FIRST, draw(0), head(0), stow(5)]):
            self.assertEqual(E.event_from_dict(json.loads(json.dumps(e.to_dict()))), e)
        self.assertIs(E.EVENT_TYPES["item_drawn"], E.ItemDrawn)
        self.assertIs(E.EVENT_TYPES["item_head"], E.ItemHead)
        self.assertIs(E.EVENT_TYPES["item_stowed"], E.ItemStowed)


class HeldTest(unittest.TestCase):
    """KY-S1, KY-S2, KY-S6: the state's `held`."""

    def test_draw_then_stow(self):
        st, trace = run([draw(0), stow(20200)])
        self.assertEqual(trace[-2], {"class": "grin_multitool_01", "id": "900000000021",
                                     "t": trace[-2]["t"], "head": None})
        self.assertIsNone(trace[-1])
        self.assertIsNone(st.held)

    def test_draw_swap_stow(self):
        st, trace = run([draw(0), draw(3000, "grin_tractor_01", "900000000025"),
                         stow(3500),                     # the first item's id: the parser makes no event of it
                         stow(9000, "grin_tractor_01", "900000000025", "wep_stocked_2")])
        self.assertEqual([None if h is None else h["class"] for h in trace[-3:]],
                         ["grin_multitool_01", "grin_tractor_01", None])
        # and the state alone: a stow event of an id not held changes nothing, the held id's ends it
        st, _ = run([draw(0), draw(3000, "grin_tractor_01", "900000000025")])
        st.apply(E.ItemStowed(st.session["id"], 10 ** 6, st.session["last_t"] + 1, "Pilot_One", "900000000021"))
        self.assertEqual(st.held["class"], "grin_tractor_01")
        st.apply(E.ItemStowed(st.session["id"], 10 ** 6 + 1, st.session["last_t"] + 1, "Pilot_One", "900000000025"))
        self.assertIsNone(st.held)

    def test_a_stow_on_any_other_port_ends_it(self):
        for port in ("wep_stocked_2", "wep_stocked_3", "utility_attach_1", "utility_attach_2", "inventory_pocket",
                     "wep_sidearm", "weapon_attach_hand_left"):
            st, _ = run([draw(0), stow(100, port=port)])
            self.assertIsNone(st.held, port)

    def test_the_head(self):
        for ms, want in ((0, "grin_multitool_01_tractorbeam"), (1, "grin_multitool_01_tractorbeam"),
                         (50, "grin_multitool_01_tractorbeam"), (51, None), (1000, None)):
            st, _ = run([draw(10000), head(10000 + ms)])
            self.assertEqual(st.held["head"], want, ms)
        st, _ = run([draw(10000), stow(10010), head(10020)])               # after a stow: nothing to take it
        self.assertIsNone(st.held)
        st, _ = run([draw(10000), stow(10010), draw(10030, "grin_tractor_01", "900000000025"), head(10100)])
        self.assertIsNone(st.held["head"], "70 ms after the draw of the item held")
        st, _ = run([head(10000), draw(10000)])                            # a head before the draw: not its head
        self.assertIsNone(st.held["head"])
        # a head's line written after the draw but stamped 10 ms before it: not its head (T799, review
        # T795 finding 2, its mutant M3 and probe A9)
        st, _ = run([draw(10000), head(9990)])
        self.assertEqual((st.held["class"], st.held["head"]), ("grin_multitool_01", None))

    def test_a_body_a_quit_and_a_session_clear_it(self):
        st, _ = run([draw(0), body(5000)])
        self.assertIsNone(st.held, "the user's new body")
        st, _ = run([draw(0), body(5000, player="Other_Pilot")])
        self.assertEqual(st.held["class"], "grin_multitool_01", "another player's body changes nothing")
        quit_line = ("<2026-12-01T10:02:00.000Z> [Notice] <SystemQuit> CSystem::Quit invoked with - cause=30016, "
                     "reason=Quit via console command, exitCode=0, thread id=1, main thread id=1 [Team_Unknown][System]")
        st, _ = run([draw(0), quit_line])
        self.assertIsNone(st.held, "the session's end")
        st, trace = run([draw(0), FIRST.replace("(02 00 00)", "(03 00 00)")])
        self.assertIsNotNone(trace[-2])
        self.assertIsNone(st.held, "a new session")

    def test_another_players_lines_change_nothing(self):
        st, _ = run([draw(0, player="Other_Pilot")])
        self.assertIsNone(st.held)
        st, _ = run([draw(0), draw(10, "grin_tractor_01", "900000000025", player="Other_Pilot"),
                     head(20, player="Other_Pilot"), stow(30, player="Other_Pilot")])
        self.assertEqual((st.held["class"], st.held["head"]), ("grin_multitool_01", None))
        # before the login line (a log fragment), any name counts, as for the body (State._mine)
        st, _ = run([draw(0, player="Someone")], login=False)
        self.assertEqual(st.held["class"], "grin_multitool_01")

    def test_the_users_stow_after_other_players_draws_ends_it(self):
        # T799 (review T795 finding 1, its check A5): more players than the parser remembers draw after
        # the user; the user's stow still ends `held`
        st, trace = run([draw(0)] + others(10) + [stow(2000)])
        self.assertEqual(trace[-2]["class"], "grin_multitool_01")
        self.assertIsNone(st.held)

    def test_another_players_stow_of_the_held_id_changes_nothing(self):
        # T799 (review T795 finding 2, its mutant M10): the state's own player check on a stow. Through
        # the parser, another player's stow of the held id reaches the state only after that player's
        # own draw of the same id, as a crafted log could have it
        st, _ = run([draw(0), draw(10, player="Other_Pilot"), stow(20, player="Other_Pilot")])
        self.assertEqual(st.held["class"], "grin_multitool_01")
        # and the state alone, given the event: another player's changes nothing, the user's ends it
        st, _ = run([draw(0)])
        st.apply(E.ItemStowed(st.session["id"], 10 ** 6, st.session["last_t"] + 1, "Other_Pilot", "900000000021"))
        self.assertEqual(st.held["class"], "grin_multitool_01")
        st.apply(E.ItemStowed(st.session["id"], 10 ** 6 + 1, st.session["last_t"] + 1, "Pilot_One", "900000000021"))
        self.assertIsNone(st.held)

    def test_malformed_overlong_and_foreign_lines_change_nothing(self):
        bad = [draw(5, "grin-tractor"), draw(5, player="P" * 10000), stow(5, port="x" * 10000),
               stow(5).replace(" Status[persistent]", ""), draw(5, player="Other_Pilot"),
               stow(5, player="Other_Pilot"), "<2026-12-01T10:01:00.005Z> [Notice] <AttachmentReceived> " + "]" * 9000]
        for line in bad:
            for start in ([], [draw(0)]):
                before, _ = run(start)
                st, _ = run(start + [line])
                self.assertEqual(st.held, before.held, line[:120])
                self.assertEqual(st.session["unreadable"], 0, line[:120])

    def test_the_load_burst_ends_with_nothing_held(self):
        burst = [draw(0, "grin_tractor_01", "900000000025"), stow(1503, "grin_tractor_01", "900000000025", "wep_stocked_2"),
                 draw(1643, "behr_sniper_ballistic_01", "900000000026"),
                 stow(14163, "behr_sniper_ballistic_01", "900000000026", "wep_stocked_3"),
                 draw(17355, "crlf_medgun_01", "900000000027"), stow(18878, "crlf_medgun_01", "900000000027", "wep_sidearm"),
                 draw(19106), head(19106, "grin_multitool_01_salvage_repair"), stow(22544), head(22544, "grin_multitool_01_salvage_repair")]
        st, trace = run(burst)
        self.assertIsNone(st.held)
        # the head's line after the stow makes no event (the parser's memory ended with the stow)
        self.assertEqual([None if h is None else (h["class"], h["head"]) for h in trace[-9:]],
                         [("grin_tractor_01", None), None, ("behr_sniper_ballistic_01", None), None,
                          ("crlf_medgun_01", None), None, ("grin_multitool_01", None),
                          ("grin_multitool_01", "grin_multitool_01_salvage_repair"), None])


class SampleTest(unittest.TestCase):
    """KY-S3 and KY-S4 over samples/held/held_tools.log."""

    @classmethod
    def setUpClass(cls):
        cls.reader = pipeline.read_whole(lib.sample_path(SAMPLE), lib.NAMES)
        cls.data = lib.sample_bytes(SAMPLE)

    def test_the_maxlift_is_held_exactly_between_its_draws_and_stows(self):
        # the sample's line numbers where `held` changes, and what it is from there on
        multi = ("grin_multitool_01", None)
        want = {13: ("grin_tractor_01", None), 15: None, 17: ("behr_sniper_ballistic_01", None), 21: None,
                25: ("crlf_medgun_01", None), 27: None, 29: multi,
                30: ("grin_multitool_01", "grin_multitool_01_salvage_repair"), 33: None,
                38: ("grin_tractor_01", None), 40: None, 43: ("grin_tractor_01", None), 46: None,
                48: ("grin_tractor_01", None), 50: None}
        st = State(lib.NAMES)
        now = None
        lines_seen = set()
        for ev in self.reader.events:
            st.apply(ev)
            line = self.data.count(b"\n", 0, ev.offset) + 1
            lines_seen.add(line)
            if line in want:
                now = want[line]
            got = None if st.held is None else (st.held["class"], st.held["head"])
            self.assertEqual(got, now, "after line %d" % line)
        self.assertTrue(set(want) <= lines_seen, "every change line made an event")
        draws = [ev for ev in self.reader.events if ev.kind == "item_drawn" and ev.item_class == "grin_tractor_01"]
        self.assertEqual(len(draws), 4, "the burst's and the three after it")
        self.assertIsNone(self.reader.state.held)

    def test_no_line_that_cannot_matter_made_an_event(self):
        kinds = [ev.kind for ev in self.reader.events if ev.kind.startswith("item_") and ev.kind != "item_lost"]
        self.assertEqual(kinds.count("item_drawn"), 7)
        self.assertEqual(kinds.count("item_stowed"), 7)
        self.assertEqual(kinds.count("item_head"), 2, "the draw's head, and the one 9.7 s after a MaxLift draw")

    def test_the_id_leaves_the_state_nowhere(self):
        st = State(lib.NAMES)
        outs = []
        for ev in self.reader.events:
            st.apply(ev)
            if st.held is not None:
                pub, priv = st.to_dict(), st.to_dict(private=True)
                self.assertEqual(set(pub["held"]), {"class", "t", "head"})
                outs += [pub, priv, board.build(st, now=ev.t + 1), build_summary(st, False, ev.t)]
        outs.append(self.reader.state.to_dict())
        outs.append(build_summary(self.reader.state, True))
        outs.append(list(self.reader.all_lines))
        outs.append(list(recordread.log_read(lib.sample_path(SAMPLE), names=lib.NAMES)))
        self.assertGreater(len(outs), 20)
        text = json.dumps(outs, default=str)
        self.assertIn("grin_tractor_01", text, "the class is there")
        for i in IDS:
            self.assertNotIn(i, text, i)
        self.assertNotIn("900000000", text, "no id of the sample at all")

    def test_the_sample_is_the_users_shape_with_invented_values(self):
        text = self.data.decode("ascii")
        self.assertEqual(set(lib_names(text)), {"Pilot_Example"})
        self.assertTrue(all(i.startswith("9000000000") for i in _ids(text)))


def lib_names(text):
    import re
    return re.findall(r"(?:Player|Handle)\[([^\]]+)\]", text)


def _ids(text):
    import re
    return re.findall(r"\b\d{12}\b", text)


if __name__ == "__main__":
    unittest.main()
