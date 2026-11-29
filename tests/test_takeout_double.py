import unittest

from bidding.bids.bids import Bid
from bidding.bids.hands import MetaSuit
from bidding.bids.takeout_double import TakeoutDouble
from tests.helpers import make_hand


def takeout(spec: str, *opp_suit_codes: str) -> TakeoutDouble:
    return TakeoutDouble(make_hand(spec).cards_count, set(opp_suit_codes))


class TestAllowed(unittest.TestCase):
    def test_three_unnamed_suits(self):
        self.assertTrue(takeout("4-AK32-Q432-K432", "P").allowed())
        self.assertTrue(takeout("AK3-A432-Q432-K4", "T").allowed())  # majors 3 + 4 = 7

    def test_unnamed_suit_shorter_than_3(self):
        self.assertFalse(takeout("AK32-A432-Q432-K", "K").allowed())

    def test_majors_too_short(self):
        self.assertFalse(takeout("AK3-A43-Q432-K32", "C").allowed())  # single major with 3
        self.assertFalse(takeout("AK3-A32-Q432-K32", "T").allowed())  # majors 3 + 3

    def test_two_unnamed_suits_need_4_cards_each(self):
        self.assertTrue(takeout("AK32-5432-Q432-K", "C", "T").allowed())
        self.assertFalse(takeout("AK32-5432-Q43-K4", "C", "T").allowed())


class TestAnswer(unittest.TestCase):
    def test_sorted_suits(self):
        self.assertEqual(
            takeout("4-AK32-Q432-K432", "P").sorted_suits,
            [MetaSuit.HEARTS, MetaSuit.DIAMONDS, MetaSuit.CLUBS],
        )

    def test_answer_without_jump(self):
        self.assertEqual(takeout("4-AK32-Q432-K432", "P").answer(Bid("1P"), False), "2C")

    def test_answer_with_jump(self):
        cases = {
            "4-AK32-Q432-K432": "3C",  # 4 hearts: single jump
            "4-AK432-Q432-K32": "3C",  # 5 hearts: double jump, max level 3
            "4-AK4322-Q32-K32": "4C",  # 6 hearts: triple jump, max level 4
            "4-AK3-Q432-K5432": "3T",  # 5 clubs: level 3
        }
        for spec, expected in cases.items():
            self.assertEqual(takeout(spec, "P").answer(Bid("1P"), True), expected, spec)


if __name__ == "__main__":
    unittest.main()
