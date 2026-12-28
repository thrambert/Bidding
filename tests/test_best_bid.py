from unittest.mock import patch

import pytest
from bridgebots.deal_enums import Direction
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bids import PASS, Bid
from bidding.bids.coaching import Coaching
from bidding.bids.hands import MetaSuit
from bidding.bids.sequences import BidChaining
from bidding.bids.training import Theme
from bidding.deals.deal_engines import DealMaker, Vulnerability
from bidding.utils import Asset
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


def _click_popup(window, rect):
    view, popup = window.centralWidget(), window.scene.best_bid_popup
    point = view.mapFromScene(popup.mapToScene(rect.center()))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)


def test_same_bid_shows_no_popup(window):
    window.scene.bid_chosen.emit(Bid("1SA"))
    assert not window.scene.best_bid_popup.isVisible()
    assert window._robot_timer.isActive()


@pytest.mark.parametrize("raw_bid", ["1C", PASS])
def test_different_bid_shows_best_one_and_robots_wait(window, raw_bid):
    expected = window.chaining.preview_human_bid("1SA")
    window.scene.bid_chosen.emit(Bid(raw_bid))
    popup = window.scene.best_bid_popup
    assert popup.isVisible()
    assert popup.bid.raw == "1SA"
    assert (popup.BEFORE_CARD, popup.TITLE) == ("Meilleure enchère : ", "")
    sentences, points, sense = window._description_texts(expected)
    assert popup.texts[0].lower() == sentences[MetaSuit.SPADES].lower()
    assert popup.texts[4:] == [points, sense]
    QTest.qWait(50)
    assert window.chaining.raw_bids == [raw_bid]  # Bid is kept, and robots wait


@pytest.mark.parametrize("rect_name", ["announce_rect", "close_rect"])
def test_closing_popup_resumes_bidding(window, rect_name):
    window.scene.bid_chosen.emit(Bid("1C"))
    popup = window.scene.best_bid_popup
    _click_popup(window, getattr(popup, rect_name)())
    assert not popup.isVisible()
    QTest.qWait(100)
    assert window.chaining.raw_bids[0] == "1C"
    assert len(window.chaining.raw_bids) == 4


def test_popup_stays_on_mat(window):
    window.scene.bid_chosen.emit(Bid("1C"))
    rect = window.scene.best_bid_popup.sceneBoundingRect()
    assert rect.top() >= 0 and rect.left() >= 0 and rect.right() <= window.scene.MAT_WIDTH
    assert rect.bottom() <= window.scene.fan.sceneBoundingRect().top()


def test_new_deal_closes_popup(window):
    window.scene.bid_chosen.emit(Bid("1C"))
    window.scene.new_deal_button.clicked.emit()
    assert not window.scene.best_bid_popup.isVisible()
    assert window.chaining.raw_bids == []


def test_no_popup_for_free_bidding(window):
    window.start_session()
    window.start_deal(_deal())
    window.scene.bid_chosen.emit(Bid("1C"))
    assert not window.scene.best_bid_popup.isVisible()
    assert window._robot_timer.isActive()


def test_best_bid_does_not_change_bidding():
    Asset.set_project_root()
    chaining = BidChaining(_deal())
    assert chaining.best_human_bid()[0].raw_bid == "1SA"
    assert chaining.raw_bids == []
    assert chaining.cards_distribution(Direction.SOUTH) is None
    assert chaining.play_robot_bid().raw_bid == "1SA"


def test_no_advice_when_engine_fails():
    Asset.set_project_root()
    chaining = BidChaining(_deal())
    with patch.object(BidEngine, "_get_next_bid", side_effect=ValueError):
        assert chaining.best_human_bid() is None
