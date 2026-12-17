import unittest

from bidding.bids.bids import Bid, Camp, Forcing
from bidding.bids.hands import MetaSuit
from bidding.bids.hazes import Fit
from bidding.bids.slams import Control, Slam
from tests.helpers import make_hand

SPADES = MetaSuit.SPADES


def spade_slam(points: int = 33, trumps: int = 9, ctrls=(), stage=None) -> Slam:
    fit = Fit(suit=SPADES, player_count=5, partner_count=trumps - 5)
    slam = Slam(Camp.OPEN, fit, points, set(ctrls))
    if stage:
        slam.stage = stage
    return slam


def next_raw_bid(slam: Slam, hand_spec: str, partner_raw_bid: str, last_raw_bid=None) -> str:
    partner_bid = Bid(partner_raw_bid)
    last_bid = Bid(last_raw_bid) if last_raw_bid else partner_bid
    return slam.next_bid(make_hand(hand_spec), partner_bid, last_bid).raw_bid


def spade_control(declared=()) -> Control:
    return Control(Camp.OPEN, set(declared), SPADES)


class TestControlNext(unittest.TestCase):
    def test_trump_is_a_known_control(self):
        self.assertEqual(spade_control().trump_set, {"P"})
        self.assertEqual(Control(Camp.OPEN, set(), None).trump_set, set())

    def test_cheapest_control_is_bid(self):
        self.assertEqual(spade_control().next(Bid("3P"), {"P", "T", "K"}).raw, "4T")
        self.assertEqual(spade_control().next(Bid("3P"), {"P", "C", "K"}).raw, "4K")

    def test_bid_control_is_recorded(self):
        control = spade_control()
        control.next(Bid("3P"), {"C", "K"})
        self.assertEqual(control.declared_ctrls, {"K"})
        self.assertEqual([b.raw for b in control.done_ctrl_bids], ["4K"])
        self.assertFalse(control.get_all)

    def test_level_rules(self):
        cases = {
            ("4C", "T"): "5T",  # no higher suit at the same level: next level
            ("3SA", "K"): "4K",
        }
        for (last, ctrl), expected in cases.items():
            with self.subTest(last=last, ctrl=ctrl):
                self.assertEqual(spade_control().next(Bid(last), {ctrl}).raw, expected)

    def test_controls_start_above_3C(self):
        control = Control(Camp.OPEN, set(), MetaSuit.HEARTS)
        self.assertEqual(control.next(Bid("2C"), {"P"}).raw, "3P")

    def test_all_controls(self):
        control = spade_control()
        self.assertIsNone(control.next(Bid("3P"), {"T", "K", "C"}))
        self.assertTrue(control.get_all)

    def test_all_controls_with_declared_ones(self):
        control = spade_control(declared={"T", "K"})
        self.assertIsNone(control.next(Bid("4K"), {"C"}))
        self.assertTrue(control.get_all)

    def test_nothing_new_to_declare(self):
        control = spade_control()
        self.assertIsNone(control.next(Bid("3P"), set()))
        self.assertFalse(control.get_all)


class TestControlMissing(unittest.TestCase):
    """Control is shared by both partners: done_ctrl_bids alternates their bids."""

    def sequence(self, *hands_ctrls: set[str]) -> tuple[Control, list]:
        control, last_bid, bids = spade_control(), Bid("3P"), []
        for hand_ctrls in hands_ctrls:
            bid = control.next(last_bid, hand_ctrls)
            bids.append(bid.raw if bid else None)
            last_bid = bid or last_bid
        return control, bids

    def test_skipped_control_held_by_player(self):
        # A 4T, B 4C skipping diamonds, A holds diamonds: all controls.
        control, bids = self.sequence({"T"}, {"C"}, {"T", "K"})
        self.assertEqual(bids, ["4T", "4C", None])
        self.assertTrue(control.get_all)

    def test_skipped_control_missing(self):
        # A 4T, B 4C skipping diamonds, A has no diamond control either.
        control, bids = self.sequence({"T"}, {"C"}, {"T"})
        self.assertEqual(bids, ["4T", "4C", None])
        self.assertFalse(control.get_all)

    def test_control_skipped_by_first_bid_is_missing(self):
        # Skips are checked from the first control bid on.
        # A 4K skipping clubs, B has no club control: B must stop.
        control, bids = self.sequence({"K"}, {"C"})
        self.assertEqual(bids, ["4K", None])
        self.assertFalse(control.get_all)


