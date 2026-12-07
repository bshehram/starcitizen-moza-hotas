"""T391: the name scrubber keeps its property for every gap character.

A gap character is one `words.clean_text` drops (the C0 and C1 controls, the bidi controls, lone
surrogates) or one a page shows as nothing and `clean_text` keeps (Unicode's default-ignorable code
points, the five zero-width ones among them): 6,284 code points. In a text that holds one, every
seen name (another player's, a forgotten one, the user's handle) that is a whole word in some
reading of the text (each run of gap characters read as nothing, or as the edge of the text) is
hidden, names that overlap together, and nothing else is replaced (dashboard/CLAUDE.md,
"Interfaces from stage 1").

The cases are named as the design names them: G1 to G9 the classes of gap character, S1 to S14
where it sits, W1 to W3 who the name is, N1 to N26 the named cases. Every character is built with
chr() here, and the behavior tests never read the new names of `words` or `state` (only the gap-set
tests and the guards that count do), so run against the code before T391 a test that leaks fails by
its own assertion, which shows the name. Handles are invented.
"""
import functools
import json
import random
import re
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import scdash_testlib as lib
from scdash import board, catalog, pipeline, timeline
from scdash import state as S
from scdash.words import clean_text
from test_review3 import HEAD, NAMES, Lines, notice

OTHER, YOU = "another player", "you"
NAME, ME, GONE = "Bob_Pilot", "My-Handle_7", "Evil_00000"
BEL, ESC, TAB = chr(0x07), chr(0x1B), chr(0x09)
ZW, ZWJ, BOM, VS16 = chr(0x200B), chr(0x200D), chr(0xFEFF), chr(0xFE0F)
LS = chr(0x2028)
MID = "e0000302-0000-4000-8000-000000000302"

# 7.1: the classes, with the code points the grid uses. G8 and G9 are kept (published outside a
# replaced span); the rest are dropped.
CLASSES = {"G1": [0x0000], "G2": [0x0007, 0x001B, 0x001F], "G3": [0x007F, 0x0085, 0x009F],
           "G4": [0x061C, 0x200E, 0x200F], "G5": [0x202A, 0x202E], "G6": [0x2066, 0x2069],
           "G7": [0xD800, 0xDFFF], "G8": [0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF],
           "G9": [0x00AD, 0x034F, 0x180E, 0x2062, 0x3164, 0xFE0F, 0xE0041]}
KEPT_CLASSES = {"G8", "G9"}
# What clean_text drops (2,122 code points), and the kept invisible characters (4,162): DESIGN 5.1,
# written here as numbers.
DROPPED_RANGES = [(0x00, 0x08), (0x0B, 0x0C), (0x0E, 0x1F), (0x7F, 0x9F), (0x061C, 0x061C),
                  (0x200E, 0x200F), (0x202A, 0x202E), (0x2066, 0x2069), (0xD800, 0xDFFF)]
SPACE_KIND = [0x09, 0x0A, 0x0D, 0x2028, 0x2029]
INVISIBLE_RANGES = [(0x00AD, 0x00AD), (0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5),
                    (0x180B, 0x180F), (0x200B, 0x200D), (0x2060, 0x2065), (0x206A, 0x206F),
                    (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0),
                    (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF)]
ZERO_WIDTH = [0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF]


def _expand(ranges):
    out = set()
    for lo, hi in ranges:
        out.update(range(lo, hi + 1))
    return out


@functools.lru_cache(maxsize=None)
def walk():
    """Every code point asked of clean_text once: (dropped, turned into a space)."""
    dropped, spaced = set(), set()
    for cp in range(0x110000):
        out = clean_text("A" + chr(cp) + "B")
        if out == "AB":
            dropped.add(cp)
        elif out == "A B" and cp != 0x20:
            spaced.add(cp)
        elif out != "A" + chr(cp) + "B":
            raise AssertionError("clean_text gives %s for U+%04X" % (ascii(out), cp))
    return frozenset(dropped), frozenset(spaced)


def gap_code_points():
    """The 6,284: what clean_text drops, found by asking it, and the list of DESIGN 5.1."""
    return sorted(walk()[0] | _expand(INVISIBLE_RANGES))


def plain_state():
    st = S.State()
    st.me["handle"] = ME
    for n in (NAME, "Bob", "Al-Jones"):
        st._other(n)
    return st


def flood(st, count=None):
    for i in range(S.MAX_OTHERS + 300 if count is None else count):
        st._other("Evil_%05d" % i)


@functools.lru_cache(maxsize=None)
def forgot_state():
    """W3's state: Evil_00000 forgotten after a flood of MAX_OTHERS + 300 names. The flood's last
    names are forgotten too, so that no name still known has a forgotten name's length: the search
    must try the forgotten names' own lengths (M22)."""
    st = S.State()
    st.me["handle"] = ME
    flood(st)
    st._forget(list(st._others))
    for n in (NAME, "Bob", "Al-Jones"):
        st._other(n)
    assert GONE not in st._others and "Evil_00001" not in st._others
    return st


