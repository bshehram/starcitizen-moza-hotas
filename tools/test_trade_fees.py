"""The kiosk's loading fee, an estimate (tools/sctrade/fees.py; T1079). Run: python tools/test_trade_fees.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sctrade import fees  # noqa: E402


class Fees(unittest.TestCase):
    def test_the_largest_boxes_first(self):
        self.assertEqual(fees.pack(100, 32), [[32, 3], [4, 1]])
        self.assertEqual(fees.pack(63, 16), [[16, 3], [8, 1], [4, 1], [2, 1], [1, 1]])
        self.assertEqual(fees.pack(5, 3), [[2, 2], [1, 1]])

    def test_one_end(self):
        self.assertEqual(fees.loading_fee(64, 32), 150 + 2 * 680)
        self.assertEqual(fees.loading_fee(64, 1), 150 + 64 * 30)
        for scu, box in ((None, 32), (64, None), (0, 32), (64, 0)):
            self.assertIsNone(fees.loading_fee(scu, box))

    def test_both_ends_in_the_smaller_box_and_nothing_for_hands(self):
        self.assertEqual(fees.trip(64, 32, 16), {"buy": 1590, "sell": 1590, "total": 3180, "box": 16})
        self.assertEqual(fees.trip(64, 32, 32, (True, False)), {"buy": 1510, "sell": 0, "total": 1510, "box": 32})
        self.assertEqual(fees.trip(64, None, None)["total"], None)

    def test_a_row_of_two_legs(self):
        self.assertEqual(fees.whole([{"total": 10}, {"total": 5}]), 15)
        self.assertIsNone(fees.whole([{"total": 10}, {"total": None}]))


if __name__ == "__main__":
    unittest.main()
