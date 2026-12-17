import unittest

from bidding.bids.biddings import bidding_completed, final_contract, legal_bids
from bidding.bids.bids import PASS


class TestLegalBids(unittest.TestCase):
    def test_opening(self):
        legal = legal_bids([])
        self.assertEqual(len(legal), 36)
        self.assertNotIn("X", legal)

    def test_bid_must_be_higher(self):
        legal = legal_bids(["1C"])
        self.assertNotIn("1K", legal)
        self.assertNotIn("1C", legal)
        self.assertIn("1P", legal)
        self.assertIn("2T", legal)

    def test_doubles(self):
        cases = [
            ([PASS], False, False),
            (["1C"], True, False),
            (["1C", PASS], False, False),
            (["1C", PASS, PASS], True, False),
            (["1C", "X"], False, True),
            (["1C", "X", PASS], False, False),
            (["1C", "X", PASS, PASS], False, True),
            (["1C", "X", "XX"], False, False),
            (["1C", "X", "1P"], True, False),
        ]
        for raw_bids, x, xx in cases:
            with self.subTest(raw_bids):
                legal = legal_bids(raw_bids)
                self.assertEqual(("X" in legal, "XX" in legal), (x, xx))

    def test_nothing_above_7SA(self):
        self.assertEqual(legal_bids(["7SA"]), {PASS, "X"})


class TestBiddingCompleted(unittest.TestCase):
    def test_completed(self):
        self.assertTrue(bidding_completed([PASS] * 4))
        self.assertTrue(bidding_completed(["1T", PASS, PASS, PASS]))
        self.assertTrue(bidding_completed([PASS, "1T", "X", PASS, PASS, PASS]))

    def test_not_completed(self):
        self.assertFalse(bidding_completed([]))
        self.assertFalse(bidding_completed([PASS] * 3))
        self.assertFalse(bidding_completed([PASS, PASS, PASS, "1T"]))
        self.assertFalse(bidding_completed(["1T", PASS, PASS]))
        self.assertFalse(bidding_completed(["1T", PASS, PASS, "X", PASS, PASS]))


class TestFinalContract(unittest.TestCase):
    def test_everyone_passed(self):
        self.assertIsNone(final_contract([PASS] * 4))

    def test_declarer_is_first_of_camp_who_named_suit(self):
        bid, double, turns = final_contract([PASS, "1C", PASS, "2C", PASS, PASS, PASS])
        self.assertEqual((bid.raw, double, turns), ("2C", "", 1))

    def test_suit_named_by_opponent_is_ignored(self):
        bid, double, turns = final_contract(["1C", "2C", "X", "XX", PASS, PASS, PASS])
        self.assertEqual((bid.raw, double, turns), ("2C", "XX", 1))

    def test_double_of_previous_bid_is_ignored(self):
        _, double, _ = final_contract(["1C", "X", "2C", PASS, PASS, PASS])
        self.assertEqual(double, "")
