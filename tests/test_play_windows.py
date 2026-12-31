import random
import unittest
from copy import deepcopy
from unittest.mock import patch

from bridgebots.deal import PlayerHand
from bridgebots.deal_enums import Direction, Suit
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QFontMetricsF
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bid_rules import BidRule
from bidding.bids.bid_senses import BidSense, _senses_by_id
from bidding.bids.biddings import legal_bids
from bidding.bids.bids import PASS, Bid
from bidding.bids.files import ExcelToCsv
from bidding.bids.hands import MetaSuit
from bidding.bids.points import PointZone
from bidding.bids.sequences import BidChaining
from bidding.deals.deal_engines import DealMaker, Vulnerability
from bidding.utils import Asset, MyDataException
from bidding.views.bid_items import (
    BID_BACKGROUNDS,
    BidButtonItem,
    BidCardItem,
    BiddingBoxItem,
    BidRowItem,
    _font,
    card_colors,
    length_sentence,
    points_sentence,
    sense_sentence,
    symbol_font,
)
from bidding.views.card_items import HandFanItem
from bidding.views.card_pixmaps import CardPixmaps
from bidding.views.mat_views import MatScene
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


class TestBidCards(QtTestCase):
    def test_cards_are_square(self):
        for raw_bid in ("1T", "3SA", PASS, "X", "XX"):
            with self.subTest(raw_bid=raw_bid):
                rect = BidCardItem(Bid(raw_bid))._rect
                self.assertEqual((rect.width(), rect.height()), (50, 50))

    def test_suit_symbols_are_as_high_as_levels(self):
        for size in (18, 21):
            level_height = QFontMetricsF(_font(size)).tightBoundingRect("7").height()
            for symbol in "♠♥♦♣":
                with self.subTest(size=size, symbol=symbol):
                    font = symbol_font(size, "7", symbol)
                    height = QFontMetricsF(font).tightBoundingRect(symbol).height()
                    self.assertAlmostEqual(height, level_height, delta=1.5)
                    self.assertLess(font.pixelSize(), size)

    def test_pass_button_of_bidding_box_is_a_rectangle(self):
        button = BiddingBoxItem().buttons[PASS]
        self.assertGreater(button._rect.width(), 2 * button._rect.height())

    def test_background_depends_on_suit(self):
        backgrounds = {
            raw: BidCardItem(Bid(raw))._colors()[0] for raw in ("1SA", "1P", "1C", "1K", "1T")
        }
        self.assertEqual(len(set(backgrounds.values())), 5)
        self.assertEqual(backgrounds["1SA"], BID_BACKGROUNDS[MetaSuit.NO_TRUMP])
        button = BidButtonItem(Bid("1SA"), 62, 31)
        self.assertEqual(button._colors(), BidCardItem(Bid("1SA"))._colors())

    def test_pass_text_is_upper_case(self):
        self.assertEqual(BidCardItem(Bid(PASS))._text(), "PASSE")
        self.assertEqual(BidButtonItem(Bid(PASS), 62, 31)._text(), "PASSE")
        self.assertEqual(BidCardItem(Bid("2SA"))._text(), "2SA")


class TestLengthSentence(unittest.TestCase):
    def test_sentences(self):
        cases = {
            (0, 13): "longueur indéterminée",
            (5, 13): "au moins 5 cartes",
            (1, 13): "au moins 1 carte",
            (0, 1): "au plus 1 carte",
            (0, 3): "au plus 3 cartes",
            (2, 4): "de 2 à 4 cartes",
            (4, 4): "4 cartes",
            (1, 1): "singleton",
            (0, 0): "chicane",
        }
        for spread, sentence in cases.items():
            self.assertEqual(length_sentence(*spread), sentence, spread)


class TestPointsSentence(unittest.TestCase):
    def test_sentences(self):
        cases = {
            "": "Points : inconnus",
            ">=12H": "Points : au moins 12H",
            "<=11HL": "Points : au plus 11HL",
            "15H": "Points : 15H",
            "12H-23HL": "Points : de 12H à 23HL",
            "15-17H": "Points : de 15H à 17H",
        }
        for zone, sentence in cases.items():
            self.assertEqual(points_sentence(PointZone(zone)), sentence, zone)


