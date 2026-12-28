import unittest
from unittest.mock import patch

from bidding.bids.bid_producers import BidProducer
from bidding.bids.bid_records import BidRecord
from bidding.bids.bid_senses import BidSense
from bidding.bids.bids import PASS, Camp, Forcing
from bidding.bids.hands import MetaSuit
from bidding.bids.hazes import Fit, Haze
from tests.helpers import make_hand, make_record

HEARTS_FIT = Fit(suit=MetaSuit.HEARTS, player_count=3, partner_count=5)
CLUBS_FIT = Fit(suit=MetaSuit.CLUBS, player_count=4, partner_count=4)


def make_producer(*raw_bids: str, forcing: Forcing | None = None) -> BidProducer:
    """Returns the producer of the player who bids after given bids, as run() sets it."""
    record = make_record(*raw_bids)
    producer = BidProducer()
    producer.hand = make_hand("AK32-A54-K432-32")
    producer.record = record
    producer.haze = Haze()
    producer.player_rank = BidRecord.next_rank(record.last.rank)
    producer.camp = Camp.from_rank(producer.player_rank)
    producer.partner_rank = producer.camp.other_rank(producer.player_rank)
    producer.partner_bid = record.second_last
    producer.forcing = forcing
    producer.last_normal_bid = record.last_normal_bid()
    return producer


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

    def test_forcing_is_the_value_expected_by_partner(self):
        producer = make_producer("1P", PASS)
        fit = Fit(suit=MetaSuit.HEARTS, player_count=5, partner_count=2)
        sense = producer._make_lowest_bid(fit, 25)
        self.assertEqual(Forcing.from_value(sense.forcing), Forcing.PASS)


class TestForcing(unittest.TestCase):
    @staticmethod
    def run_after(producer: BidProducer, forcing: str) -> BidSense:
        """Runs producer for player 3, after 1P of his partner with given forcing."""
        record = BidRecord()
        record.add_bidding(BidSense(id=0, raw_bid="1P", spade_count=">=5", forcing=forcing))
        haze = Haze()
        haze.store(record.last.sense, 1, None, {})
        record.add_bidding(BidSense.passe())
        return producer.run(make_hand("5432-432-432-432"), record, haze)

    def test_run_sets_forcing_of_partner_last_bid(self):
        producer = BidProducer()  # Same instance, as in bid engine
        for value, expected in [("", None)] + [(f.value, f) for f in Forcing]:
            with self.subTest(forcing=value):
                self.run_after(producer, value)
                self.assertEqual(producer.forcing, expected)

    def test_pass_if_partner_bid_is_forcing_pass(self):
        self.assertEqual(self.run_after(BidProducer(), Forcing.PASS.value).raw_bid, PASS)


class TestMakeLowestFittedBidOrPass(unittest.TestCase):
    def test_bid_if_points_allow_its_level(self):
        for pts, expected in [(22, PASS), (23, "2C"), (25, "2C")]:
            with self.subTest(pts=pts):
                sense = make_producer("1P", PASS)._make_lowest_fitted_bid_or_pass(HEARTS_FIT, pts)
                self.assertEqual((sense.raw_bid, sense.forcing), (expected, ""))

    def test_forced_player_bids_without_points_then_partner_passes(self):
        for forcing in (Forcing.ONCE, Forcing.ROUND, Forcing.AUTO):
            with self.subTest(forcing=forcing):
                producer = make_producer("1P", PASS, forcing=forcing)
                sense = producer._make_lowest_fitted_bid_or_pass(HEARTS_FIT, 15)
                self.assertEqual((sense.raw_bid, sense.forcing), ("2C", Forcing.PASS.value))

    def test_forced_player_with_points_does_not_stop_partner(self):
        producer = make_producer("1P", PASS, forcing=Forcing.ONCE)
        sense = producer._make_lowest_fitted_bid_or_pass(HEARTS_FIT, 23)
        self.assertEqual((sense.raw_bid, sense.forcing), ("2C", ""))

    def test_six_trumps_are_shown_over_partner_no_trump(self):
        for forcing, pts in [(None, 23), (Forcing.ONCE, 15)]:
            with self.subTest(forcing=forcing):
                producer = make_producer("1SA", PASS, forcing=forcing)
                sense = producer._make_lowest_fitted_bid_or_pass(HEARTS_FIT, pts)
                self.assertEqual((sense.raw_bid, sense.suit_count), ("2C", "6"))
        sense = make_producer("1P", PASS)._make_lowest_fitted_bid_or_pass(HEARTS_FIT, 23)
        self.assertEqual(sense.suit_count, "")

    def test_pass_if_last_bid_is_on_fit_suit(self):
        sense = make_producer("2C", PASS)._make_lowest_fitted_bid_or_pass(HEARTS_FIT, 25)
        self.assertEqual(sense.raw_bid, PASS)

    def test_forced_player_never_bids_above_level_7(self):
        producer = make_producer("7P", PASS, forcing=Forcing.ONCE)
        self.assertEqual(
            producer._make_lowest_fitted_bid_or_pass(HEARTS_FIT, 40).raw_bid, PASS
        )

    def test_pass_shows_no_trump_count(self):
        """Opponent has bid our suit over partner no trump: haze can't store a count."""
        for forcing in (None, Forcing.ONCE):
            with self.subTest(forcing=forcing):
                producer = make_producer("1SA", "2C", forcing=forcing)
                sense = producer._make_lowest_fitted_bid_or_pass(HEARTS_FIT, 24)
                self.assertEqual((sense.raw_bid, sense.suit_count), (PASS, ""))


