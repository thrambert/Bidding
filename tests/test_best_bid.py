from unittest.mock import patch

import pytest
from bridgebots.deal_enums import Direction
from PyQt6.QtGui import QFontMetricsF
from PyQt6.QtWidgets import QApplication

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bid_senses import BidSense, _senses_by_id
from bidding.bids.bids import PASS, Bid
from bidding.bids.coaching import Coaching
from bidding.bids.sequences import BidChaining
from bidding.bids.training import Theme
from bidding.deals.deal_engines import DealMaker, Vulnerability
from bidding.utils import Asset
from bidding.views.bid_items import _font, reference_sentence
from bidding.views.play_windows import PlayWindow

# North, East, South, West. South opens 1SA.
HANDS = ["KQ32-A54-K432-32", "JT98-KQ2-Q98-KJ4", "A54-JT98-AJT-AQ5", "76-763-765-T9876"]


def _deal():
    return DealMaker(Direction.SOUTH, Vulnerability.NONE).create_from_str(HANDS)


@pytest.fixture
def window():
    app = QApplication.instance() or QApplication([])  # noqa: F841
    Asset.set_project_root()
    window = PlayWindow(robot_delay_ms=0)
    window.show()
    window.start_session(Coaching(theme=Theme.OPEN_1SA))
    window.start_deal(_deal())
    yield window
    window._robot_timer.stop()
    window.hide()


def _finish(window):
    """Robots bid, and South passes, until the end of the deal."""
    window._robot_timer.stop()
    while not window.chaining.completed():
        if window.chaining.current_player == Direction.SOUTH:
            window.scene.bid_chosen.emit(Bid(PASS))
        else:
            window._play_robot_bid()
        window._robot_timer.stop()


def _advice(window) -> tuple[str, str, int] | None:
    advice = window.scene.history.advice
    return advice and (advice[0].raw, advice[1].raw_bid, advice[1].id)


def test_mistake_does_not_stop_robots(window):
    window.scene.bid_chosen.emit(Bid("1C"))
    assert window._robot_timer.isActive()
    assert not window.scene.popup.isVisible()


@pytest.mark.parametrize("raw_bid", ["1C", PASS])
def test_advice_is_shown_when_bidding_is_completed(window, raw_bid):
    sense = window.chaining.preview_human_bid("1SA")[0]
    window.scene.bid_chosen.emit(Bid(raw_bid))
    assert _advice(window) is None
    _finish(window)
    assert _advice(window) == (raw_bid, "1SA", sense.id)
    assert not window.scene.history.congratulated
    assert window.scene.history.result_texts[1] == "Taux de réussite : 0 %"


def test_only_first_mistake_is_shown(window):
    bests = [BidSense(id=4, raw_bid="1SA"), BidSense(id=9, raw_bid="7SA")]
    with patch.object(BidChaining, "best_human_bid", side_effect=bests + [None] * 9) as best:
        window.scene.bid_chosen.emit(Bid("1C"))
        window._robot_timer.stop()
        for raw_bid in (PASS, "2C", PASS):
            window.chaining.play_human_bid(raw_bid)
        window.scene.bid_chosen.emit(Bid("4C"))
        _finish(window)
    assert best.call_count >= 2
    assert _advice(window) == ("1C", "1SA", 4)


def test_later_mistake_is_shown(window):
    window.scene.bid_chosen.emit(Bid("1SA"))
    window._robot_timer.stop()
    for raw_bid in (PASS, "2T", PASS):  # Stayman
        window.chaining.play_human_bid(raw_bid)
    best = window.chaining.best_human_bid()
    assert best.raw_bid != PASS
    _finish(window)
    assert _advice(window) == (PASS, best.raw_bid, best.id)


def _bid_against(window, *bests: BidSense):
    """South opens 1C then bids 4C, while a robot would have made given bids."""
    with patch.object(BidChaining, "best_human_bid", side_effect=[*bests] + [None] * 9):
        window.scene.bid_chosen.emit(Bid("1C"))
        window._robot_timer.stop()
        for raw_bid in (PASS, "2C", PASS):
            window.chaining.play_human_bid(raw_bid)
        window.scene.bid_chosen.emit(Bid("4C"))
        _finish(window)


