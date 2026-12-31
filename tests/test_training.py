from itertools import product

import pytest
from bridgebots.deal import Card, Deal, PlayerHand
from bridgebots.deal_enums import Direction, Rank, Suit

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bids import PASS
from bidding.bids.hands import RichHand
from bidding.bids.training import Theme, TrainingDeal
from bidding.utils import Asset

NBR_DEALS = 50


@pytest.fixture(autouse=True)
def project_root():
    Asset.set_project_root()


def _deals(theme: Theme) -> list[Deal]:
    return [TrainingDeal(d, theme).create() for d in Direction for _ in range(NBR_DEALS)]


def _points(hand: PlayerHand) -> int:
    values = {Rank.ACE: 4, Rank.KING: 3, Rank.QUEEN: 2, Rank.JACK: 1}
    return sum(values.get(card.rank, 0) for card in hand.cards)


def _lengths(hand: PlayerHand) -> list[int]:
    return [len(hand.suits[suit]) for suit in Suit]


def _training_deal() -> TrainingDeal:
    return TrainingDeal(Direction.NORTH, Theme.OPEN_1SA)


@pytest.mark.parametrize("theme, dealer", product(Theme, Direction))
def test_create_deals_52_distinct_cards(theme, dealer):
    for _ in range(NBR_DEALS):
        deal = TrainingDeal(dealer, theme).create()
        assert deal.dealer == dealer
        assert set(deal.hands) == set(Direction)
        assert all(len(hand.cards) == 13 for hand in deal.hands.values())
        assert len({card for hand in deal.hands.values() for card in hand.cards}) == 52


def test_open_1_maj_fit():
    for deal in _deals(Theme.OPEN_1_MAJ_FIT):
        opener, responder = deal.hands[deal.dealer], deal.hands[deal.dealer.partner()]
        trump = max(Suit, key=lambda s: (len(opener.suits[s]), s))
        assert trump in (Suit.HEARTS, Suit.SPADES)
        assert 5 <= len(opener.suits[trump]) <= 7
        assert 12 <= _points(opener) <= 22
        opening = {Suit.HEARTS: "1C", Suit.SPADES: "1P"}[trump]
        assert BidEngine().provide_bid(opener, 0).raw_bid == opening
        assert 3 <= len(responder.suits[trump]) <= 5
        assert _points(responder) >= 6


def test_open_1_maj_fit_has_various_shapes():
    shapes = {tuple(sorted(_lengths(d.hands[d.dealer]))) for d in _deals(Theme.OPEN_1_MAJ_FIT)}
    assert {(2, 3, 3, 5), (1, 3, 4, 5), (2, 2, 4, 5)} <= shapes


def test_takeout_double():
    for deal in _deals(Theme.TAKEOUT_DOUBLE):
        assert 12 <= _points(deal.hands[deal.dealer]) <= 22
        assert 12 <= _points(deal.hands[deal.dealer.next()]) <= 14


def test_takeout_double_player_2_is_short_in_opening_suit():
    suits = {"1T": Suit.CLUBS, "1K": Suit.DIAMONDS, "1C": Suit.HEARTS, "1P": Suit.SPADES}
    for deal in _deals(Theme.TAKEOUT_DOUBLE):
        opening = BidEngine().provide_bid(deal.hands[deal.dealer], 0).raw_bid
        assert opening in suits
        assert len(deal.hands[deal.dealer.next()].suits[suits[opening]]) <= 2


@pytest.mark.parametrize("ratio, doubled", [(1, True), (0, False)])
def test_takeout_double_ratio(monkeypatch, ratio, doubled):
    monkeypatch.setattr(TrainingDeal, "TAKEOUT_DOUBLE_RATIO", ratio)
    for deal in _deals(Theme.TAKEOUT_DOUBLE):
        engine = BidEngine()
        engine.provide_bid(deal.hands[deal.dealer], 0)
        raw_bid = engine.provide_legal_bid(deal.hands[deal.dealer.next()], 0).raw_bid
        assert (raw_bid == "X") == doubled


def test_open_1sa():
    for deal in _deals(Theme.OPEN_1SA):
        opener, responder = deal.hands[deal.dealer], deal.hands[deal.dealer.partner()]
        assert 15 <= _points(opener) <= 17
        assert sorted(_lengths(opener)) in ([3, 3, 3, 4], [2, 3, 4, 4], [2, 3, 3, 5])
        assert 1 <= _points(responder) <= 16


def test_open_1sa_five_card_suit_is_any_minor():
    openers = [deal.hands[deal.dealer] for deal in _deals(Theme.OPEN_1SA)]
    five_card_suits = {suit for hand in openers for suit in Suit if len(hand.suits[suit]) == 5}
    assert five_card_suits == {Suit.CLUBS, Suit.DIAMONDS}