def lengths_state(lengths, forgotten=False, me=ME):
    st = S.State()
    st.me["handle"] = me
    if forgotten:
        flood(st)
    for i, n in enumerate(lengths):
        st._other(("N%03d" % i + "q" * 200)[:n])
    return st


WHO = {"W1": (NAME, OTHER), "W2": (ME, YOU), "W3": (GONE, OTHER)}


def grid_case(case, g, k, name, word):
    """7.2: the text and the published text of one place S1 to S14."""
    return {
        "S1": ("Escort" + g + name + " home", "Escort" + k + word + " home"),
        "S2": ("Escort " + name + g + "home", "Escort " + word + k + "home"),
        "S3": ("Escort" + g + name + g + "home", "Escort" + k + word + k + "home"),
        "S4": ("Escort 7" + g + name + " home", "Escort 7" + k + word + " home"),
        "S5": ("x_" + g + name + " home", "x_" + k + word + " home"),
        "S6": ("x-" + g + name + " home", "x-" + k + word + " home"),
        "S7": ("Escort " + name[:3] + g + name[3:] + " home", "Escort " + word + " home"),
        "S8": ("Escort" + g + name[:3] + g + name[3:] + g + "home", "Escort" + k + word + k + "home"),
        "S9": ("Escort" + g * 3 + name + " home", "Escort" + k * 3 + word + " home"),
        "S10": ("Escort " + name[:4] + g * 3 + name[4:] + " home", "Escort " + word + " home"),
        "S11": (g + name + " home", k + word + " home"),
        "S12": ("Escort " + name + g, "Escort " + word + k),
        "S13": (g + name + g, k + word + k),
        "S14": (g.join(name), word),
    }[case]


CASES = ["S%d" % i for i in range(1, 15)]


def shown(text):
    """A text as a page shows it: no gap character (built here, not read from words)."""
    gaps = _expand(DROPPED_RANGES) | _expand(INVISIBLE_RANGES)
    return "".join(ch for ch in text if ord(ch) not in gaps)


class TheGrid(unittest.TestCase):
    """7.1 and 7.2: 9 classes x 14 places x 3 whos, the exact published text; and N13, each
    published text scrubbed again gives it back."""

    def check(self, case, who):
        name, word = WHO[who]
        st = forgot_state() if who == "W3" else plain_state()
        for cls, cps in CLASSES.items():
            for cp in cps:
                g = chr(cp)
                k = g if cls in KEPT_CLASSES else ""
                text, want = grid_case(case, g, k, name, word)
                with self.subTest(case=case, cls=cls, who=who, cp="U+%04X" % cp):
                    self.assertEqual(ascii(st.scrub(text)), ascii(want))

    def test_s1_before_after_a_letter(self):
        for who in WHO:
            self.check("S1", who)

    def test_s2_after_before_a_letter(self):
        for who in WHO:
            self.check("S2", who)

    def test_s3_both_sides(self):
        for who in WHO:
            self.check("S3", who)

    def test_s4_before_after_a_digit(self):
        for who in WHO:
            self.check("S4", who)

    def test_s5_before_after_an_underscore(self):
        for who in WHO:
            self.check("S5", who)

    def test_s6_before_after_a_hyphen(self):
        for who in WHO:
            self.check("S6", who)

    def test_s7_inside_the_name(self):
        for who in WHO:
            self.check("S7", who)

    def test_s8_inside_and_at_both_sides(self):
        for who in WHO:
            self.check("S8", who)

    def test_s9_three_in_a_row_before(self):
        for who in WHO:
            self.check("S9", who)

    def test_s10_three_in_a_row_inside(self):
        for who in WHO:
            self.check("S10", who)

    def test_s11_at_the_start_of_the_text(self):
        for who in WHO:
            self.check("S11", who)

    def test_s12_at_the_end_of_the_text(self):
        for who in WHO:
            self.check("S12", who)

    def test_s13_only_the_name_wrapped(self):
        for who in WHO:
            self.check("S13", who)

    def test_s14_between_every_two_characters(self):
        for who in WHO:
            self.check("S14", who)

    def test_n13_idempotent_on_the_grid(self):
        for who, (name, word) in WHO.items():
            st = forgot_state() if who == "W3" else plain_state()
            for case in CASES:
                for cls, cps in CLASSES.items():
                    for cp in cps:
                        g = chr(cp)
                        _, want = grid_case(case, g, g if cls in KEPT_CLASSES else "", name, word)
                        with self.subTest(case="N13 " + case, cls=cls, who=who, cp="U+%04X" % cp):
                            self.assertEqual(ascii(st.scrub(want)), ascii(want))


