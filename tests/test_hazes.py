import unittest

from bidding.bids.hands import MetaSuit
from bidding.bids.hazes import Fit, Haze, HazySuit
from tests.helpers import make_hand


def haze_with_partner(**min_lengths: int) -> Haze:
    """Partner is rank 3; keys are MetaSuit names, e.g. HEARTS=4."""
    haze = Haze()
    for name, count in min_lengths.items():
        haze.hands[3].h_suits[MetaSuit[name]].set_length(f">={count}")
    return haze


def fit(suit: MetaSuit, player: int, partner: int) -> Fit:
    return Fit(suit=suit, player_count=player, partner_count=partner)


class TestHazySuit(unittest.TestCase):
    def length_after(self, *exprs: str) -> tuple[int, int]:
        suit = HazySuit(suit=MetaSuit.SPADES)
        for expr in exprs:
            suit.set_length(expr)
        return suit.min_nbr, suit.max_nbr

    def test_default_interval(self):
        self.assertEqual(self.length_after(), (0, 13))

    def test_each_expression_from_a_fresh_suit(self):
        # Expected (min_nbr, max_nbr), both inclusive.
        cases = {
            "5": (5, 5),  # bare number: exactly n
            "=5": (5, 5),
            "0": (0, 0),
            "10": (10, 10),  # two-digit values
            "=12": (12, 12),
            ">=4": (4, 13),
            ">4": (5, 13),
            "<=3": (0, 3),
            "<3": (0, 2),
            ">=10": (10, 13),
            "<10": (0, 9),
        }
        for expr, expected in cases.items():
            with self.subTest(expr=expr):
                self.assertEqual(self.length_after(expr), expected)

    def test_successive_expressions_intersect(self):
        cases = {
            (">=4", ">=3", "<=6", "<=7"): (4, 6),
            (">=4", "<6"): (4, 5),
            (">=3", "5"): (5, 5),
            ("5", ">=3", "<=7"): (5, 5),  # a looser bound never widens the interval
        }
        for exprs, expected in cases.items():
            with self.subTest(exprs=exprs):
                self.assertEqual(self.length_after(*exprs), expected)

    def test_contradictory_expression_replaces_the_interval(self):
        cases = {
            (">=5", "<=3"): ((0, 3), "old spread (5, 13), new (0, 3)"),
            ("<=3", ">=5"): ((5, 13), "old spread (0, 3), new (5, 13)"),
            ("4", "6"): ((6, 6), "old spread (4, 4), new (6, 6)"),
        }
        for exprs, (expected, message) in cases.items():
            with self.subTest(exprs=exprs):
                with self.assertLogs("bidding.bids.hazes", level="WARNING") as logs:
                    self.assertEqual(self.length_after(*exprs), expected)
                self.assertEqual(len(logs.records), 1)
                self.assertIn(f"pique: {message}", logs.output[0])

    def test_compatible_expressions_log_nothing(self):
        with self.assertNoLogs("bidding.bids.hazes", level="WARNING"):
            self.length_after(">=4", "<=6", "5", ">=5", "<=5")


class TestHazeFit(unittest.TestCase):
    PLAYER = "432-AK32-Q432-K4"  # P3 C4 K4 T2

    def test_no_fit(self):
        self.assertIsNone(Haze().fit(make_hand(self.PLAYER).cards_count, 3))

    def test_equal_fits_prefer_balanced_one(self):
        haze = haze_with_partner(HEARTS=4, SPADES=5)
        self.assertEqual(
            haze.fit(make_hand(self.PLAYER).cards_count, 3), fit(MetaSuit.HEARTS, 4, 4)
        )

    def test_longest_fit(self):
        haze = haze_with_partner(HEARTS=4, SPADES=5)
        result = haze.fit(make_hand("4322-AK32-Q43-K4").cards_count, 3)
        self.assertEqual(result, fit(MetaSuit.SPADES, 4, 5))

    def test_major_fit_among_three_fits(self):
        haze = haze_with_partner(CLUBS=4, DIAMONDS=4, HEARTS=4)
        result = haze.fit(make_hand("2-AK32-Q432-K432").cards_count, 3)
        self.assertEqual(result.suit, MetaSuit.HEARTS)


class TestFitGetBest(unittest.TestCase):
    def test_major_8_preferred_to_minor(self):
        best = Fit.get_best([fit(MetaSuit.CLUBS, 5, 4), fit(MetaSuit.HEARTS, 4, 4)])
        self.assertEqual(best.suit, MetaSuit.HEARTS)
        best = Fit.get_best([fit(MetaSuit.HEARTS, 5, 4), fit(MetaSuit.CLUBS, 4, 4)])
        self.assertEqual(best.suit, MetaSuit.HEARTS)

    def test_same_group_longest_then_balanced(self):
        best = Fit.get_best([fit(MetaSuit.HEARTS, 4, 4), fit(MetaSuit.SPADES, 5, 4)])
        self.assertEqual(best.suit, MetaSuit.SPADES)
        best = Fit.get_best([fit(MetaSuit.HEARTS, 4, 4), fit(MetaSuit.SPADES, 5, 3)])
        self.assertEqual(best.suit, MetaSuit.HEARTS)

    def test_empty_and_single(self):
        self.assertIsNone(Fit.get_best([]))
        self.assertEqual(Fit.get_best([fit(MetaSuit.CLUBS, 4, 4)]).suit, MetaSuit.CLUBS)


if __name__ == "__main__":
    unittest.main()