class TestSlamControls(unittest.TestCase):
    def test_cheapest_control_bid(self):
        slam = spade_slam()
        bid = slam.next_bid(make_hand("AK32-A32-K32-432"), Bid("3P"), Bid("3P"))
        self.assertEqual((bid.raw_bid, bid.suit_control), ("4K", True))
        self.assertEqual(slam.stage, Slam.Stage.CTRLS)

    def test_all_controls_asks_for_keys(self):
        slam = spade_slam()
        self.assertEqual(next_raw_bid(slam, "AK32-A32-K32-K32", "3P"), "4SA")
        self.assertEqual(slam.stage, Slam.Stage.KEYS_ASK)

    def test_all_controls_above_4SA_concludes_without_asking_for_keys(self):
        # Points give the level, but no grand slam without knowing keys.
        for points, expected in {32: "5P", 33: "6P", 37: "6P"}.items():
            with self.subTest(points=points):
                slam = spade_slam(points=points)
                self.assertEqual(next_raw_bid(slam, "AK32-A32-K32-K32", "5T"), expected)
                self.assertEqual(slam.stage, Slam.Stage.STOP)

    def test_no_control_search_from_level_6(self):
        for last, expected in {"6SA": "passe", "7SA": "passe", "6T": "6P", "6P": "passe"}.items():
            with self.subTest(last=last):
                slam = spade_slam(points=36)
                self.assertEqual(next_raw_bid(slam, "AK32-A32-K32-432", last), expected)
                self.assertEqual(slam.stage, Slam.Stage.STOP)

    def test_missing_control_retreats_to_game(self):
        # Shared slam: A 4T, B 4C skipping diamonds, A has no diamond control.
        slam = spade_slam()
        a_hand, b_hand = make_hand("AK32-432-432-A32"), make_hand("AK32-A32-432-432")
        bid_a = slam.next_bid(a_hand, Bid("3P"), Bid("3P"))
        bid_b = slam.next_bid(b_hand, Bid(bid_a.raw_bid), Bid(bid_a.raw_bid))
        bid = slam.next_bid(a_hand, Bid(bid_b.raw_bid), Bid(bid_b.raw_bid))
        self.assertEqual([bid_a.raw_bid, bid_b.raw_bid], ["4T", "4C"])
        self.assertEqual((bid.raw_bid, bid.forcing), ("4P", Forcing.PASS.value))
        self.assertEqual(slam.stage, Slam.Stage.STOP)


class TestBlackwoodAnswer(unittest.TestCase):
    def test_answers_3014(self):
        cases = {
            "K432-Q32-K32-K32": "5K",  # 1 key: trump king
            "A432-A32-K32-K32": "5C",  # 2 keys without queen
            "AQ32-A32-K32-K32": "5P",  # 2 keys with queen
            "AK32-A32-K32-K32": "5T",  # 3 keys
            "AK32-A32-A32-432": "5K",  # 4 keys
        }
        for spec, expected in cases.items():
            with self.subTest(hand=spec):
                slam = spade_slam()
                self.assertEqual(next_raw_bid(slam, spec, "4SA"), expected)
                self.assertEqual(slam.stage, Slam.Stage.KEYS_R)

    def test_passes_when_opponent_bids_above_the_answer(self):
        self.assertEqual(next_raw_bid(spade_slam(), "A432-A32-K32-K32", "4SA", "5P"), "passe")
        self.assertEqual(next_raw_bid(spade_slam(), "A432-A32-K32-K32", "4SA", "5T"), "5C")