class EveryGapCodePoint(unittest.TestCase):
    """S1, S2 and S7 for W1 and W2, for each of the 6,284 gap code points."""

    def test_s1_s2_s7_for_every_gap_code_point(self):
        cps = gap_code_points()
        self.assertEqual(len(cps), 6284)
        st = plain_state()
        bad = []
        for cp in cps:
            g = chr(cp)
            k = g if cp in _expand(INVISIBLE_RANGES) else ""
            for who in ("W1", "W2"):
                name, word = WHO[who]
                for case in ("S1", "S2", "S7"):
                    text, want = grid_case(case, g, k, name, word)
                    out = st.scrub(text)
                    if out != want:
                        bad.append((case, who, "U+%04X" % cp, ascii(out)))
        self.assertEqual(bad[:6], [], "%d failures" % len(bad))


class TheGapSet(unittest.TestCase):
    """R1: the gap characters said once, in words.py, and tied to what clean_text drops."""

    def test_clean_text_is_pinned_for_every_code_point(self):
        dropped, spaced = walk()
        self.assertEqual(dropped, _expand(DROPPED_RANGES))
        self.assertEqual(len(dropped), 2122)
        self.assertEqual(spaced, set(SPACE_KIND))

    def test_everything_clean_text_drops_is_a_gap_character(self):
        from scdash import words as W
        missed = [cp for cp in walk()[0] if not W.GAP.fullmatch(chr(cp))]
        self.assertEqual(missed[:5], [])

    def test_the_gap_class_is_exactly_the_dropped_and_the_list(self):
        from scdash import words as W
        matched = {cp for cp in range(0x110000) if W.GAP.fullmatch(chr(cp))}
        self.assertEqual(matched, walk()[0] | _expand(INVISIBLE_RANGES))
        self.assertEqual(len(matched), 6284)

    def test_the_invisible_list_is_the_designs(self):
        from scdash import words as W
        inv = re.compile("[%s]" % W.INVISIBLE_CHARS)
        matched = {cp for cp in range(0x110000) if inv.fullmatch(chr(cp))}
        self.assertEqual(matched, _expand(INVISIBLE_RANGES))
        self.assertEqual(len(matched), 4162)
        self.assertFalse(matched & walk()[0])
        self.assertEqual(W.GAP_CHARS, W.UNSAFE_CHARS + W.INVISIBLE_CHARS)
        self.assertEqual(W._UNSAFE.pattern, "[%s]" % W.UNSAFE_CHARS)

    def test_the_five_zero_width_ones(self):
        from scdash import words as W
        five = re.compile("[%s]" % W.ZERO_WIDTH_CHARS)
        self.assertEqual({cp for cp in range(0x10000) if five.fullmatch(chr(cp))}, set(ZERO_WIDTH))
        for cp in ZERO_WIDTH:
            self.assertTrue(W.GAP.fullmatch(chr(cp)), hex(cp))
            self.assertTrue(re.fullmatch("[%s]" % W.INVISIBLE_CHARS, chr(cp)), hex(cp))
        self.assertEqual(catalog._ZERO_WIDTH.pattern, "[%s]" % W.ZERO_WIDTH_CHARS)

    def test_spaces_is_the_first_half_of_clean_text(self):
        from scdash import words as W
        for cp in SPACE_KIND + [0x20, 0x41, 0x07, 0x200B]:
            text = "a" + chr(cp) + "b"
            self.assertEqual(W.spaces(text), "a b" if cp in SPACE_KIND else text)