def test_any_bid_is_accepted_if_robot_one_has_no_sense_id(window):
    _bid_against(window, BidSense(id=0, raw_bid="1SA"), BidSense.passe())
    assert _advice(window) is None
    assert window.scene.history.congratulated
    assert window.scene.history.result_texts[1] == "Taux de réussite : 100 %"


def test_mistake_after_an_accepted_bid_is_shown(window):
    _bid_against(window, BidSense(id=0, raw_bid="1SA"), BidSense(id=9, raw_bid="3SA"))
    assert _advice(window) == ("4C", "3SA", 9)


def test_human_bid_without_sense_id_is_still_a_mistake(window):
    assert window.chaining.preview_human_bid("7SA")[0].id == 0
    window.scene.bid_chosen.emit(Bid("7SA"))  # Robot opens 1SA, which has a sense id
    _finish(window)
    assert _advice(window)[:2] == ("7SA", "1SA")


def test_congratulations_without_mistake(window):
    window._robot_timer.stop()
    while not window.chaining.completed():
        assert not window.scene.history.congratulated
        if window.chaining.current_player == Direction.SOUTH:
            window.scene.bid_chosen.emit(Bid(window.chaining.best_human_bid().raw_bid))
        else:
            window._play_robot_bid()
    assert _advice(window) is None
    assert window.scene.history.result_texts[1] == "Taux de réussite : 100 %"
    assert window.scene.history.congratulated
    window.centralWidget().grab()  # Painting must not fail
    window.start_deal()
    assert not window.scene.history.congratulated


def test_new_deal_clears_advice(window):
    window.scene.bid_chosen.emit(Bid("1C"))
    _finish(window)
    window.scene.new_deal_button.clicked.emit()
    assert _advice(window) is None
    assert window._first_mistake is None


def test_no_advice_for_free_bidding(window):
    window.start_session()
    window.start_deal(_deal())
    window.scene.bid_chosen.emit(Bid("1C"))
    _finish(window)
    assert _advice(window) is None
    assert not window.scene.history.congratulated


def test_reference_shows_sef_page_if_known():
    sense = BidSense(id=1019, raw_bid="X", sef_page=87)
    assert reference_sentence(sense) == "SEF 2024 page 87  (sense id 1019)"
    assert reference_sentence(BidSense(id=1019, raw_bid="X")) == "(sense id 1019)"


def test_advice_is_between_results_and_sense_id(window):
    window.scene.bid_chosen.emit(Bid("1C"))
    _finish(window)
    history = window.scene.history
    rects = history.advice_rects()
    assert rects[0].top() >= history.result_rects()[-1].bottom()
    assert rects[-1].bottom() <= history.sense_id_rect().top()
    metrics = QFontMetricsF(_font(history.BAND_FONT_SIZE))
    for text in (history.ADVICE_BEFORE + history.ADVICE_AFTER, history.ADVICE_BEST):
        assert metrics.horizontalAdvance(text) + history._card_side() < history.WIDTH
    metrics = QFontMetricsF(_font(history.RESULT_FONT_SIZE, bold=False))
    for sense in _senses_by_id().values():
        assert metrics.horizontalAdvance(reference_sentence(sense)) < history.WIDTH
    window.centralWidget().grab()  # Painting must not fail


def test_best_bid_does_not_change_bidding():
    Asset.set_project_root()
    chaining = BidChaining(_deal())
    assert chaining.best_human_bid().raw_bid == "1SA"
    assert chaining.raw_bids == []
    assert chaining.cards_distribution(Direction.SOUTH) is None
    assert chaining.play_robot_bid().raw_bid == "1SA"


def test_no_advice_when_engine_fails():
    Asset.set_project_root()
    chaining = BidChaining(_deal())
    with patch.object(BidEngine, "_get_next_bid", side_effect=ValueError):
        assert chaining.best_human_bid() is None