class TestCampIsSlamming(unittest.TestCase):
    def test_slam_starts_from_31_points(self):
        producer = make_producer("1C", PASS)
        self.assertFalse(producer._camp_is_slamming(HEARTS_FIT, 30))
        self.assertIsNone(producer.slam)
        self.assertTrue(producer._camp_is_slamming(HEARTS_FIT, 31))
        self.assertEqual(producer.slam.camp, Camp.OPEN)

    def test_started_slam_is_kept_whatever_points_are(self):
        producer = make_producer("1C", PASS)
        producer._camp_is_slamming(HEARTS_FIT, 31)
        slam = producer.slam
        for pts in (20, 35):
            self.assertTrue(producer._camp_is_slamming(HEARTS_FIT, pts))
            self.assertIs(producer.slam, slam)

    def test_slam_belongs_to_a_single_camp(self):
        producer = make_producer("1C", PASS)
        producer._camp_is_slamming(HEARTS_FIT, 31)
        slam = producer.slam
        producer.camp = Camp.INT
        self.assertFalse(producer._camp_is_slamming(CLUBS_FIT, 35))
        self.assertIs(producer.slam, slam)

    def test_starting_slam_shows_the_fit(self):
        producer = make_producer("1C", PASS)
        producer.haze.hands[1].h_suits[MetaSuit.HEARTS].set_length(">=5")
        producer._camp_is_slamming(HEARTS_FIT, 31)
        self.assertEqual(producer.haze.cards_count(3, MetaSuit.HEARTS), 3)


class TestMakeFittedBid(unittest.TestCase):
    def fitted_bid(self, *raw_bids: str, fit: Fit, pts: int) -> BidSense:
        sense = make_producer(*raw_bids)._make_fitted_bid(fit, pts)
        self.assertIsInstance(sense, BidSense)
        return sense

    def test_game_is_bid_according_to_points(self):
        cases = [(HEARTS_FIT, 26, "4C"), (HEARTS_FIT, 30, "4C"), (CLUBS_FIT, 28, "5T")]
        for fit, pts, expected in cases:
            with self.subTest(suit=fit.suit, pts=pts):
                sense = self.fitted_bid("1P", PASS, fit=fit, pts=pts)
                self.assertEqual((sense.raw_bid, sense.forcing), (expected, Forcing.PASS.value))

    def test_lowest_bid_or_pass_below_game(self):
        cases = [(HEARTS_FIT, 25, "2C"), (HEARTS_FIT, 20, PASS), (CLUBS_FIT, 27, "2T")]
        for fit, pts, expected in cases:
            with self.subTest(suit=fit.suit, pts=pts):
                self.assertEqual(self.fitted_bid("1P", PASS, fit=fit, pts=pts).raw_bid, expected)

    def test_pass_if_game_is_not_above_last_bid(self):
        cases = [("4C", HEARTS_FIT, 26), ("4P", HEARTS_FIT, 26), ("5K", CLUBS_FIT, 28)]
        for raw_bid, fit, pts in cases:
            with self.subTest(raw_bid=raw_bid):
                self.assertEqual(self.fitted_bid(raw_bid, PASS, fit=fit, pts=pts).raw_bid, PASS)

    def test_lowest_bid_above_game_if_points_allow_it(self):
        cases = [(29, PASS), (30, "5C")]
        for pts, expected in cases:
            with self.subTest(pts=pts):
                sense = self.fitted_bid("4P", PASS, fit=HEARTS_FIT, pts=pts)
                self.assertEqual(sense.raw_bid, expected)

    def test_slam_is_bid_by_slam_instance(self):
        producer = make_producer("1C", PASS)
        producer._camp_is_slamming(HEARTS_FIT, 31)
        expected = BidSense(id=0, raw_bid="4SA")
        with patch.object(producer.slam, "next_bid", return_value=expected) as next_bid:
            self.assertIs(producer._make_fitted_bid(HEARTS_FIT, 31), expected)
        next_bid.assert_called_once_with(
            producer.hand, producer.partner_bid, producer.last_normal_bid
        )


if __name__ == "__main__":
    unittest.main()