class Named(unittest.TestCase):
    """7.3: the named cases N1 to N12 and N19 to N23, each with its exact published text."""

    def eq(self, st, text, want):
        self.assertEqual(ascii(st.scrub(text)), ascii(want))

    def test_n1_a_mixed_run_before_a_name(self):
        self.eq(plain_state(), "Escort" + BEL + ZW + BEL + "Bob_Pilot home", "Escort" + ZW + "another player home")

    def test_n2_the_longer_name_and_the_shorter_in_it(self):
        self.eq(plain_state(), "Bob" + BEL + "_Pilot", OTHER)

    def test_n3_a_name_a_gap_a_word(self):
        self.eq(plain_state(), "Bob" + BEL + "Cat", "another playerCat")

    def test_n4_a_hyphen_name_split_glued_by_a_gap(self):
        self.eq(plain_state(), "Al" + BEL + "-Jones" + BEL + "x", "another playerx")

    def test_n5_a_space_kind_character_beside_a_name(self):
        self.eq(plain_state(), "Escort" + TAB + "Bob_Pilot" + LS + "home", "Escort another player home")

    def test_n6_a_name_learned_with_a_gap_character_inside(self):
        st = plain_state()
        st._other("Zed" + ZW + "_Kay")
        self.eq(st, "by Zed_Kay now", "by another player now")
        self.eq(st, "by Zed" + ZW + "_Kay now", "by another player now")

    def test_n7_a_name_learned_wrapped_in_gap_characters(self):
        st = plain_state()
        st._other(BOM + "Quin_Lo" + ZWJ)
        self.eq(st, "by Quin_Lo now", "by another player now")

    def test_n8_the_handle_logged_with_gap_characters_through_the_login_line(self):
        logged = ZW + "My" + BEL + "-Handle_7"
        g = Lines(head=False)
        for line in HEAD:
            g.add(line.replace("Pilot_Example", logged))
        r = g.read()
        self.assertEqual(r.state.scrub("hello My-Handle_7"), "hello you")
        st = S.State()
        st._on_login(SimpleNamespace(handle=logged))
        self.assertEqual(st.scrub("hello My-Handle_7"), "hello you")
        self.assertEqual(st.scrub("hello My" + ZW + "-Handle_7"), "hello you")

    def test_n9_the_handle_and_a_forgotten_name_touching(self):
        self.eq(forgot_state(), "My-Handle_7" + BEL + "Evil_00000", "youanother player")

    def test_n10_forgotten_composite(self):
        self.eq(forgot_state(), "Escort" + BEL + "Evil" + BEL + "_00000" + BEL + "home", "Escortanother playerhome")

    def test_n11_not_a_name_nothing_replaced(self):
        st = forgot_state()
        for cls, cps in CLASSES.items():
            g = chr(cps[0])
            for text in ("Escort" + g + "Bobcat home", "Escort Bob_Pilots" + g + " home", "Esc" + g + "ort ho" + g + "me",
                         g + "Escort" + g, "Evil" + g + "_9999x", "Bob_" + g + "Pilotx", "xBob" + g + "_Pilot"):
                with self.subTest(case="N11", cls=cls, text=ascii(text)):
                    self.eq(st, text, clean_text(text))

    def test_n12_glued_with_no_character(self):
        for st in (plain_state(), forgot_state()):
            for text in ("EscortBob_Pilot home", "Escort Bob_Pilothome", "Escort Bob_Pilot7 home"):
                with self.subTest(case="N12", text=text):
                    self.eq(st, text, text)

    def test_n13_idempotent_on_n1_to_n10(self):
        st, fs = plain_state(), forgot_state()
        for s, text in ((st, "Escort" + ZW + "another player home"), (st, OTHER), (st, "another playerCat"),
                        (st, "another playerx"), (st, "Escort another player home"), (st, "by another player now"),
                        (st, "hello you"), (fs, "youanother player"), (fs, "Escortanother playerhome")):
            with self.subTest(case="N13", text=ascii(text)):
                self.eq(s, text, text)

    def overlap_states(self, a, b):
        """Both known; the second forgotten; both forgotten."""
        out = []
        for gone in ((), (b,), (a, b)):
            st = S.State()
            st.me["handle"] = ME
            st._other(a)
            st._other(b)
            if gone:
                st._forget(list(gone))
            out.append((gone, st))
        return out

    def test_n19_two_seen_names_that_overlap_across_gaps(self):
        for g in (BEL, ZW):
            for gone, st in self.overlap_states("xxa", "abcdefgh"):
                with self.subTest(case="N19", g=ascii(g), gone=gone):
                    self.eq(st, "xx" + g + "a" + g + "bcdefgh", OTHER)
            for gone, st in self.overlap_states("ddc", "dc-kk"):
                with self.subTest(case="N19 d-dc-k-k", g=ascii(g), gone=gone):
                    self.eq(st, "d" + g + "dc-k" + g + "k", OTHER)

    def test_n20_two_names_side_by_side_across_a_gap(self):
        st = forgot_state()
        names = {"known": [(NAME, OTHER), ("Al-Jones", OTHER)], "handle": [(ME, YOU), (ME, YOU)],
                 "forgotten": [(GONE, OTHER), ("Evil_00001", OTHER)]}
        for cls, cps in CLASSES.items():
            g = chr(cps[0])
            k = g if cls in KEPT_CLASSES else ""
            for ka in names:
                for kb in names:
                    (a, wa), (b, wb) = names[ka][0], names[kb][1]
                    for text, want in ((a + g + b, wa + k + wb), ("x " + a + g + b + " y", "x " + wa + k + wb + " y"),
                                       (a + g + g + b, wa + k + k + wb)):
                        with self.subTest(case="N20", cls=cls, pair=(ka, kb), text=ascii(text)):
                            self.eq(st, text, want)

    def test_n21_a_name_whose_letters_fold_outside_ascii(self):
        st = plain_state()
        st._other("Bo" + chr(0x017F) + "_Rider")
        for g in (ZW, chr(0x00AD), BEL):
            with self.subTest(case="N21", g=ascii(g)):
                self.eq(st, "x Bos" + g + "_Rider y", "x another player y")

    def test_n22_a_name_of_max_name_characters_a_gap_between_every_two(self):
        long_name = "L" + "o" * (S.MAX_NAME - 2) + "g"
        for forgotten in (False, True):
            st = plain_state()
            st._other(long_name)
            if forgotten:
                st._forget([long_name])
            for g in (ZW, BEL):
                with self.subTest(case="N22", forgotten=forgotten, g=ascii(g)):
                    self.eq(st, "x " + g.join(long_name) + " y", "x another player y")

    def test_n23_a_name_with_a_space_and_one_with_a_dot(self):
        st = plain_state()
        st._other("Ace Pilot")
        st._other("J.Doe_7")
        for g in (ZW, BEL):
            k = g if g == ZW else ""
            for text, want in (("x Ac" + g + "e Pilot y", "x another player y"),
                               ("x" + g + "Ace Pilot" + g + "y", "x" + k + "another player" + k + "y"),
                               ("x J." + g + "Doe_7 y", "x another player y"),
                               ("Escort" + g + "J.Doe_7" + g + "home", "Escort" + k + "another player" + k + "home")):
                with self.subTest(case="N23", text=ascii(text)):
                    self.eq(st, text, want)
        # A space-kind character inside a name with a space, in a gap text: spaces() comes before the
        # search (review T425 B1: the search given the text itself missed these).
        for text, want in (("x" + BEL + "Ace" + TAB + "Pilot y", "xanother player y"),
                           ("x Ace" + LS + "Pilot" + ZW + " y", "x another player" + ZW + " y")):
            with self.subTest(case="N23 space-kind inside", text=ascii(text)):
                self.eq(st, text, want)

    def test_r6_you_only_for_the_handle_overlapping_no_other_name(self):
        st = plain_state()
        st._other("Handle_7x")
        for g in (BEL, ZW):
            with self.subTest(case="R6", g=ascii(g)):
                self.eq(st, "go My-Handle_7" + g + "x now", "go another player now")


