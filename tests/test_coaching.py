import pytest
from bridgebots.deal_enums import Direction

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bids import PASS
from bidding.bids.coaching import Coaching, Position
from bidding.bids.training import Theme
from bidding.utils import Asset


@pytest.fixture(autouse=True)
def project_root():
    Asset.set_project_root()


@pytest.mark.parametrize("theme", [theme for theme in Theme if theme.may_position])
def test_position_sets_dealer(theme):
    opener = Coaching(theme=theme, position=Position.OPENER)
    responder = Coaching(theme=theme, position=Position.RESPONDER)
    assert opener.create_deal().dealer == Direction.SOUTH
    assert responder.create_deal().dealer == Direction.NORTH


def test_west_opens_for_takeout_double():
    assert Coaching(theme=Theme.TAKEOUT_DOUBLE).create_deal().dealer == Direction.WEST


def test_east_bids_when_opponents_speak():
    coaching = Coaching(theme=Theme.TAKEOUT_DOUBLE, silent=False)
    for _ in range(20):
        deal = coaching.create_deal()
        engine = BidEngine()
        players = (Direction.WEST, Direction.NORTH, Direction.EAST)
        raw_bids = [engine.provide_legal_bid(deal.hands[p], 0).raw_bid for p in players]
        assert raw_bids[-1] != PASS


def test_must_pass():
    silent = Coaching(theme=Theme.TAKEOUT_DOUBLE)
    assert not silent.must_pass(Direction.WEST, [])  # Opening
    assert silent.must_pass(Direction.EAST, ["1C", "X"])
    assert silent.must_pass(Direction.WEST, ["1C", "X", PASS, "1P"])
    assert not silent.must_pass(Direction.NORTH, ["1C"])
    speaking = Coaching(theme=Theme.TAKEOUT_DOUBLE, silent=False)
    assert not speaking.must_pass(Direction.EAST, ["1C", "X"])
    # This theme is always in opponents silence
    assert Coaching(theme=Theme.OPEN_1SA, silent=False).must_pass(Direction.EAST, ["1SA"])
