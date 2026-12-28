import unittest

from bidding.bids.bids import Bid, Camp
from bidding.bids.hands import MetaSuit


class TestBidProperties(unittest.TestCase):
    def test_parsing(self):
        bid = Bid("3SA")
        self.assertEqual((bid.level, bid.suit_code, bid.suit), (3, "SA", MetaSuit.NO_TRUMP))
        self.assertFalse(bid.a_color)
        self.assertTrue(Bid("2C").a_color)
        self.assertTrue(Bid("passe").a_special)
        self.assertTrue(Bid("1M").a_symbol)
        self.assertTrue(Bid("o").any_bid)

    def test_valid_raw_bid(self):
        for raw in ["1T", "7SA", "2M", "3m", "4E", "passe", "X", "XX", "o"]:
            self.assertTrue(Bid.valid_raw_bid(raw), raw)
        for raw in ["8T", "1Z"]:
            self.assertFalse(Bid.valid_raw_bid(raw), raw)


class TestBidComparisons(unittest.TestCase):
    def test_same_level_compares_suits(self):
        self.assertLess(Bid("1T"), Bid("1K"))
        self.assertLess(Bid("1K"), Bid("1C"))
        self.assertLess(Bid("1C"), Bid("1P"))
        self.assertLess(Bid("1P"), Bid("1SA"))

    def test_level_wins_over_suit(self):
        self.assertGreater(Bid("2T"), Bid("1SA"))
        self.assertLess(Bid("3P"), Bid("4T"))

    def test_equality_and_hash(self):
        self.assertEqual(Bid("2C"), Bid("2C"))
        self.assertEqual(len({Bid("2C"), Bid("2C"), Bid("2P")}), 2)

    def test_less_or_greater_or_equal(self):
        self.assertLessEqual(Bid("5C"), Bid("5C"))
        self.assertLessEqual(Bid("5C"), Bid("5P"))
        self.assertFalse(Bid("5P") <= Bid("5C"))
        self.assertGreaterEqual(Bid("5C"), Bid("5C"))
        self.assertGreaterEqual(Bid("6T"), Bid("5SA"))
        self.assertFalse(Bid("5C") >= Bid("5P"))


class TestBidsAbove(unittest.TestCase):
    def test_first_bid_above_is_next_colour(self):
        # SA is skipped: callers (slam, takeout double) look for a colour.
        cases = {"1C": "1P", "2K": "2C", "1P": "2T", "1SA": "2T"}
        for raw, expected in cases.items():
            self.assertEqual(Bid(raw).first_bid_above().raw, expected, raw)

    def test_first_bid_above_in_given_suit(self):
        self.assertEqual(Bid("1P").first_bid_above(MetaSuit.HEARTS).raw, "2C")
        self.assertEqual(Bid("1C").first_bid_above(MetaSuit.SPADES).raw, "1P")
        self.assertEqual(Bid("1C").first_bid_above(MetaSuit.HEARTS).raw, "2C")

    def test_no_bid_above_level_7(self):
        self.assertEqual(Bid("7C").first_bid_above(MetaSuit.SPADES).raw, "7P")
        self.assertEqual(Bid("7P").first_bid_above(MetaSuit.HEARTS).raw, "passe")
        self.assertEqual(Bid("7P").first_bid_above(MetaSuit.SPADES).raw, "passe")
        self.assertEqual(Bid("7SA").first_bid_above(MetaSuit.CLUBS).raw, "passe")
        self.assertEqual(Bid("7P").first_bid_above_or_pass(MetaSuit.HEARTS).raw, "passe")

    def test_first_bid_above_or_pass(self):
        self.assertEqual(Bid("1C").first_bid_above_or_pass(MetaSuit.HEARTS).raw, "passe")
        self.assertEqual(Bid("1C").first_bid_above_or_pass(MetaSuit.SPADES).raw, "1P")
        self.assertEqual(Bid("1P").first_bid_above_or_pass(MetaSuit.CLUBS).raw, "2T")


class TestBidMatch(unittest.TestCase):
    def test_bid_match(self):
        self.assertTrue(Bid("1C").bid_match(Bid("1C")))
        self.assertTrue(Bid("1C").bid_match(Bid("1M")))
        self.assertFalse(Bid("1C").bid_match(Bid("1m")))
        self.assertTrue(Bid("1T").bid_match(Bid("1E")))
        self.assertFalse(Bid("1C").bid_match(Bid("2M")))
        self.assertTrue(Bid("passe").bid_match(Bid("o")))
        for raw, other in [("passe", "X"), ("X", "passe"), ("X", "XX"), ("XX", "X")]:
            self.assertFalse(Bid(raw).bid_match(Bid(other)))

    def test_replace_suit_with(self):
        self.assertEqual(Bid("2M").replace_suit_with("C").raw, "2C")
        self.assertEqual(Bid("X").replace_suit_with("C").raw, "X")


class TestCamp(unittest.TestCase):
    def test_camp_ranks(self):
        self.assertEqual(Camp.from_rank(3), Camp.OPEN)
        self.assertEqual(Camp.from_rank(2), Camp.INT)
        self.assertEqual(Camp.partner_rank(1), 3)
        self.assertEqual(Camp.partner_rank(4), 2)
        self.assertEqual(Camp.OPEN.other_rank(1), 3)
        self.assertEqual(Camp.INT.other_camp(), Camp.OPEN)


if __name__ == "__main__":
    unittest.main()
