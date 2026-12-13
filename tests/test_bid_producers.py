import unittest

from bidding.bids.bid_producers import BidProducer
from bidding.bids.bids import PASS, Camp
from bidding.bids.hands import MetaSuit
from bidding.bids.hazes import Fit
from tests.helpers import make_record


class TestMakeLowestBid(unittest.TestCase):
    def lowest_bid(self, *raw_bids: str, pts: int, camp: Camp = Camp.OPEN) -> str:
        producer = BidProducer()
        producer.camp = camp
        producer.last_normal_bid = make_record(*raw_bids).last_normal_bid()
        fit = Fit(suit=MetaSuit.HEARTS, player_count=5, partner_count=2)
        return producer._make_lowest_bid(fit, pts).raw_bid

    def test_points_are_not_required_up_to_level_4(self):
        self.assertEqual(self.lowest_bid("1P", "passe", pts=10), "2C")
        self.assertEqual(self.lowest_bid("3P", "passe", pts=10), "4C")

    def test_points_are_required_from_level_5(self):
        cases = [(29, "4P", PASS), (30, "4P", "5C"), (32, "5P", PASS), (33, "5P", "6C")]
        for pts, last_bid, expected in cases:
            with self.subTest(pts=pts, last_bid=last_bid):
                self.assertEqual(self.lowest_bid(last_bid, "passe", pts=pts), expected)

    def test_never_above_level_7(self):
        for pts in (25, 40, 45):
            with self.subTest(pts=pts):
                self.assertEqual(self.lowest_bid("7P", "passe", pts=pts), PASS)

    def test_pass_if_last_bid_is_on_fit_suit_or_from_opponents(self):
        self.assertEqual(self.lowest_bid("2C", "passe", pts=25), PASS)
        self.assertEqual(self.lowest_bid("1K", "1P", pts=25), PASS)


if __name__ == "__main__":
    unittest.main()