class TestBlackwoodRedemand(unittest.TestCase):
    def redemand(self, hand_spec: str, partner_raw_bid: str, **slam_args) -> tuple[str, Slam.Stage]:
        slam = spade_slam(**slam_args)
        slam.last_normal_bid = Bid(partner_raw_bid)
        sense = slam._blackwood_redemand(make_hand(hand_spec), Bid(partner_raw_bid))
        return sense.raw_bid, slam.stage

    def test_3_keys_retreats_above_exceeded_game(self):
        # 3 aces, no trump king + partner 0 key (5T) = 3 keys.
        self.assertEqual(self.redemand("A432-A32-A32-432", "5T"), ("5P", Slam.Stage.STOP))

    def test_5_keys_bids_slam_at_points_level(self):
        # 3 aces + trump king + partner 1 key (5K) = 5 keys.
        hand = "AK32-A32-A32-432"
        self.assertEqual(self.redemand(hand, "5K", trumps=8), ("6P", Slam.Stage.STOP))
        self.assertEqual(self.redemand(hand, "5K", trumps=8, points=37), ("7P", Slam.Stage.STOP))

    def test_grand_slam_requires_5_keys(self):
        # 4 keys + partner 0 key (5T) with 9 trumps, then + partner 1 key (5K).
        hand = "AK32-A32-A32-432"
        self.assertEqual(self.redemand(hand, "5T", points=40), ("6P", Slam.Stage.STOP))
        self.assertEqual(self.redemand(hand, "5K", points=37), ("7P", Slam.Stage.STOP))
        self.assertEqual(self.redemand(hand, "5K", points=36), ("6P", Slam.Stage.STOP))

    def test_4_keys_without_queen_asks_for_queen(self):
        # 4 keys + partner 0 key (5T), 8 trumps, no queen.
        self.assertEqual(
            self.redemand("AK32-A32-A32-432", "5T", trumps=8), ("5K", Slam.Stage.QUEEN_ASK)
        )

    def test_doubles_opponent_bid_instead_of_asking_for_queen(self):
        # Same hand as above, but an opponent bids after partner's answer.
        hand = "AK32-A32-A32-432"
        for opponent_bid in ("5K", "5C", "5SA"):
            with self.subTest(opponent_bid=opponent_bid):
                slam = spade_slam(trumps=8, stage=Slam.Stage.KEYS_R)
                self.assertEqual(next_raw_bid(slam, hand, "5T", opponent_bid), "X")
                self.assertEqual(slam.stage, Slam.Stage.STOP)
                self.assertEqual(next_raw_bid(slam, hand, "X", opponent_bid), "passe")

    def test_4_keys_with_9_trumps_bids_slam(self):
        self.assertEqual(self.redemand("AK32-A32-A32-432", "5T"), ("6P", Slam.Stage.STOP))

    def test_small_slam_at_least_when_keys_are_sufficient(self):
        # 3 aces + 2 keys of partner, without queen (5C) or with it (5P).
        hand = "A432-A32-A32-432"
        for points in (31, 32, 33):
            for answer in ("5C", "5P"):
                with self.subTest(points=points, answer=answer):
                    self.assertEqual(
                        self.redemand(hand, answer, points=points), ("6P", Slam.Stage.STOP)
                    )

    def test_answer_above_trump(self):
        # Same keys with hearts as trump.
        fit = Fit(suit=MetaSuit.HEARTS, player_count=5, partner_count=4)
        slam = Slam(Camp.OPEN, fit, 32, set())
        slam.last_normal_bid = Bid("5P")
        sense = slam._blackwood_redemand(make_hand("A32-A432-A32-432"), Bid("5P"))
        self.assertEqual((sense.raw_bid, slam.stage), ("6C", Slam.Stage.STOP))

    def test_partner_does_not_answer_to_4SA(self):
        # Player asked for keys, and his human partner bid something else.
        cases = {"6P": "passe", "6SA": "passe", "6C": "6P", "7SA": "passe"}
        for stage in (Slam.Stage.KEYS_ASK, Slam.Stage.KEYS_R):
            for partner, expected in cases.items():
                with self.subTest(stage=stage, partner=partner):
                    slam = spade_slam(stage=stage)
                    self.assertEqual(next_raw_bid(slam, "AK32-A32-K32-432", partner), expected)
                    self.assertEqual(slam.stage, Slam.Stage.STOP)

    def test_partner_passes_on_4SA(self):
        slam = spade_slam(stage=Slam.Stage.KEYS_ASK)
        self.assertEqual(next_raw_bid(slam, "AK32-A32-K32-432", "passe", "4SA"), "5P")

    def test_unplanned_answer_is_read_as_keys(self):
        # Player has 4 keys, partner answers 1 key: 5 keys.
        slam = spade_slam(stage=Slam.Stage.KEYS_ASK)
        self.assertEqual(next_raw_bid(slam, "AK32-A32-A32-432", "5K"), "6P")

    def test_never_above_level_7(self):
        slam = Slam(Camp.OPEN, Fit(suit=MetaSuit.HEARTS, player_count=8), 33, set())
        self.assertEqual(next_raw_bid(slam, "432-AK32-K32-432", "7P"), "passe")


