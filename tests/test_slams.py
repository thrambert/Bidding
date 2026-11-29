import unittest

from bidding.bids.bids import Bid, Camp
from bidding.bids.hands import MetaSuit
from bidding.bids.slams import Slam
from tests.helpers import make_hand


class TestBlackwoodRedemand(unittest.TestCase):
    # 1m: successive `if` let later branches overwrite the bid of earlier ones.
    def redemand(
        self, hand_spec: str, partner_raw_bid: str, nbr_trumps: int
    ) -> tuple[str, Slam.Stage]:
        slam = Slam(Camp.OPEN, MetaSuit.SPADES, nbr_trumps, 33, Bid("1P"))
        partner_bid = Bid(partner_raw_bid)
        slam.last_normal_bid = partner_bid
        sense = slam._blackwood_redemand(make_hand(hand_spec), partner_bid)
        return sense.raw_bid, slam.stage

    def test_3_keys_with_9_trumps_stops_at_minimum(self):
        # 3 aces, no trump king + partner 0 key (5T) = 3 keys.
        self.assertEqual(self.redemand("A432-A32-A32-432", "5T", 9), ("5P", Slam.Stage.STOP))

    def test_5_keys_bids_slam(self):
        # 3 aces + trump king + partner 1 key (5K) = 5 keys, 8 trumps, no queen.
        self.assertEqual(self.redemand("AK32-A32-A32-432", "5K", 8), ("6P", Slam.Stage.STOP))

    def test_4_keys_without_queen_asks_for_queen(self):
        # 4 keys + partner 0 key (5T), 8 trumps, no queen.
        self.assertEqual(self.redemand("AK32-A32-A32-432", "5T", 8), ("5K", Slam.Stage.QUEEN_ASK))


def spade_slam(partner_raw_bid: str = "3P", points: int = 33, stage=None) -> Slam:
    slam = Slam(Camp.OPEN, MetaSuit.SPADES, 9, points, Bid(partner_raw_bid))
    if stage:
        slam.stage = stage
    return slam


def next_raw_bid(slam: Slam, hand_spec: str, partner_raw_bid: str, ctrls=frozenset()) -> str:
    partner_bid = Bid(partner_raw_bid)
    return slam.next_bid(make_hand(hand_spec), partner_bid, partner_bid, set(ctrls)).raw_bid


class TestBlackwoodAnswer(unittest.TestCase):
    def test_4SA_starts_keys_answer(self):
        self.assertEqual(spade_slam("4SA").stage, Slam.Stage.KEYS_ASK)

    def test_answers_3014(self):
        cases = {
            "K432-Q32-K32-K32": "5K",  # 1 key: trump king
            "A432-A32-K32-K32": "5C",  # 2 keys without queen
            "AQ32-A32-K32-K32": "5P",  # 2 keys with queen
            "AK32-A32-K32-K32": "5T",  # 3 keys
            "AK32-A32-A32-432": "5K",  # 4 keys
        }
        for spec, expected in cases.items():
            slam = spade_slam("4SA")
            self.assertEqual(next_raw_bid(slam, spec, "4SA"), expected, spec)
            self.assertEqual(slam.stage, Slam.Stage.KEYS_R)


class TestControls(unittest.TestCase):
    def test_ctrl_bids_exclude_trump(self):
        self.assertEqual([b.raw for b in spade_slam()._ctrl_bids], ["4T", "4K", "4C"])

    def test_cheapest_control_is_bid(self):
        slam = spade_slam()
        self.assertEqual(next_raw_bid(slam, "AK32-A32-K32-432", "3P"), "4K")
        self.assertEqual(slam.stage, Slam.Stage.CTRLS)
        self.assertEqual(next_raw_bid(spade_slam(), "AK32-432-K32-A32", "3P"), "4T")

    def test_all_controls_asks_for_keys(self):
        slam = spade_slam()
        self.assertEqual(next_raw_bid(slam, "AK32-A32-K32-K32", "3P"), "4SA")
        self.assertEqual(slam.stage, Slam.Stage.KEYS_ASK)

    def test_missing_skipped_control_stops_at_game(self):
        # Partner cue-bid 4T, hearts controlled, nobody controls diamonds.
        slam = spade_slam("4T")
        self.assertEqual(next_raw_bid(slam, "AK32-432-432-A32", "4T", {"C"}), "4P")
        self.assertEqual(slam.stage, Slam.Stage.STOP)


class TestQueen(unittest.TestCase):
    def test_queen_answer_with_queen_shows_cheapest_king(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_ASK)
        self.assertEqual(next_raw_bid(slam, "Q432-K32-K32-K32", "5C"), "6T")
        self.assertEqual(slam.stage, Slam.Stage.QUEEN_R)

    def test_queen_answer_with_queen_and_no_king(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_ASK)
        self.assertEqual(next_raw_bid(slam, "Q432-Q32-Q32-Q32", "5C"), "6P")

    def test_queen_answer_without_queen(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_ASK)
        self.assertEqual(next_raw_bid(slam, "J432-K32-K32-K32", "5C"), "5P")

    def test_grand_slam_when_partner_king_saves_a_loss(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_R)
        self.assertEqual(next_raw_bid(slam, "A432-K32-A32-K32", "6K"), "7P")
        self.assertEqual(slam.stage, Slam.Stage.STOP)

    def test_small_slam_when_partner_king_saves_nothing(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_R)
        self.assertEqual(next_raw_bid(slam, "A432-K32-AQ2-K32", "6K"), "6P")

    def test_pass_after_slam_in_trump(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_R)
        self.assertEqual(next_raw_bid(slam, "A432-K32-AJ2-K32", "6P"), "passe")
        self.assertEqual(next_raw_bid(slam, "A432-K32-AJ2-K32", "6P"), "passe")  # STOP


if __name__ == "__main__":
    unittest.main()
