import random
import unittest
from unittest.mock import patch

from bridgebots.deal import PlayerHand
from bridgebots.deal_enums import Direction, Suit
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from bidding.bids.auctions import legal_bids
from bidding.bids.bid_engines import BidEngine
from bidding.bids.bid_rules import BidRule
from bidding.bids.bid_senses import BidSense
from bidding.bids.bids import PASS, Bid
from bidding.bids.files import ExcelToCsv
from bidding.deals.deal_engines import DealMaker, Vulnerability
from bidding.utils import Asset, MyDataException
from bidding.views.bid_items import BidRowItem
from bidding.views.card_items import HandFanItem
from bidding.views.card_pixmaps import CardPixmaps
from bidding.views.mats import BidChaining
from bidding.views.play_windows import PlayWindow, create_deal

HANDS = ["KQ32-A54-K432-32", "JT98-KQ2-Q98-KJ4", "A54-JT98-AJT-AQ5", "76-763-765-T9876"]


def make_deal(dealer=Direction.SOUTH):
    return DealMaker(dealer, Vulnerability.NONE).create_from_str(HANDS)


def make_player_hand(spec: str) -> PlayerHand:
    return PlayerHand.from_string_lists(*(list(ranks) for ranks in spec.split("-")))


def make_rule(**fields) -> BidRule:
    return BidRule(id=1, step="OPEN", opp_next_step="", camp_next_step="", **fields)


class QtTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        Asset.set_project_root()


class TestCards(QtTestCase):
    def test_flattened_cards_are_mostly_white(self):
        # Without flattening, pips cover the whole card.
        for rank in "23456789TA":
            for suit in "SHDC":
                image = CardPixmaps.get(rank + suit, 120, 186).toImage()
                points = [(x, y) for x in range(5, 115, 5) for y in range(5, 181, 5)]
                white = sum(image.pixelColor(x, y).lightness() > 240 for x, y in points)
                self.assertGreater(white / len(points), 0.6, rank + suit)

    def test_fan_alternates_colors(self):
        for spec in ("AK32-A54-K432-32", "AK32--K5432-5432", "AK32-A5432-5432-"):
            cards = HandFanItem.sorted_cards(make_player_hand(spec))
            self.assertEqual(len(cards), 13)
            suits = list(dict.fromkeys(card.suit for card in cards))
            reds = [suit in (Suit.HEARTS, Suit.DIAMONDS) for suit in suits]
            self.assertTrue(all(a != b for a, b in zip(reds, reds[1:], strict=False)), spec)

    def test_bid_row_never_exceeds_its_width(self):
        row = BidRowItem()
        for _ in range(12):
            row.add_bid(Bid("1SA"), animated=False)
        self.assertLessEqual(row.boundingRect().width(), BidRowItem.MAX_WIDTH + 4)


class TestHumanBids(unittest.TestCase):
    def test_illegal_bid_raises(self):
        chaining = BidChaining(make_deal())
        with patch.object(BidRule, "get_rules", return_value=[]):
            chaining.play_human_bid("2C")
            chaining.play_robot_bid()
            with self.assertRaises(MyDataException):
                chaining._bid_engine.interpret_bid(make_deal().hands[Direction.NORTH], 0, "1P")
        self.assertEqual(chaining.raw_bids, ["2C", PASS])

    def test_rule_is_found_even_if_hand_does_not_satisfy_it(self):
        rules = [
            make_rule(raw_bid="2T", points=">=24HL"),
            make_rule(raw_bid="1P", points=">=24HL").model_copy(update={"id": 2}),
        ]
        hand = make_deal().hands[Direction.WEST]
        with patch.object(BidRule, "get_rules", return_value=rules):
            self.assertEqual(BidEngine().interpret_bid(hand, 0, "1P")._rule_id, 2)
            self.assertEqual(BidEngine().interpret_bid(hand, 0, "3P")._rule_id, 0)

    def test_robot_passes_on_engine_error_or_illegal_bid(self):
        hand = make_deal().hands[Direction.WEST]
        for failure in ({"side_effect": ValueError}, {"return_value": None}):
            engine = BidEngine()
            with (
                patch.object(engine, "_get_next_bid", **failure),
                self.assertLogs("bidding") if "side_effect" in failure else self.subTest(),
            ):
                self.assertEqual(engine.provide_legal_bid(hand, 0).raw_bid, PASS)


class TestPlayWindow(QtTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # CSV files are generated from Excel and are not in git.
        ExcelToCsv().convert_rules(BidRule.model_fields.keys())
        ExcelToCsv().convert_senses(BidSense.model_fields.keys())
        BidRule.clear_cache()
        BidSense.clear_cache()

    def setUp(self):
        self.window = PlayWindow(robot_delay_ms=0)
        self.window.show()
        self.addCleanup(self.window.close)

    def _click(self, raw_bid: str):
        view = self.window.centralWidget()
        button = self.window.scene.bidding_box.buttons[raw_bid]
        point: QPoint = view.mapFromScene(button.sceneBoundingRect().center())
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)

    def _wait_human_turn(self):
        chaining = self.window.chaining
        for _ in range(300):
            if chaining.completed() or chaining.current_player == Direction.SOUTH:
                return
            QTest.qWait(10)
        self.fail("Robots did not play")

    def test_click_lays_bid_then_robots_play(self):
        self.window.start_deal(make_deal())
        self._click("X")  # Illegal: ignored
        self.assertEqual(self.window.chaining.raw_bids, [])
        self._click("1SA")
        self.assertEqual(self.window.chaining.raw_bids, ["1SA"])
        self._click("2T")  # Not South's turn: ignored
        self.assertEqual(self.window.chaining.raw_bids, ["1SA"])
        self._wait_human_turn()
        rows = self.window.scene.bid_rows.values()
        self.assertEqual([len(row.items) for row in rows], [1, 1, 1, 1])

    def test_complete_random_deals(self):
        random.seed(3)
        for _ in range(8):
            self.window.start_deal()
            self._wait_human_turn()
            while not self.window.chaining.completed():
                legal = legal_bids(self.window.chaining.raw_bids)
                low = sorted(b for b in legal if b[0] in "12")[:3]
                self._click(random.choice([PASS, PASS, *low]))
                self._wait_human_turn()
            self.assertTrue(self.window.scene._message)
            self.assertFalse(self.window.scene.bidding_box.isVisible())

    def test_boards_follow_official_vulnerability(self):
        expected = "NONE NS EW ALL NS EW ALL NONE EW ALL NONE NS ALL NONE NS EW".split()
        for board, name in enumerate(expected, 1):
            deal = create_deal(board)
            vuln = Vulnerability[name]
            self.assertEqual(
                (deal.dealer.value, deal.ns_vulnerable, deal.ew_vulnerable),
                ((board - 1) % 4, vuln.ns_vuln(), vuln.ew_vuln()),
            )