class HeldTexts(unittest.TestCase):
    """N15 and N16 (R8): the held-text redaction of `_forget`, `redact_held` and `redact_names`."""

    TEXTS = ["meet Ol" + BEL + "d_Name now", "Escort" + BEL + "Old_Name" + ZW + "home", "x" + ZW + "Old-" + BEL + "Two",
             "keep Kept" + ZW + "_One and My-" + BEL + "Handle_7", "plain Old_Name here"]
    WANT = ["meet another player now", "Escort" + BEL + "another player" + ZW + "home", "x" + ZW + "another player",
            "keep Kept" + ZW + "_One and My-" + BEL + "Handle_7", "plain another player here"]

    def state(self):
        st = S.State()
        st.me["handle"] = ME
        for n in ("Old_Name", "Old-Two", "Kept_One"):
            st._other(n)
        return st

    def test_n15_n16_through_forget_and_redact_held(self):
        st = self.state()
        st.held_texts = list(self.TEXTS)                  # a container of the state's: _forget walks them all
        outside = list(self.TEXTS)
        st._forget(["Old_Name", "Old-Two"])
        st.redact_held(outside)
        for got in (st.held_texts, outside):
            for text, out, want in zip(self.TEXTS, got, self.WANT):
                with self.subTest(case="N15" if text != self.TEXTS[3] else "N16", text=ascii(text)):
                    self.assertEqual(ascii(out), ascii(want))

    def test_n15_n16_through_redact_names(self):
        st = self.state()
        st._forget(["Old_Name", "Old-Two"])               # as the reader calls it: with names forgotten
        got = st.redact_names(list(self.TEXTS), ["Old_Name", "Old-Two"])
        for text, out, want in zip(self.TEXTS, got, self.WANT):
            with self.subTest(case="N15" if text != self.TEXTS[3] else "N16", text=ascii(text)):
                self.assertEqual(ascii(out), ascii(want))

    def test_n16_a_name_both_forgotten_and_still_known_counts_as_kept(self):
        """A key in both sets (Bob forgotten, bob still known) is left, as the plain pattern's swap
        leaves it (review T425 S2)."""
        texts = ["meet B" + BEL + "ob now", "meet Bob" + ZW + " now", "meet Bob now"]
        for how in ("forget", "redact_names"):
            st = S.State()
            st.me["handle"] = ME
            st._other("Bob")
            st._other("bob")
            if how == "forget":
                st.held_texts = list(texts)
                st._forget(["Bob"])
                got = st.held_texts
            else:
                st._forget(["Bob"])
                got = st.redact_names(list(texts), ["Bob"])
            with self.subTest(case="N16 both", how=how):
                self.assertEqual([ascii(x) for x in got], [ascii(x) for x in texts])

    def test_n15_a_kept_name_overlapping_a_gone_one_is_not_cut(self):
        for how in ("forget", "redact_names"):
            st = S.State()
            st.me["handle"] = ME
            st._other("xxa")
            st._other("abcdefgh")
            texts = ["xx" + BEL + "a" + BEL + "bcdefgh", "xx" + ZW + "a" + ZW + "bcdefgh"]
            if how == "forget":
                st.held_texts = list(texts)
                st._forget(["abcdefgh"])
                got = st.held_texts
            else:
                st._forget(["abcdefgh"])
                got = st.redact_names(list(texts), ["abcdefgh"])
            with self.subTest(case="N15 overlap", how=how):
                self.assertEqual([ascii(x) for x in got], [ascii(OTHER), ascii(OTHER)])


