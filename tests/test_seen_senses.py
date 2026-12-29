from unittest.mock import patch

import pytest
from bridgebots.deal_enums import Direction
from PyQt6.QtWidgets import QApplication

from bidding.bids.bid_senses import BidSense
from bidding.bids.bids import PASS
from bidding.bids.coaching import Coaching, Position
from bidding.bids.sequences import BidChaining
from bidding.bids.training import Theme
from bidding.utils import Asset
from bidding.views.play_windows import PlayWindow, create_deal

SOUTH = Direction.SOUTH
COACHING = Coaching(theme=Theme.OPEN_1_MAJ_FIT, position=Position.RESPONDER)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def project_root():
    Asset.set_project_root()


@pytest.fixture
def window(app):
    window = PlayWindow()
    window.start_session(COACHING)
    yield window
    window._robot_timer.stop()


def _set_human_senses(window, *sense_ids: int):
    senses = [BidSense(id=sense_id, raw_bid=PASS) for sense_id in sense_ids]
    window.chaining.bid_chain[SOUTH] = senses


def test_last_sense_id_ignores_zero():
    chaining = BidChaining(create_deal(1))
    assert chaining.last_sense_id(SOUTH) is None
    for ids, expected in [((0,), None), ((5,), 5), ((5, 201), 201), ((5, 201, 0), 201)]:
        chaining.bid_chain[SOUTH] = [BidSense(id=i, raw_bid=PASS) for i in ids]
        assert chaining.last_sense_id(SOUTH) == expected


@pytest.mark.parametrize("theme", list(Theme))
def test_created_deals_avoid_excluded_senses(theme):
    coaching = Coaching(theme=theme)
    excluded = {coaching.expected_sense_id(coaching.create_deal()) for _ in range(2)} - {None}
    for _ in range(5):
        deal = coaching.create_deal(excluded)
        assert deal is not None
        assert coaching.expected_sense_id(deal) not in excluded


def test_only_last_human_sense_is_compared():
    """Opening 1 in a major is in each deal of the theme: it does not exclude all of them."""
    opener = Coaching(theme=Theme.OPEN_1_MAJ_FIT, position=Position.OPENER)
    assert opener.create_deal({5}) is not None


def test_no_deal_when_all_senses_are_excluded():
    with patch.object(Coaching, "expected_sense_id", return_value=5):
        assert COACHING.create_deal({5}) is None
        assert COACHING.create_deal({6}) is not None


def test_senses_are_remembered_from_deal_to_deal(window):
    assert window.seen_sense_ids == set()
    for ids, expected in [((201, 0), {201}), ((0,), {201}), ((), {201}), ((5, 202), {201, 202})]:
        _set_human_senses(window, *ids)
        window.start_deal()
        assert window.seen_sense_ids == expected
        assert COACHING.expected_sense_id(window.chaining.deal) not in expected


def test_memory_is_cleared_by_a_new_session(window):
    _set_human_senses(window, 201)
    window.start_deal()
    _set_human_senses(window, 202)
    window.start_session(COACHING)
    assert window.seen_sense_ids == set()


def test_exhausted_theme_starts_again(window):
    _set_human_senses(window, 201)
    with patch.object(Coaching, "expected_sense_id", return_value=201):
        window.start_deal()
    assert window.seen_sense_ids == set()
    assert window.chaining.deal.dealer == Direction.NORTH


def test_free_bidding_remembers_nothing(window):
    window.start_session()
    _set_human_senses(window, 201)
    window.start_deal()
    assert window.seen_sense_ids == set()