class TestSenseSentence(unittest.TestCase):
    def test_sentences(self):
        def sense(**fields):
            return BidSense(id=1, raw_bid="2T", **fields)

        cases = [
            (sense(), "Enchère naturelle"),
            (sense(artificial=True), "Enchère artificielle"),
            (sense(artificial=True, convention="Stayman"), "Convention Stayman"),
            (sense(convention="Texas"), "Enchère naturelle. Convention Texas"),
            (
                sense(artificial=True, comment="dénie un fit", forcing="forcing"),
                "Enchère artificielle\ndénie un fit\nForcing pour un tour",
            ),
            (sense(forcing="manche"), "Enchère naturelle\nForcing de manche"),
        ]
        for bid_sense, sentence in cases:
            self.assertEqual(sense_sentence(bid_sense), sentence)


class TestHazeRank(unittest.TestCase):
    def test_rank_from_opener(self):
        chaining = BidChaining(make_deal(Direction.WEST))
        self.assertIsNone(chaining.haze_rank(Direction.NORTH))
        chaining.raw_bids = [PASS, "1C"]  # West passes, North opens
        self.assertEqual(chaining.haze_rank(Direction.NORTH), 1)
        self.assertEqual(chaining.haze_rank(Direction.EAST), 2)
        self.assertEqual(chaining.haze_rank(Direction.SOUTH), 3)
        self.assertEqual(chaining.haze_rank(Direction.WEST), 4)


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

    def test_rule_with_function_bid_is_found_for_a_compatible_bid(self):
        rules = [
            make_rule(function_bid="long_suit", arg_bid="1CL1", suit1="mineure", points=">=30H"),
            make_rule(
                function_bid="long_suit", arg_bid="1CL1", suit1="Majeure", points=">=30H"
            ).model_copy(update={"id": 2}),
            make_rule(function_bid="best_bi_suit", arg_bid="2CT", points=">=30H").model_copy(
                update={"id": 3}
            ),
        ]
        hand = make_deal().hands[Direction.WEST]
        expected = {"1C": 2, "1P": 2, "1K": 1, "2T": 3, "2C": 3, "2P": 0, "1SA": 0}
        with patch.object(BidRule, "get_rules", return_value=rules):
            for raw_bid, rule_id in expected.items():
                sense = BidEngine().interpret_bid(hand, 0, raw_bid)
                self.assertEqual(sense._rule_id, rule_id, raw_bid)
                self.assertEqual(sense.raw_bid, raw_bid)

    def test_support_rule_is_found_only_for_partner_suit(self):
        engine = BidEngine()
        with patch.object(BidRule, "get_rules", return_value=[]):
            for raw_bid in ("1C", PASS):  # North opens, East passes
                engine.interpret_bid(make_deal().hands[Direction.NORTH], 0, raw_bid)
        rule = make_rule(function_bid="support", arg_bid="2", points=">=30H")
        hand = make_deal().hands[Direction.SOUTH]
        with patch.object(BidRule, "get_rules", return_value=[rule]):
            self.assertEqual(deepcopy(engine).interpret_bid(hand, 0, "2C")._rule_id, 1)
            self.assertEqual(deepcopy(engine).interpret_bid(hand, 0, "2P")._rule_id, 0)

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
        """Clicks once on a button of the bidding box: it selects the bid."""
        button = self.window.scene.bidding_box.buttons[raw_bid]
        self._click_at(button.sceneBoundingRect().center())

    def _click_at(self, scene_point):
        view = self.window.centralWidget()
        point: QPoint = view.mapFromScene(scene_point)
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)

    def _bid(self, raw_bid: str):
        """Clicks twice on a button of the bidding box: the bid is played."""
        self._click(raw_bid)
        self._click(raw_bid)

    def _wait_human_turn(self):
        chaining = self.window.chaining
        for _ in range(300):
            if chaining.completed() or chaining.current_player == Direction.SOUTH:
                return
            QTest.qWait(10)
        self.fail("Robots did not play")

    def test_click_lays_bid_then_robots_play(self):
        self.window.start_deal(make_deal())
        self._bid("X")  # Illegal: ignored
        self.assertEqual(self.window.chaining.raw_bids, [])
        self._bid("1SA")
        self.assertEqual(self.window.chaining.raw_bids, ["1SA"])
        self._bid("2T")  # Not South's turn: ignored
        self.assertEqual(self.window.chaining.raw_bids, ["1SA"])
        self._wait_human_turn()
        rows = self.window.scene.bid_rows.values()
        self.assertEqual([len(row.items) for row in rows], [1, 1, 1, 1])

    def test_first_click_selects_bid_and_shows_its_meaning(self):
        self.window.start_deal(make_deal())
        scene = self.window.scene
        self._click("1C")
        self.assertEqual(self.window.chaining.raw_bids, [])  # Not played
        self.assertTrue(scene.bidding_box.buttons["1C"].selected)
        self.assertTrue(scene.popup.isVisible())
        self.assertEqual(scene.popup.bid.raw, "1C")
        self.assertEqual(scene.popup.texts[1], "Au moins 5 cartes")  # Hearts
        self.assertEqual(scene.popup.texts[4], "Points : de 12H à 23HL")
        self.assertTrue(scene.popup.texts[5].startswith("Enchère naturelle"))
        self.assertEqual(scene.popup.announce_text(), "Annoncer 1♥")
        button = scene.bidding_box.buttons["1C"].sceneBoundingRect()
        popup = scene.popup.sceneBoundingRect()
        self.assertGreaterEqual(popup.top(), button.bottom())
        self.assertAlmostEqual(popup.center().x(), button.center().x())
        self.assertLessEqual(popup.bottom(), scene.HEIGHT)

    def test_popup_shows_two_suit_lengths_per_row(self):
        self.window.start_deal(make_deal())
        self._click("1C")
        popup = self.window.scene.popup
        spades, hearts, diamonds, clubs = popup.suit_rects()
        self.assertEqual(spades.top(), hearts.top())
        self.assertEqual(diamonds.top(), clubs.top())
        self.assertEqual(spades.bottom(), diamonds.top())
        self.assertLess(spades.right(), hearts.left() + 1)
        self.assertEqual(len(popup.band_rects()), 6)  # Title, 2 suit rows, points, sense, footer

    def test_click_on_another_bid_selects_it(self):
        self.window.start_deal(make_deal())
        scene = self.window.scene
        self._click("1C")
        self._click("1SA")
        self.assertEqual(self.window.chaining.raw_bids, [])
        self.assertFalse(scene.bidding_box.buttons["1C"].selected)
        self.assertTrue(scene.bidding_box.buttons["1SA"].selected)
        self.assertEqual(scene.popup.bid.raw, "1SA")

    def test_second_click_plays_bid(self):
        self.window.start_deal(make_deal())
        self._bid("1C")
        self.assertEqual(self.window.chaining.raw_bids[0], "1C")
        self.assertFalse(self.window.scene.popup.isVisible())
        self.assertIsNone(self.window.scene.bidding_box.selected)

    def test_announce_button_plays_bid(self):
        self.window.start_deal(make_deal())
        popup = self.window.scene.popup
        self._click("1C")
        self._click_at(popup.mapToScene(popup.announce_rect().center()))
        self.assertEqual(self.window.chaining.raw_bids[0], "1C")
        self.assertFalse(popup.isVisible())

    def test_cross_closes_popup(self):
        self.window.start_deal(make_deal())
        popup = self.window.scene.popup
        self._click("1C")
        self._click_at(popup.mapToScene(popup.close_rect().center()))
        self.assertFalse(popup.isVisible())
        self.assertIsNone(self.window.scene.bidding_box.selected)
        self.assertEqual(self.window.chaining.raw_bids, [])
        self._click("1C")  # Selected again, not played
        self.assertTrue(popup.isVisible())
        self.assertEqual(self.window.chaining.raw_bids, [])

    def test_preview_does_not_play_bid(self):
        chaining = BidChaining(make_deal())
        sense, distribution, zone = chaining.preview_human_bid("1C")
        self.assertEqual(sense.raw_bid, "1C")
        self.assertEqual(distribution[MetaSuit.HEARTS], (5, 13))
        self.assertEqual(chaining.raw_bids, [])
        self.assertIsNone(chaining.cards_distribution(Direction.SOUTH))
        played = chaining.play_human_bid("1C")
        self.assertEqual(played.id, sense.id)
        self.assertEqual(chaining.cards_distribution(Direction.SOUTH), distribution)

    def test_bidding_box_has_one_column_per_suit(self):
        buttons = self.window.scene.bidding_box.buttons
        columns = [{buttons[f"{n}{s}"].x() for n in range(1, 8)} for s in "SA P C K T".split()]
        self.assertTrue(all(len(column) == 1 for column in columns))
        positions = [column.pop() for column in columns]
        self.assertEqual(positions, sorted(set(positions)))

    def test_bidding_box_does_not_cover_bids(self):
        scene = self.window.scene
        for direction in Direction:
            for _ in range(8):
                scene.add_bid(direction, Bid("1SA"), animated=False)
            for item in scene.bid_rows[direction].items:
                self.assertFalse(item.collidesWithItem(scene.bidding_box))

    def test_history_starts_in_dealer_column(self):
        self.window.start_deal(make_deal(Direction.NORTH))
        self._wait_human_turn()
        history = self.window.scene.history
        self.assertEqual([b.raw for b in history.bids], self.window.chaining.raw_bids)
        self.assertEqual(history.cell(0), (0, 2))
        self.assertEqual(history.cell(2), (1, 0))  # South bids on second row
        self.window.start_deal(make_deal(Direction.WEST))
        self.assertEqual(history.bids, [])
        self.assertEqual(history.cell(0), (0, 1))

    def test_history_headers_show_vulnerability(self):
        history = self.window.scene.history
        cases = {
            Vulnerability.NONE: set(),
            Vulnerability.NS: {Direction.NORTH, Direction.SOUTH},
            Vulnerability.EW: {Direction.EAST, Direction.WEST},
            Vulnerability.ALL: set(Direction),
        }
        for vulnerability, vulnerable in cases.items():
            with self.subTest(vulnerability=vulnerability):
                deal = DealMaker(Direction.SOUTH, vulnerability).create_from_str(HANDS)
                self.window.start_deal(deal)
                for player in Direction:
                    expected = (
                        history.VULNERABLE_COLOR
                        if player in vulnerable
                        else history.NOT_VULNERABLE_COLOR
                    )
                    self.assertEqual(history.header_color(player), expected, player)

    def test_history_shows_small_bid_cards_in_cells(self):
        history = self._fill_history(["1T", PASS, "1C", "X"] + ["2P", PASS] * 20)
        for index in (0, 1, len(history.bids) - 4):
            cell, card = history.cell_rect(index), history.card_rect(index)
            self.assertEqual(card.width(), card.height())  # Square
            self.assertLess(card.width(), cell.width())
            column = history._column_rect(history.cell(index)[1])
            self.assertTrue(column.translated(0, history._columns_top()).contains(card))

    def test_history_cards_overlap_without_hiding_text(self):
        history = self._fill_history(["1T", PASS, "1C", "X", "2P", PASS, "3SA", PASS] * 4)
        self.assertEqual(history.cell(28), (7, 0))  # 8 rows fit with the default row height
        self.assertEqual(history._row_height(), history.ROW_HEIGHT)
        upper, lower = history.card_rect(0), history.card_rect(4)  # South, rows 1 and 2
        self.assertTrue(upper.intersects(lower))  # Overlap
        self.assertLessEqual(history.text_rect(0).bottom(), lower.top())  # Text not hidden
        self.assertEqual(card_colors(Bid("1C")), BidCardItem(Bid("1C"))._colors())
        self.window.centralWidget().grab()  # Painting long biddings must not fail

    def test_history_hides_final_passes(self):
        history = self.window.scene.history
        history.set_dealer(Direction.SOUTH)
        for raw_bid in ["1T", PASS, PASS]:
            history.add_bid(Bid(raw_bid))
        self.assertEqual(len(history.visible_bids()), 3)
        history.add_bid(Bid(PASS))
        self.assertEqual([b.raw for b in history.visible_bids()], ["1T"])
        history.set_dealer(Direction.SOUTH)
        for _ in range(4):
            history.add_bid(Bid(PASS))
        self.assertEqual([b.raw for b in history.visible_bids()], [PASS])

    def test_long_bidding_stays_in_history_columns(self):
        history = self.window.scene.history
        history.set_dealer(Direction.WEST)
        for _ in range(40):
            history.add_bid(Bid("1T"))
        last_card = history.card_rect(len(history.bids) - 1)
        self.assertLessEqual(last_card.bottom(), history._columns_top() + history.COLUMN_HEIGHT)

    def test_mat_is_square_and_history_columns_centered(self):
        self.assertEqual(MatScene.MAT_WIDTH, MatScene.HEIGHT)
        history = self.window.scene.history
        first, last = history._column_rect(0), history._column_rect(3)
        self.assertAlmostEqual(first.left(), history.WIDTH - last.right())

    def test_hand_fan_stays_on_mat(self):
        self.window.start_deal(make_deal())
        fan = self.window.scene.fan.sceneBoundingRect()
        self.assertGreaterEqual(fan.left(), 0)
        self.assertLessEqual(fan.right(), MatScene.MAT_WIDTH)

    def _fill_history(self, raw_bids, dealer=Direction.SOUTH):
        history = self.window.scene.history
        history.set_dealer(dealer)
        for raw_bid in raw_bids:
            history.add_bid(Bid(raw_bid))
        return history

    def test_north_last_bid_is_selected_by_default(self):
        history = self._fill_history([])
        self.assertIsNone(history.selected_bid())
        history = self._fill_history(["1T", PASS, "1C", "1P", "2C", PASS, "4C"])
        self.assertEqual(history.selected_player, Direction.NORTH)
        self.assertEqual(history.selected_bid().raw, "4C")

    def test_click_on_last_bid_of_mat_selects_it(self):
        scene = self.window.scene
        scene.history.set_dealer(Direction.SOUTH)
        order = [Direction.SOUTH, Direction.WEST, Direction.NORTH, Direction.EAST]
        for index, raw_bid in enumerate(["1T", PASS, "1C", "1P", "2C", PASS]):
            scene.add_bid(order[index % 4], Bid(raw_bid), animated=False)
        view = self.window.centralWidget()

        def click(direction, position):
            card = scene.bid_rows[direction].items[position]
            visible = card.mapRectToScene(0, 0, BidCardItem.WIDTH, 20)
            point = view.mapFromScene(visible.center())
            QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)

        click(Direction.EAST, -1)
        self.assertEqual(scene.history.selected_player, Direction.EAST)
        self.assertEqual(scene.history.selected_bid().raw, "1P")
        click(Direction.SOUTH, 0)  # Not South's last bid: ignored
        self.assertEqual(scene.history.selected_player, Direction.EAST)
        click(Direction.SOUTH, -1)
        self.assertEqual(scene.history.selected_bid().raw, "2C")
        click(Direction.WEST, -1)  # Pass: not clickable
        self.assertEqual(scene.history.selected_player, Direction.SOUTH)

    def test_click_in_history_selects_nothing(self):
        history = self._fill_history(["1T", PASS, "1C", "1P"])
        view = self.window.centralWidget()
        point = view.mapFromScene(history.mapToScene(history.cell_rect(3).center()))
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.assertEqual(history.selected_player, Direction.NORTH)
        history.select_player(Direction.EAST)
        history.set_dealer(Direction.SOUTH)
        self.assertEqual(history.selected_player, Direction.NORTH)

    def test_bands_are_hidden_without_bid_to_describe(self):
        history = self._fill_history([])
        self.assertFalse(history.bands_visible())
        history.add_bid(Bid("1T"))  # South
        history.add_bid(Bid(PASS))  # West
        self.assertFalse(history.bands_visible())  # North has not bid yet
        history.add_bid(Bid(PASS))  # North passes: nothing to describe
        self.assertFalse(history.bands_visible())
        history.select_player(Direction.SOUTH)
        self.assertTrue(history.bands_visible())

    def test_north_bid_clears_bands_and_selects_north(self):
        history = self._fill_history(["1T", PASS, "1C", "1P"])
        history.select_player(Direction.EAST)
        history.set_band_texts(["a", "b"])
        history.add_bid(Bid("2T"))  # South
        self.assertEqual(history.selected_player, Direction.EAST)
        self.assertEqual(history.band_texts[:2], ["a", "b"])
        history.add_bid(Bid(PASS))  # West
        history.add_bid(Bid("3C"))  # North
        self.assertEqual(history.selected_player, Direction.NORTH)
        self.assertEqual(history.band_texts, [""] * 6)
        self.assertEqual(history.selected_bid().raw, "3C")
        for raw_bid in ("4T", "4C", PASS):  # East, South, West
            history.add_bid(Bid(raw_bid))
        history.select_player(Direction.EAST)
        history.add_bid(Bid(PASS))  # North passes: nothing shown
        self.assertEqual(history.selected_player, Direction.NORTH)
        self.assertIsNone(history.selected_bid())
        history.add_bid(Bid(PASS))  # East: bidding ends, North's pass is hidden
        self.assertEqual(len(history.visible_bids()), len(history.bids) - 3)
        self.assertIsNone(history.selected_bid())
        history.select_player(Direction.SOUTH)
        self.assertEqual(history.selected_bid().raw, "4C")

    def test_suit_bands_show_lengths_of_selected_player(self):
        self.window.start_deal(make_deal())
        self._bid("1C")
        self._wait_human_turn()
        history = self.window.scene.history
        chaining = self.window.chaining
        history.select_player(Direction.SOUTH)
        lengths = chaining.cards_distribution(Direction.SOUTH)
        self.assertEqual(lengths[MetaSuit.HEARTS], (5, 13))  # South's 1C promises 5 hearts
        self.assertEqual(history.band_suits[:4], list(history.SUIT_BANDS))
        expected = [length_sentence(*lengths[suit]) for suit in history.SUIT_BANDS]
        expected = [sentence[0].upper() + sentence[1:] for sentence in expected]
        self.assertEqual(history.band_texts[:4], expected)
        self.assertEqual(history.band_texts[1], "Au moins 5 cartes")
        self.assertEqual(history.band_texts[4], "Points : de 12H à 23HL")  # Rule 16
        sense = chaining.last_sense(Direction.SOUTH)
        self.assertEqual(sense.raw_bid, "1C")
        self.assertEqual(history.band_texts[5], sense_sentence(sense))
        self.assertTrue(history.band_texts[5].startswith("Enchère naturelle"))
        self.assertEqual(history.sense_id, sense.id)
        self.assertEqual(history.sense_id_text(), f"Sense id : {sense.id}")
        rect = history.sense_id_rect()
        self.assertEqual(rect.bottom(), history.boundingRect().bottom())
        self.assertGreater(rect.top(), history.band_rects()[-1].bottom())
        history.set_dealer(Direction.SOUTH)  # As a bid of North, clears the sense id
        self.assertIsNone(history.sense_id)
        self.assertEqual(history.sense_id_text(), "")

    def test_comments_are_loaded_from_excel(self):
        comments = {sense.comment for sense in _senses_by_id().values()}
        self.assertIn("dénie un fit", comments)  # Spaces are kept

    def test_suit_bands_are_empty_without_selected_bid(self):
        history = self._fill_history([])
        history.set_suit_bands({})
        history.set_points_band("")
        self.assertEqual(history.band_texts, [""] * 6)
        self.assertEqual(history.band_suits, [None] * 6)

    def test_bands_are_below_columns_and_last_one_grows(self):
        history = self._fill_history([])
        rects = history.band_rects()
        self.assertEqual(len(rects), 7)
        self.assertGreater(rects[0].top(), history.cell_rect(0).top() + history.COLUMN_HEIGHT)
        self.assertEqual(rects[0].height(), history.FIRST_BAND_HEIGHT)
        self.assertGreater(history.FIRST_BAND_HEIGHT, history.BAND_HEIGHT)
        self.assertEqual({r.height() for r in rects[1:]}, {history.BAND_HEIGHT})
        for rect in rects:
            self.assertAlmostEqual(rect.center().x(), history.WIDTH / 2)
            self.assertAlmostEqual(rect.width(), 1.3 * history._columns_width())
            self.assertAlmostEqual(rect.left(), history.BANDS_TOP_GAP)  # Same space on sides
            self.assertAlmostEqual(history.WIDTH - rect.right(), history.BANDS_TOP_GAP)
        for upper, lower in zip(rects, rects[1:], strict=False):
            self.assertEqual(upper.bottom(), lower.top())  # No gap between bands
        colors = [history.band_color(band) for band in range(2, 8)]
        dark = history.DARK_BAND_COLOR
        self.assertEqual(colors, [dark, "black", dark, "black", dark, dark])
        history.set_band_texts(["a"] * 5 + ["Un texte assez long pour tenir sur plusieurs lignes"])
        rects = history.band_rects()
        self.assertEqual({r.height() for r in rects[1:6]}, {history.BAND_HEIGHT})
        self.assertGreater(rects[6].height(), history.BAND_HEIGHT)
        self.assertLessEqual(rects[6].bottom(), history.boundingRect().bottom())

    def test_east_and_west_bids_are_laid_from_top_to_bottom(self):
        scene = self.window.scene
        for direction in Direction:
            for _ in range(12):
                scene.add_bid(direction, Bid("1SA"), animated=False)
            items = scene.bid_rows[direction].items
            xs = [item.scenePos().x() for item in items]
            ys = [item.scenePos().y() for item in items]
            vertical = direction in (Direction.EAST, Direction.WEST)
            self.assertEqual(len(set(xs)) == 1, vertical, direction)
            self.assertEqual(len(set(ys)) == 1, not vertical, direction)
            if vertical:
                self.assertEqual(ys, sorted(ys))
                bottom = items[-1].sceneBoundingRect().bottom()
                self.assertLess(bottom, scene.fan.sceneBoundingRect().top() if scene.fan else 620)

    def test_history_is_right_of_mat(self):
        scene = self.window.scene
        self.assertGreaterEqual(scene.history.sceneBoundingRect().left(), MatScene.MAT_WIDTH)
        self.assertLessEqual(scene.history.sceneBoundingRect().right(), MatScene.WIDTH)

    def test_no_green_around_history(self):
        view = self.window.centralWidget()
        for width, height in ((1700, 900), (1300, 1100)):
            self.window.resize(width, height)
            QTest.qWait(20)
            image = view.viewport().grab().toImage()
            # Image is in physical pixels: 2 per logical pixel on a Retina screen.
            left = round(
                (view.mapFromScene(MatScene.MAT_WIDTH, 0).x() + 2) * image.devicePixelRatio()
            )
            for x in (left, image.width() - 1):
                for y in (0, image.height() - 1):
                    self.assertEqual(image.pixelColor(x, y).name(), "#000000", (width, x, y))

    def test_complete_random_deals(self):
        random.seed(3)
        for _ in range(8):
            self.window.start_deal()
            self._wait_human_turn()
            while not self.window.chaining.completed():
                legal = legal_bids(self.window.chaining.raw_bids)
                low = sorted(b for b in legal if b[0] in "12")[:3]
                self._bid(random.choice([PASS, PASS, *low]))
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
