import unittest

from bidding.bids.hands import MetaSuit
from tests.helpers import make_hand


class TestDefTricks(unittest.TestCase):
    # 1c: pattern 'AR' never matched, the king's abbreviation being 'K'.
    def test_ace_king_counts_two_tricks(self):
        self.assertEqual(make_hand("AK32-A54-K432-32").def_tricks, 3)

    def test_ace_king_in_long_suit_counts_one_trick(self):
        self.assertEqual(make_hand("AK5432-A5-432-32").def_tricks, 2)


class TestRankComparisons(unittest.TestCase):
    # 1d: ranks were compared to strings ('KING', 'ACE'...).
    def test_king_second(self):
        hand = make_hand("AK32-K5-QJ32-432")
        self.assertTrue(hand.king_second(MetaSuit.HEARTS))
        self.assertFalse(hand.king_second(MetaSuit.SPADES))

    def test_covering_count(self):
        # Bicolor: spades AKQ (3) + hearts K (1); others: diamond A (1) + club KQ (1).
        hand = make_hand("AKQ32-K5432-A-KQ")
        self.assertEqual(hand.covering_count([MetaSuit.SPADES, MetaSuit.HEARTS]), 6)


class TestWonTricksHonors(unittest.TestCase):
    # 1e: only pattern 'AKQ' was tested, any other returned 0.
    def test_patterns_beyond_first_one(self):
        hand = make_hand("AK32-A54-K432-32")
        cases = {"AKQ2": 3, "AK": 2, "A5": 1, "KQ3": 1.25, "K4": 0.5, "Q32": 0.25, "J5": 0, "": 0}
        for cards, expected in cases.items():
            self.assertEqual(hand._won_tricks_honors(cards), expected, cards)

    def test_won_tricks_includes_honors(self):
        # Length: 0.5 (spades) + 0.5 (diamonds); honors: AK 2 + A 1 + K. 0.5
        self.assertEqual(make_hand("AK32-A54-K432-32").won_tricks, 4.5)


class TestOneMajorAce(unittest.TestCase):
    # 1f: aces_count was not called, so the result was always False.
    def test_single_major_ace(self):
        self.assertTrue(make_hand("A5432-K5432-K2-2").has_one_major_ace_and_no_minor())

    def test_minor_ace_too(self):
        self.assertFalse(make_hand("A5432-K5432-A2-2").has_one_major_ace_and_no_minor())

    def test_two_major_aces(self):
        self.assertFalse(make_hand("A5432-A5432-32-2").has_one_major_ace_and_no_minor())


class TestTricks(unittest.TestCase):
    def test_won_def_and_lost_tricks(self):
        # Won: AKQ32 1.5+3, K5 0.5, QJ32 0.5+0.75, T4 0. Lost: K5 1, QJ32 2, T4 2.
        hand = make_hand("AKQ32-K5-QJ32-T4")
        self.assertEqual(hand.won_tricks, 6.25)
        self.assertEqual(hand.def_tricks, 2)
        self.assertEqual(hand.lost_tricks, 5)

    def test_tricks_with_a_void(self):
        hand = make_hand("AKQ32-K5432-QJ3-")
        self.assertEqual(hand.won_tricks, 7.25)
        self.assertEqual(hand.lost_tricks, 4)


class TestPoints(unittest.TestCase):
    def test_honor_and_length_points(self):
        hand = make_hand("AKQ32-K5-QJ32-T4")
        self.assertEqual(hand.points_H, 15)
        self.assertEqual(hand.points_HL, 16)

    def test_hld_points(self):
        # 16 HL - 1 (5th trump) + 1 per doubleton (hearts, clubs); 8 trumps add nothing.
        hand = make_hand("AKQ32-K5-QJ32-T4")
        self.assertEqual(hand.points_HLD(MetaSuit.SPADES, 3), 17)
        # 9 trumps add 2.
        self.assertEqual(hand.points_HLD(MetaSuit.SPADES, 4), 19)


class TestControlsAndKeys(unittest.TestCase):
    def test_controls_are_ace_king_singleton_or_void(self):
        self.assertEqual(make_hand("AKQ32-K5-QJ32-T4").controlled_suit_codes(), {"P", "C"})
        self.assertEqual(make_hand("AKQ32-K5432-QJ3-").controlled_suit_codes(), {"P", "C", "T"})
        self.assertTrue(make_hand("AK32-5432-QJ32-4").controls(MetaSuit.CLUBS))

    def test_blackwood_keys(self):
        self.assertEqual(make_hand("AKQ32-K5-QJ32-T4").blackwood_keys(MetaSuit.SPADES), (2, True))
        self.assertEqual(make_hand("AKQ32-K5-QJ32-T4").blackwood_keys(MetaSuit.HEARTS), (2, False))
        self.assertEqual(make_hand("5432-A32-A32-A32").blackwood_keys(MetaSuit.SPADES), (3, False))

    def test_stops_count(self):
        hand = make_hand("AKQ32-K5-QJ32-T4")
        stops = {suit: hand.stops_count(suit) for suit in MetaSuit.four_suits()}
        expected = {MetaSuit.SPADES: 3, MetaSuit.HEARTS: 1, MetaSuit.DIAMONDS: 1, MetaSuit.CLUBS: 0}
        self.assertEqual(stops, expected)
        self.assertEqual(make_hand("AKQ32-K5432-QJ3-").stops_count(MetaSuit.CLUBS), 0)


class TestShape(unittest.TestCase):
    def test_distribution(self):
        self.assertEqual(
            sorted(make_hand("AKQ32-K5-QJ32-T4").distribution),
            ["5-4-2-2", "bicolore", "irrégulier", "semi-régulier"],
        )

    def test_longest_suits_lowest_first_up_to_4_cards(self):
        hand = make_hand("AK2-A2-AK432-K32")
        self.assertEqual(hand.longest_suits, (MetaSuit.DIAMONDS, MetaSuit.CLUBS))
        self.assertEqual(hand.count_longest, (5, 3))

    def test_longest_suits_highest_first_from_5_cards(self):
        hand = make_hand("AK432-A2-AK432-2")
        self.assertEqual(hand.longest_suits, (MetaSuit.SPADES, MetaSuit.DIAMONDS))

    def test_best_minor_and_major(self):
        cases = {
            "AKQ32-K5-QJ32-T4": ("K", "P"),
            "5432-K32-Q32-T43": ("T", "P"),  # minors 3-3 -> clubs
            "543-K432-Q432-T4": ("K", "C"),  # minors 4-2, majors 3-4
            "5432-K432-Q32-T4": ("K", "C"),  # majors 4-4 -> hearts
            "54322-K5432-Q3-T": ("K", "P"),  # majors 5-5 -> spades
        }
        for spec, codes in cases.items():
            hand = make_hand(spec)
            self.assertEqual((hand.best_minor_code, hand.best_major_code), codes, spec)

    def test_repr(self):
        self.assertEqual(repr(make_hand("AKQ32-K5432-QJ3-")), "AKQ32-K5432-QJ3-")


class TestStrongSuits(unittest.TestCase):
    def test_strong_suits(self):
        hand = make_hand("AKQ32-K5-QJ32-T4")
        self.assertEqual(hand.strong_suits, [MetaSuit.HEARTS, MetaSuit.SPADES])

    def test_strong_suits_with_a_void(self):
        hand = make_hand("AKQ32-K5432-QJ3-")
        self.assertEqual(hand.strong_suits, [MetaSuit.HEARTS, MetaSuit.SPADES])


if __name__ == "__main__":
    unittest.main()