class Crafted(unittest.TestCase):
    """N14 (R5, R11 c): the bound on the search, reached only with names of every length held."""

    @classmethod
    def setUpClass(cls):
        every = list(range(3, S.MAX_NAME + 1))
        cls.every = lengths_state(every)
        cls.every_forgot = lengths_state(every, forgotten=True)

    def timed(self, st, text):
        t0 = time.perf_counter()
        out = st.scrub(text)
        took = time.perf_counter() - t0
        self.assertLess(took, 1.0)
        return out

    def test_n14_every_length_held_the_rest_is_replaced(self):
        dense = ". " * 2000
        for st in (self.every, self.every_forgot):
            for text in (("a" + BEL) * 5000, dense + VS16, dense[:2000] + BEL + dense[:2000]):
                with self.subTest(case="N14", text=ascii(text[:12])):
                    out = self.timed(st, text)
                    self.assertTrue(shown(out).endswith(OTHER), ascii(out[-30:]))
                    self.assertLess(len(out), len(clean_text(text)))
        for label, text in (("before", GONE + BEL + dense), ("inside", dense + BEL + GONE + BEL + dense),
                            ("after", dense + BEL + GONE), ("glued", ("a" + BEL) * 3000 + GONE + BEL + "b")):
            with self.subTest(case="N14 forgotten", where=label):
                out = self.timed(self.every_forgot, text)
                self.assertNotIn(GONE.lower(), shown(out).lower())
                self.assertTrue(shown(out).endswith(OTHER), ascii(out[-30:]))

    def test_n14_candidates_stop_at_the_budget(self):
        text = ". " * 1000 + VS16
        lens = sorted(range(3, S.MAX_NAME + 1))
        calls = [0]

        def find(j, a, b):
            calls[0] += 1
        S._gap_replace(text, find, lambda tags: None, lens)
        self.assertEqual(calls[0], max(S.GAP_BUDGET * 2000 + 256, S.GAP_FLOOR))
        self.assertEqual((S.GAP_BUDGET, S.GAP_FLOOR), (32, 20000))

    def test_n14_the_grids_names_reach_no_bound(self):
        st, fs = plain_state(), forgot_state()
        texts = [("a" + BEL) * 5000, ". " * 2000 + VS16, ". " * 1000 + BEL + ". " * 1000,
                 "-".join("abcdefghij") * 12 + BEL + "-".join("abcdefghij") * 12, ("ab" + ZW) * 3300]
        for s in (st, fs):
            for text in texts:
                with self.subTest(case="N14 grid names", text=ascii(text[:12])):
                    self.assertEqual(ascii(self.timed(s, text)), ascii(clean_text(text)))
        out = self.timed(fs, ". " * 2000 + BEL + GONE + BEL + ". " * 2000 + BEL + NAME + BEL + ME)
        self.assertEqual(out, ". " * 2000 + OTHER + ". " * 2000 + OTHER + YOU)