def test_open_bicolor():
    for deal in _deals(Theme.OPEN_BICOLOR):
        opener, responder = deal.hands[deal.dealer], deal.hands[deal.dealer.partner()]
        assert 12 <= _points(opener) <= 22
        assert sorted(_lengths(opener))[2:] in ([4, 5], [5, 5])
        assert 6 <= _points(responder) <= 11
        for suit in (Suit.HEARTS, Suit.SPADES):
            if len(opener.suits[suit]) == 5:
                assert len(responder.suits[suit]) < 3


def test_open_bicolor_has_more_5_4_than_5_5():
    second_lengths = [
        sorted(_lengths(deal.hands[deal.dealer]))[2] for deal in _deals(Theme.OPEN_BICOLOR)
    ]
    assert second_lengths.count(4) > second_lengths.count(5) > 0


@pytest.mark.parametrize("theme", [Theme.OPEN_1_MAJ_FIT, Theme.OPEN_BICOLOR])
def test_player_2_has_less_than_11_hl(theme):
    for deal in _deals(theme):
        assert RichHand(deal.hands[deal.dealer.next()]).points_HL < 11


def test_player_4_is_not_limited():
    hands = [d.hands[d.dealer.offset(3)] for d in _deals(Theme.OPEN_BICOLOR)]
    assert any(RichHand(hand).points_HL >= 11 for hand in hands)


def test_rubensohl_opponent_overcalls_1sa():
    for deal in _deals(Theme.RUBENSOHL):
        engine = BidEngine()
        assert engine.provide_legal_bid(deal.hands[deal.dealer], 0).raw_bid == "1SA"
        assert engine.provide_legal_bid(deal.hands[deal.dealer.next()], 0).raw_bid != PASS


def test_rubensohl_responder_has_enough_points():
    for deal in _deals(Theme.RUBENSOHL):
        responder = deal.hands[deal.dealer.partner()]
        clubs, diamonds, hearts, spades = _lengths(responder)
        may_texas = max(hearts, spades) >= 5 or max(clubs, diamonds) >= 6
        assert _points(responder) >= (4 if may_texas else 8)


def test_overcall_1sa():
    for deal in _deals(Theme.OVERCALL_1SA):
        overcaller = deal.hands[deal.dealer.next()]
        assert 15 <= _points(deal.hands[deal.dealer]) <= 17
        assert 9 <= _points(overcaller) <= 15
        assert len(overcaller.cards) == 13
        assert max(_lengths(overcaller)) >= 5


def test_overcaller_lengths_are_renewed_when_points_are_impossible(monkeypatch):
    """With only clubs and diamonds, overcaller has at most 4 points H over this dealer."""
    dealer_hand = PlayerHand.from_string_lists(
        spades=["5", "4", "3"],
        hearts=["4", "3", "2"],
        diamonds=["A", "K", "Q"],
        clubs=["A", "K", "3", "2"],
    )
    distributions = iter([[7, 6, 0, 0], [2, 2, 5, 4]] * 1000)
    monkeypatch.setattr(TrainingDeal, "_distribute", lambda *_: next(distributions))
    hand = _training_deal()._overcall_1sa_overcaller_hand(dealer_hand)
    assert _lengths(hand) == [2, 2, 5, 4]


def test_distribute_respects_ranges_and_total():
    ranges = [range(5, 6), range(4, 6), range(4), range(4)]
    for _ in range(200):
        distribution = _training_deal()._distribute(ranges)
        assert sum(distribution) == 13
        assert all(nbr in r for nbr, r in zip(distribution, ranges, strict=True))


def test_distribute_rejects_impossible_ranges():
    with pytest.raises(AssertionError):
        _training_deal()._distribute([range(4)] * 4)


def test_pick_cards_excludes_dealed_ranks():
    dealed_ranks = [Rank.ACE, Rank.KING, Rank.QUEEN, Rank.JACK, Rank.TEN]
    cards = _training_deal()._pick_cards(Suit.SPADES, 8, dealed_ranks)
    assert set(cards) == {Card(Suit.SPADES, r) for r in Rank if r not in dealed_ranks}


def test_pick_cards_rejects_too_many_cards():
    with pytest.raises(AssertionError):
        _training_deal()._pick_cards(Suit.SPADES, 13, [Rank.ACE])


def test_full_hand_rejects_wrong_distribution():
    with pytest.raises(AssertionError):
        _training_deal()._full_hand(range(12, 15), distribution=[5, 5, 5, 5])
