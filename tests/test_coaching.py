import pytest
from bridgebots.deal_enums import Direction

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bids import PASS
from bidding.bids.coaching import Coaching, Position
from bidding.bids.training import State, Theme
from bidding.utils import Asset


@pytest.fixture(autouse=True)
def project_root():
    Asset.set_project_root()


@pytest.mark.parametrize("theme", [theme for theme in Theme if theme.may_position])
def test_position_sets_dealer(theme):
    opener = Coaching(theme=theme, position=Position.OPENER)
    responder = Coaching(theme=theme, position=Position.RESPONDER)
    if theme.opening_side:
        dealers = (Direction.SOUTH, Direction.NORTH)
    else:
        dealers = (Direction.EAST, Direction.WEST)
    assert (opener.create_deal().dealer, responder.create_deal().dealer) == dealers


def test_first_position_text_depends_on_opening_side():
    assert Position.OPENER.text(Theme.OPEN_1SA) == "Ouvreur"
    assert Position.OPENER.text(Theme.OVERCALL_1SA) == "Intervenant"
    assert Position.RESPONDER.text(Theme.OVERCALL_1SA) == "Répondant"


def test_west_opens_for_takeout_double():
    assert Coaching(theme=Theme.TAKEOUT_DOUBLE).create_deal().dealer == Direction.WEST


def test_overcaller_and_responder_bid_for_rubensohl():
    coaching = Coaching(theme=Theme.RUBENSOHL)
    for _ in range(20):
        deal = coaching.create_deal()
        engine = BidEngine()
        hands = [deal.hands[deal.dealer.offset(i)] for i in range(3)]
        raw_bids = [engine.provide_legal_bid(hand, 0).raw_bid for hand in hands]
        assert raw_bids[0] == "1SA"
        assert PASS not in raw_bids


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


@pytest.mark.parametrize("silent", [True, False])
@pytest.mark.parametrize("theme", list(Theme))
def test_silence_is_chosen_only_if_theme_allows_it(theme, silent):
    expected = {State.NO: True, State.YES: False, State.MAYBE: silent}[theme.opp_can_bid]
    coaching = Coaching(theme=theme, silent=silent)
    assert coaching.must_pass(Direction.EAST, ["1SA"]) == expected