class DenseOrdinaryText(unittest.TestCase):
    """N25 (P2; Amendment A): ordinary dense text with no name in it and one gap character keeps
    its tail."""

    UNITS = {"comma list": "Au, Cu, Fe, Ag, Ti, Al, Sn, W, Be, Qt, ", "number list": "12.5 3.2 1.1 4.4 0.5 7.8 9.1 2.2 6.3 ",
             "percent list": "Gold 3.2%, Copper 1.1%, Iron 4.4%, Tin 0.5%, ", "digits": "1 2 3 4 5 6 7 8 9 ",
             "hyphen chain": "a-b-c-d-e-f-g-h-", "dots": ". . . . . . . . "}

    def texts(self):
        for label, unit in self.UNITS.items():
            for n in (60, 200, 500, 2000):
                body = (unit * (n // len(unit) + 1))[:n]
                yield label, n, body + VS16
                yield label, n, body[:n // 2] + BEL + body[n // 2:]

    def test_n25_the_grids_names(self):
        st = plain_state()
        for label, n, text in self.texts():
            with self.subTest(case="N25", text=label, n=n):
                self.assertEqual(ascii(st.scrub(text)), ascii(clean_text(text)))

    def test_n25_names_of_23_lengths_and_forgotten_names(self):
        st = lengths_state([3 + i % 23 for i in range(900)], forgotten=True)
        for label, n, text in self.texts():
            with self.subTest(case="N25 23 lengths", text=label, n=n):
                self.assertEqual(ascii(st.scrub(text)), ascii(clean_text(text)))

    def test_n25_every_length_and_dots_of_150(self):
        st = lengths_state(list(range(3, S.MAX_NAME + 1)))
        for text in ((". " * 75) + VS16, ". " * 37 + BEL + ". " * 38):
            self.assertEqual(ascii(st.scrub(text)), ascii(clean_text(text)))


class LongHandle(unittest.TestCase):
    """N26 (Amendment A): a handle longer than MAX_NAME."""

    def test_n26_a_handle_of_120_characters(self):
        handle = "H" + "a" * 118 + "z"
        st = S.State()
        st._on_login(SimpleNamespace(handle=handle))
        st._other("Bob_Pilot")
        self.assertEqual(st.scrub("hello " + handle + " there"), "hello you there")
        self.assertEqual(st.scrub("hello " + handle[:60] + ZW + handle[60:] + BEL + "there"), "hello youthere")


class NoCompileOnTheGapPath(unittest.TestCase):
    """N24 (R11 b): a changing name set costs a gap text no compiled pattern beyond a plain one's.
    The count decides; the two times are kept on the class for the notes (no assertion on them)."""

    times = {}

    def run_with(self, text):
        st = S.State()
        st.me["handle"] = ME
        for i in range(S.MAX_OTHERS - 20):
            st._other(("P%04d_" % i + "x" * 200)[:S.MAX_NAME])
        st.scrub(text)
        real = re.compile
        with mock.patch.object(re, "compile", side_effect=real) as rc:
            t0 = time.perf_counter()
            for i in range(20):
                st._other(("Q%04d_" % i + "y" * 200)[:S.MAX_NAME])
                st.scrub(text)
            took = time.perf_counter() - t0
        self.assertEqual(len(st._others), S.MAX_OTHERS)   # nothing forgotten on the way
        return rc.call_count, took

    def test_n24_no_more_compiles_than_a_plain_text(self):
        plain = self.run_with("Escort Bob_Pilot home")
        gap = self.run_with("Escort" + BEL + "Bob_Pilot" + ZW + "home")
        type(self).times = {"plain": plain, "gap": gap}
        self.assertLessEqual(gap[0], plain[0])
        self.assertGreater(plain[0], 0)


class EveryReading(unittest.TestCase):
    """N17: on seeded random texts over a small alphabet with U+0007 and U+200B, the text's own
    result against the scrub of each of its readings (each run of gap characters taken out, or a
    "|" in its place), with the replacements as marker characters. Where the results line up one
    way only: every span replaced in a reading is replaced whole in the text's result, and every
    character replaced there is replaced in some reading. The rest (at most 15 %) are checked by
    what shows."""

    M1, M2 = chr(0xE000), chr(0xE001)
    KNOWN, FORGOT, HANDLE = ["cdk", "dkc-d", "kk_c", "cdk-kk"], ["ccd", "dc-kk", "kdk", "-kc"], "ddc"
    RUNS = re.compile("[%s%s]+" % (BEL, ZW))

    def state(self):
        st = S.State()
        st.me["handle"] = self.HANDLE
        for n in self.FORGOT:
            st._other(n)
        for i in range(S.MAX_OTHERS + 1):
            st._other("Fill_%05d" % i)
        for n in self.FORGOT:
            assert n not in st._others, n
        for n in self.KNOWN:
            st._other(n)
        return st

    def aligns(self, out, r):
        """Ways the result `out` lines up with `r`: each marker covers 3 characters or more."""
        res = []

        def rec(io, ir, acc):
            if len(res) > 1:
                return
            if io == len(out):
                if ir == len(r):
                    res.append(list(acc))
                return
            if out[io] in (self.M1, self.M2):
                for e in range(ir + 3, len(r) + 1):
                    acc.append((ir, e))
                    rec(io + 1, e, acc)
                    acc.pop()
            elif ir < len(r) and out[io] == r[ir]:
                rec(io + 1, ir + 1, acc)
        rec(0, 0, [])
        return res

    def gen(self, rnd):
        parts = []
        for _ in range(rnd.randint(1, 4)):
            if rnd.random() < 0.55:
                w = rnd.choice(self.KNOWN + self.FORGOT + [self.HANDLE])
                w = "".join(ch + (rnd.choice([BEL, ZW]) if rnd.random() < 0.18 else "") for ch in w)
            else:
                w = "".join(rnd.choice("cdkcdk-_7") for _ in range(rnd.randint(1, 4)))
            parts.append(w)
            parts.append(rnd.choice(["", "", " ", BEL, ZW, "-", BEL + ZW, "."]))
        return rnd.choice(["", "", BEL, " "]) + "".join(parts)

    def test_n17_every_reading(self):
        st = self.state()
        rnd = random.Random(391)
        names = self.KNOWN + self.FORGOT + [self.HANDLE]
        counts = dict(texts=0, lined=0, apart=0, gap_texts=0)
        bad = []
        with mock.patch.object(S, "OTHER_PLAYER", self.M1), mock.patch.object(S, "YOU", self.M2):
            while counts["texts"] < 3000:
                x = self.gen(rnd)
                runs = list(self.RUNS.finditer(x))
                if len(runs) > 7:
                    continue
                counts["texts"] += 1
                counts["gap_texts"] += bool(runs)
                j = self.RUNS.sub("", x)
                union, lined, results = set(), True, []
                for mask in range(1 << len(runs)):
                    pieces, pos = [], 0
                    for i, g in enumerate(runs):
                        pieces.append(x[pos:g.start()])
                        pos = g.end()
                        if mask >> i & 1:
                            pieces.append("|")
                    pieces.append(x[pos:])
                    r = "".join(pieces)
                    rr = st.scrub(r)
                    results.append(rr.replace("|", ""))
                    al = self.aligns(rr, r)
                    if len(al) != 1:
                        lined = False
                        continue
                    keep = [i for i, ch in enumerate(r) if ch != "|"]
                    back = {ri: ji for ji, ri in enumerate(keep)}
                    for a, b in al[0]:
                        union.add((back[a], back[b - 1] + 1))
                own = self.RUNS.sub("", st.scrub(x))
                al = self.aligns(own, j) if lined else []
                if len(al) != 1:
                    counts["apart"] += 1
                    for n in names:
                        if n in own and not all(n in rr for rr in results):
                            bad.append(("shows", ascii(x), n, ascii(own)))
                    continue
                counts["lined"] += 1
                spans = set(al[0])
                for u in union:
                    if not any(p[0] <= u[0] and u[1] <= p[1] for p in spans):
                        bad.append(("not replaced whole", ascii(x), u, ascii(own)))
                cover = set()
                for u in union:
                    cover.update(range(*u))
                for p in spans:
                    if not set(range(*p)) <= cover:
                        bad.append(("replaced in no reading", ascii(x), p, ascii(own)))
        self.assertEqual(bad[:5], [], "%d failures; %s" % (len(bad), counts))
        self.assertLessEqual(counts["apart"], 0.15 * counts["texts"], counts)
        self.assertGreater(counts["gap_texts"], 2000, counts)


class EachExit(unittest.TestCase):
    """N18 (R12): a contract title with a BEL before a name the session learned, through E1 to E7."""

    TITLE = "Escort" + BEL + "Bob_Pilot home"

    @classmethod
    def setUpClass(cls):
        g = Lines().add(notice("Bob_Pilot committed Homicide against you"))
        g.add(notice("Contract Accepted:  " + cls.TITLE, MID))
        cls.r = g.read()

    def hidden(self, out):
        self.assertIn("Escort", out)
        self.assertNotIn("Bob", out)

    def test_n18_e1_the_state_dict(self):
        self.hidden(json.dumps(self.r.state.to_dict(), ensure_ascii=False))

    def test_n18_e2_feed_lines_handed_out(self):
        g = Lines().add(notice("Bob_Pilot committed Homicide against you"))
        g.add(notice("Contract Accepted:  " + self.TITLE, MID))
        r = g.read()
        self.hidden(json.dumps(r.take_lines(), ensure_ascii=False))

    def test_n18_e3_lines_of_a_session_that_ended(self):
        old = Lines().add(notice("Bob_Pilot committed Homicide against you"))
        old.add(notice("Contract Accepted:  " + self.TITLE, MID))
        new = Lines()
        new.lines[0] = new.lines[0].replace("27 Nov 26 (23 00 00)", "28 Nov 26 (01 00 00)")
        for keep in (False, True):
            mem = lib.MemoryLog(("\r\n".join(old.lines) + "\r\n").encode("utf-8"))
            r = pipeline.LogReader("Game.log", NAMES, opener=mem.opener, keep_events=keep)
            while r.poll() == "read":
                pass
            mem.data = bytearray(("\r\n".join(new.lines) + "\r\n").encode("utf-8"))   # the game started again
            for _ in range(3):
                r.poll()
            finished = r.take_finished()
            self.assertEqual(len(finished), 1)             # the first session ended in the file
            out = json.dumps([r.take_lines(), finished], ensure_ascii=False)
            if keep:
                out += json.dumps(r.all_lines, ensure_ascii=False)
            with self.subTest(keep_events=keep):
                self.hidden(out)

    def test_n18_e4_the_summary(self):
        self.hidden(json.dumps(self.r.summary(complete=True), ensure_ascii=False))

    def test_n18_e5_timeline_text(self):
        self.hidden(timeline.render_text(self.r, self.r.summary(complete=True)))

    def test_n18_e6_timeline_json(self):
        self.hidden(timeline.dumps(timeline.render_json(self.r, self.r.summary(complete=True), show_all=True)))

    def test_n18_e7_the_pages_message(self):
        st = self.r.state
        now = (st.session["last_t"] or 1.8e9) + 5
        self.hidden(json.dumps(board.build(st, None, None, now), ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