class TestQueen(unittest.TestCase):
    def test_queen_answer_with_queen_shows_cheapest_king(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_ASK)
        self.assertEqual(next_raw_bid(slam, "Q432-K32-K32-K32", "5C"), "6T")
        self.assertEqual(slam.stage, Slam.Stage.QUEEN_R)

    def test_queen_answer_with_queen_and_no_king(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_ASK)
        self.assertEqual(next_raw_bid(slam, "Q432-Q32-Q32-Q32", "5C"), "6P")

    def test_queen_answer_ignores_king_above_trump(self):
        # 6P would force to 7C.
        fit = Fit(suit=MetaSuit.HEARTS, player_count=4, partner_count=4)
        for hand, expected in {"K32-Q432-Q32-Q32": "6C", "K32-Q432-K32-Q32": "6K"}.items():
            with self.subTest(hand=hand):
                slam = Slam(Camp.OPEN, fit, 33, set())
                slam.stage = Slam.Stage.QUEEN_ASK
                self.assertEqual(next_raw_bid(slam, hand, "5K"), expected)

    def test_queen_answer_without_queen(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_ASK)
        self.assertEqual(next_raw_bid(slam, "J432-K32-K32-K32", "5C"), "5P")

    def test_small_slam_when_partner_shows_a_king(self):
        # A key is missing, so no grand slam even if this king saves a loss.
        for hand in ("A432-K32-A32-K32", "A432-K32-AQ2-K32"):
            with self.subTest(hand=hand):
                slam = spade_slam(stage=Slam.Stage.QUEEN_R, points=37)
                self.assertEqual(next_raw_bid(slam, hand, "6K"), "6P")
                self.assertEqual(slam.stage, Slam.Stage.STOP)

    def test_pass_after_slam_in_trump(self):
        slam = spade_slam(stage=Slam.Stage.QUEEN_R)
        self.assertEqual(next_raw_bid(slam, "A432-K32-AJ2-K32", "6P"), "passe")
        self.assertEqual(next_raw_bid(slam, "A432-K32-AJ2-K32", "6P"), "passe")  # STOP


class TestSlamSenses(unittest.TestCase):
    def assert_sense(self, sense, raw_bid, convention="", artificial=False, forcing=""):
        self.assertEqual(sense.raw_bid, raw_bid)
        self.assertEqual(
            (sense.convention, sense.artificial, sense.forcing), (convention, artificial, forcing)
        )

    def next_sense(self, slam: Slam, hand_spec: str, partner_raw_bid: str):
        partner_bid = Bid(partner_raw_bid)
        return slam.next_bid(make_hand(hand_spec), partner_bid, partner_bid)

    def test_keys_ask_and_answer_are_blackwood(self):
        sense = self.next_sense(spade_slam(), "AK32-A32-K32-K32", "3P")
        self.assert_sense(sense, "4SA", "Blackwood", True, Forcing.ONCE.value)
        sense = self.next_sense(spade_slam(), "AK32-A32-K32-K32", "4SA")
        self.assert_sense(sense, "5T", "Blackwood", True, Forcing.ONCE.value)

    def test_queen_ask(self):
        slam = spade_slam(trumps=8, stage=Slam.Stage.KEYS_R)
        sense = self.next_sense(slam, "AK32-A32-A32-432", "5T")
        self.assert_sense(sense, "5K", "Blackwood", True, Forcing.ONCE.value)
        self.assertEqual(sense.comment, "demande au partenaire s'il a la dame d'atout")

    def test_queen_answers(self):
        cases = {
            "Q432-K32-K32-K32": ("6T", "Blackwood", True),  # Queen and king of clubs
            "Q432-Q32-Q32-Q32": ("6P", "", False),  # Queen without king: natural slam
            "J432-K32-K32-K32": ("5P", "", False),  # No queen: natural trump bid
        }
        for spec, (raw_bid, convention, artificial) in cases.items():
            with self.subTest(hand=spec):
                slam = spade_slam(stage=Slam.Stage.QUEEN_ASK)
                sense = self.next_sense(slam, spec, "5C")
                self.assert_sense(sense, raw_bid, convention, artificial)
                self.assertEqual(sense.comment, "")

    def test_conclusion_is_forcing_pass(self):
        sense = self.next_sense(spade_slam(stage=Slam.Stage.QUEEN_R), "A432-K32-AJ2-K32", "6K")
        self.assert_sense(sense, "6P", forcing=Forcing.PASS.value)


if __name__ == "__main__":
    unittest.main()
