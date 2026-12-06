"""`words.clean_text`, the cleaner every text the dashboard shows passes through (review T379 N3,
T387): the line and paragraph separators become a space as the other line breaks do, the zero-width
characters stay (they keep another player's name apart from the word beside it, so the scrubber still
finds it: review T387 F1), and everything a name needs stays. Where places and keys are worded,
`catalog.cut` takes the zero-width characters out too, so a key of only them names no place.

The rest of the cleaner's contract is tested where it was made: the control and bidi characters in
test_recorder.py and test_views.PlaceKeyCleanedTest, the lone surrogates in test_review3.py.

Run: python -m unittest discover -s dashboard/tests -p "test_words.py"
"""
import json
import unittest

import scdash_testlib  # noqa: F401  (puts dashboard/ on sys.path)
from scdash import catalog
from scdash.state import MAX_OTHERS, OTHER_PLAYER
from scdash.words import clean_all, clean_text
from test_review3 import Lines, notice

ZERO_WIDTH = {"ZERO WIDTH SPACE": "\N{ZERO WIDTH SPACE}", "ZERO WIDTH NON-JOINER": "\N{ZERO WIDTH NON-JOINER}",
              "ZERO WIDTH JOINER": "\N{ZERO WIDTH JOINER}", "WORD JOINER": "\N{WORD JOINER}",
              "ZERO WIDTH NO-BREAK SPACE (byte-order mark)": "\N{ZERO WIDTH NO-BREAK SPACE}"}
SEPARATORS = {"LINE SEPARATOR": "\N{LINE SEPARATOR}", "PARAGRAPH SEPARATOR": "\N{PARAGRAPH SEPARATOR}"}
MID = "e0000302-0000-4000-8000-000000000302"


def to_dict_text(g):
    """The state's dict as JSON, for the log `g` read with the real reader."""
    r = g.read()
    return r.state, json.dumps(r.state.to_dict(), ensure_ascii=False)


class CleanText(unittest.TestCase):
    def test_zero_width_characters_stay(self):
        """Review T387 F1: taken out here they would glue a name to the word beside it."""
        for what, ch in ZERO_WIDTH.items():
            with self.subTest(what=what):
                text = "Escort" + ch + "Bob_Pilot" + ch
                self.assertIs(clean_text(text), text)

    def test_the_line_and_paragraph_separators_become_a_space(self):
        """As a tab or a line break does: the words either side stay apart."""
        for what, ch in SEPARATORS.items():
            with self.subTest(what=what):
                self.assertEqual(clean_text("Port" + ch + "Olisar"), "Port Olisar")
                self.assertEqual(clean_text("Port\nOlisar"), clean_text("Port" + ch + "Olisar"))

    def test_with_the_older_characters_in_one_text(self):
        text = "A\x07r\N{RIGHT-TO-LEFT OVERRIDE}ea\N{LINE SEPARATOR}\N{LEFT-TO-RIGHT MARK}18\t"
        self.assertEqual(clean_text(text), "Area 18 ")
        self.assertEqual(clean_all({"k\x07": ["v\N{PARAGRAPH SEPARATOR}w", 7, None]}), {"k": ["v w", 7, None]})

    def test_what_a_name_needs_stays(self):
        """Letters of any script, an accent written as a combining mark (it is part of the letter), a
        no-break space, a soft hyphen, symbols and ordinary punctuation are left as they are, and so is
        a text with nothing to take out (the same object comes back)."""
        for text in ("Gatac Hyūn", "Hyu\N{COMBINING MACRON}n", "Ōkubo-Ünal", "Station\xa0One", "Sta\xadtion",
                     "日本語 ⛏ 32 SCU", "Area 18 · TDD", "RSI Ursa \N{EN DASH} Medivac", "", "plain ASCII text"):
            with self.subTest(text=text):
                self.assertIs(clean_text(text), text)
        self.assertIsNone(clean_text(None))
        self.assertEqual(clean_text(5), 5)

    def test_where_a_place_or_a_key_is_worded_the_zero_width_characters_go(self):
        """The bare "at" of review T379 N3: `catalog.cut`, which `place_text` and every catalog text
        go through, takes the zero-width characters out, so a key of only them gives the fallback, or
        no place (the views' end-to-end case is in test_views.PlaceKeyCleanedTest)."""
        for what, ch in ZERO_WIDTH.items():
            with self.subTest(what=what):
                self.assertEqual(catalog.cut(ch + "MIC" + ch + "-L2" + ch, 60), "MIC-L2")
                self.assertIsNone(catalog.cut(ch * 3, 60))
                self.assertIsNone(catalog.place_text(None, ch + " " + ch))
                self.assertEqual(catalog.place_text(None, ch, "Station One"), "Station One")
        self.assertIsNone(catalog.place_text(None, "\N{WORD JOINER} \N{LINE SEPARATOR}\N{ZERO WIDTH JOINER}"))

    def test_a_name_beside_a_zero_width_character_stays_hidden(self):
        """Review T387 F1: another player's name with a zero-width character between it and a letter,
        a digit or "_" is still found as a whole word and replaced in the state's dict."""
        for what, ch in ZERO_WIDTH.items():
            for title in ("Escort%sBob_Pilot home", "Escort Bob_Pilot%shome", "Pay 7%sBob_Pilot", "Find x_%sBob_Pilot",
                          "Bob_Pilot%s_x run"):
                title = title % ch
                with self.subTest(what=what, title=title.replace(ch, "|")):
                    g = Lines().add(notice("Bob_Pilot committed Homicide against you"))
                    g.add(notice("Contract Accepted:  " + title, MID))
                    _, out = to_dict_text(g)
                    self.assertNotIn("Bob", out)
                    self.assertIn(OTHER_PLAYER, out)

    def test_a_forgotten_name_beside_a_zero_width_character_stays_hidden(self):
        """Review T387 F1, the forgotten names' path: a name forgotten past MAX_OTHERS, then contract
        titles with a zero-width character beside it."""
        for what, ch in ZERO_WIDTH.items():
            with self.subTest(what=what):
                g = Lines()
                for i in range(MAX_OTHERS + 1):
                    g.add(notice("Evil_%05d committed Assault against you" % i), step=0.01)
                g.add(notice("Contract Accepted:  Escort%sEvil_00000 home" % ch, MID))
                g.add(notice("Contract Accepted:  Escort Evil_00000%shome" % ch, "e0000303-0000-4000-8000-000000000303"))
                st, out = to_dict_text(g)
                self.assertNotIn("Evil_00000", st._others, "forgotten")
                self.assertNotIn("Evil_00000", out)


if __name__ == "__main__":
    unittest.main()
