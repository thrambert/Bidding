from unittest.mock import patch

import pytest
from bridgebots.deal_enums import Direction
from PyQt6.QtWidgets import QApplication

from bidding.bids.bid_senses import BidSense
from bidding.bids.bids import PASS, Bid
from bidding.bids.coaching import Coaching, Position
from bidding.bids.training import Theme
from bidding.utils import Asset
from bidding.views.play_windows import PlayWindow

COACHING = Coaching(theme=Theme.OPEN_1SA, position=Position.RESPONDER)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    Asset.set_project_root()
    window = PlayWindow()
    window.start_session(COACHING)
    yield window
    window._robot_timer.stop()


def _play(window, mistake: bool = False, bids_count: int | None = None):
    """
    Plays current deal, until given number of bids. A mistake is made on first human bid: the
    bid of the robot is given a sense id, else any bid would be accepted.
    """
    chaining = window.chaining
    while not chaining.completed() and len(chaining.raw_bids) != bids_count:
        if chaining.current_player == Direction.SOUTH:
            best = chaining.best_human_bid()
            raw_bid = best.raw_bid
            if mistake:
                raw_bid = "7SA" if best.raw_bid == PASS else PASS
                best = best.model_copy(update={"id": 4})
                mistake = False
            with patch.object(chaining, "best_human_bid", return_value=best):
                window.scene.bid_chosen.emit(Bid(raw_bid))
        else:
            window._play_robot_bid()
            window._robot_timer.stop()  # Else it would bid for South


def _texts(window) -> list[str]:
    return window.scene.history.result_texts


def test_no_deal_played(window):
    assert _texts(window) == ["Donnes jouées : 0", "Taux de réussite : –"]


def test_rate_is_the_average_of_played_deals(window):
    results = [(False, 1, 100), (True, 2, 50), (False, 3, 67), (True, 4, 50)]
    for mistake, count, rate in results:
        _play(window, mistake)
        assert _texts(window) == [f"Donnes jouées : {count}", f"Taux de réussite : {rate} %"]
        window.start_deal()
        assert _texts(window)[0] == f"Donnes jouées : {count}"  # Kept, and counted once


def test_unfinished_deal_is_not_counted(window):
    _play(window, mistake=True, bids_count=3)
    window.start_deal()
    assert _texts(window) == ["Donnes jouées : 0", "Taux de réussite : –"]
    _play(window)  # Mistake of the previous deal is forgotten
    assert _texts(window) == ["Donnes jouées : 1", "Taux de réussite : 100 %"]


def test_mistake_on_last_bid_is_counted(window):
    window.start_session(Coaching(theme=Theme.TAKEOUT_DOUBLE))
    for raw_bid in ("1C", PASS, PASS):  # By West, North and East
        window.chaining.play_human_bid(raw_bid)
    best = BidSense(id=1019, raw_bid="X")
    with patch.object(window.chaining, "best_human_bid", return_value=best):
        window.scene.bid_chosen.emit(Bid(PASS))
    assert window.chaining.completed()
    assert window.scene.history.advice == (Bid(PASS), best)
    assert _texts(window) == ["Donnes jouées : 1", "Taux de réussite : 0 %"]
    assert window.scene._message == "Contrat : 1♥ par Ouest"


def test_results_are_cleared_by_a_new_session(window):
    _play(window)
    window.start_session(COACHING)
    assert _texts(window) == ["Donnes jouées : 0", "Taux de réussite : –"]


def test_no_results_for_free_bidding(window):
    window.start_session()
    _play(window)
    assert _texts(window) == []


def test_results_are_between_theme_and_sense_id(window):
    history = window.scene.history
    rects = history.result_rects()
    assert len(rects) == 2
    assert rects[0].top() == history.theme_rect().bottom()
    assert rects[1].top() == rects[0].bottom()
    assert rects[1].bottom() < history.sense_id_rect().top()
