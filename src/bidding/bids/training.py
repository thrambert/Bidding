"""
Human player can train to bid for various bidding themes.
This module provides classes for human training.
"""
from __future__ import annotations

from enum import Enum
from random import random, shuffle

from bridgebots.deal import Card, Deal, PlayerHand
from bridgebots.deal_enums import Direction, Rank, Suit

from bidding.bids.bid_engines import BidEngine
from bidding.deals.deal_engines import get_52_cards
from bidding.deals.distributions import Distribution


class Theme(Enum):
    """
    This class lists bid training themes that player can choose to train.
    ____________________________________________________________________________
    Properties
    text:               Readable description
    may_position:       Boolean position can be chosen or not
    may_silent:         Boolean mode 'in opponents silence' can be chosen or not
    max_deals:          Maximum number of deals with different bids sequences
    max_deals_wo_silence: Maximum number of deals in case opponents bid or 0
    """
    OPEN_1_MAJ_FIT = ("Ouverture 1 en majeure avec fit", True, False, 64)
    TAKEOUT_DOUBLE = ("Contre d'appel", False, True, 71, 54)
    OPEN_1SA = ("Ouverture 1SA", True, False, 64)
    OPEN_BICOLOR = ("Bicolore de l'ouvreur", True, False, 170)

    def __init__(self, text, may_position, may_silent, max_deals, max_deals_wo_silence = 0):
        """args are automtically set with values defined upside"""
        self.text = text
        self.may_position = may_position
        self.may_silent = may_silent
        self.max_deals = max_deals
        self.max_deals_wo_silence = max_deals_wo_silence


class TrainingDeal:
    """
    This class builds a deal with some random. Deal is build for a given training
    theme, and it applies constraints on some players hands depending on the theme.
    Dealer hand is the main hand with constraint.
    ____________________________________________________________________________
    Properties
    theme:              Theme for bid training
    dealer:             Direction of the dealer
    """
    BICOLOR_5_4_RATIO = 0.85  # Close to real frequency of 5-4 versus 5-5 hands
    TAKEOUT_DOUBLE_RATIO = 1.0  # Part of deals where bid engine doubles with player 2 hand
    SUIT_OPENINGS = {"1T": Suit.CLUBS, "1K": Suit.DIAMONDS, "1C": Suit.HEARTS, "1P": Suit.SPADES}

    def __init__(self, dealer: Direction, theme: Theme):
        self.theme = theme
        self.dealer = dealer

    def create(self) -> Deal:
        """Returns a deal compliant with current theme"""
        hands: dict[Direction, PlayerHand] = {}
        function_name = "_" + self.theme.name.lower() + "_constrained_hands"
        constrained_hands_function = getattr(self, function_name)
        hands = constrained_hands_function()
        for player in [player for player in Direction if player not in hands.keys()]:
            dealed_cards = [card for hand in hands.values() for card in hand.cards]
            cards: list[Card] = []
            self._complete_hand_cards(cards, dealed_cards)
            hands[player] = PlayerHand.from_cards(cards)
        return Deal(self.dealer, False, False, hands)

    #---------------------------------------------------------------------------
    # Theme OPEN_1_MAJ_FIT
    #---------------------------------------------------------------------------

    def _open_1_maj_fit_constrained_hands(self) -> dict:
        """Returns constrained hands for OPEN_1_MAJ_FIT theme"""
        hands: dict[Direction, PlayerHand] = {}
        trump = Suit.SPADES if random() > 0.5 else Suit.HEARTS
        hands[self.dealer] = self._open_1_maj_fit_dealer_hand(trump)
        responder = self._player(id=3)
        hands[responder] = self._open_1_maj_fit_responder_hand(trump, hands[self.dealer])
        return hands

    def _open_1_maj_fit_dealer_hand(self, trump: Suit) -> PlayerHand:
        """
        Returns dealer hand for OPEN_1_MAJ_FIT theme: 5 to 7 trumps, no suit which should
        be opened before (longer one, or spades as long as hearts), and opened 1 in trump
        suit by bid engine.
        """
        while True:
            hand = self._full_hand(pts=range(12, 23))
            longest_suit = max(Suit, key=lambda suit: (len(hand.suits[suit]), suit))
            if longest_suit != trump or not 5 <= len(hand.suits[trump]) <= 7:
                continue
            if self._opening_suit(hand) == trump:
                return hand

    def _open_1_maj_fit_responder_hand(self, trump: Suit, dealer_hand: PlayerHand) -> PlayerHand:
        """Returns responder hand for OPEN_1_MAJ_FIT theme"""
        nbr_wished_trumps = 3 + int(random() * 3)
        cards: list[Card] = []
        while self._count_point_H(cards) < 6:
            cards = self._pick_cards(trump, nbr_wished_trumps, dealer_hand.suits[trump])
            self._complete_hand_cards(cards, dealer_hand.cards)
        return PlayerHand.from_cards(cards)

    #---------------------------------------------------------------------------
    # Theme TAKEOUT_DOUBLE
    #---------------------------------------------------------------------------

    def _takeout_double_constrained_hands(self) -> dict:
        double_wished = random() < self.TAKEOUT_DOUBLE_RATIO
        while True:
            # Both hands are renewed, as a double may be nearly impossible over some dealer hands
            dealer_hand, opening_suit = self._takeout_double_dealer_hand()
            player_2_hand = self._takeout_double_player_2_hand(dealer_hand, opening_suit)
            if self._is_doubled(dealer_hand, player_2_hand) == double_wished:
                return {self.dealer: dealer_hand, self._player(id=2): player_2_hand}

    def _is_doubled(self, dealer_hand: PlayerHand, player_2_hand: PlayerHand) -> bool:
        """Returns True if bid engine doubles dealer opening with player 2 hand"""
        engine = BidEngine()
        engine.provide_bid(dealer_hand, relative_vuln=0)
        return engine.provide_legal_bid(player_2_hand, relative_vuln=0).raw_bid == "X"

    def _takeout_double_dealer_hand(self) -> tuple[PlayerHand, Suit]:
        """Returns a hand which opens 1 in a suit according to bid engine, and this suit"""
        while True:
            hand = self._full_hand(pts=range(12, 23))
            opening_suit = self._opening_suit(hand)
            if opening_suit is not None:
                return hand, opening_suit

    def _takeout_double_player_2_hand(self, dealer_hand: PlayerHand, opening_suit: Suit) -> PlayerHand:
        """Returns a hand with at most 2 cards in opening suit"""
        while True:
            hand = self._full_hand(pts=range(12, 15), dealed_cards=dealer_hand.cards)
            if len(hand.suits[opening_suit]) <= 2:
                return hand

    #---------------------------------------------------------------------------
    # Theme OPEN_1SA
    #---------------------------------------------------------------------------

    def _open_1sa_constrained_hands(self) -> dict:
        hands: dict[Direction, PlayerHand] = {}
        hands[self.dealer] = self._open_1sa_dealer_hand()
        responder = self._player(id=3)
        hands[responder] = self._open_1sa_responder_hand(hands[self.dealer])
        return hands

    def _open_1sa_dealer_hand(self) -> PlayerHand:
        distrib_str: list[str] = Distribution.NUM_REGULAR[int(3 * random())].split("-")
        shuffle(distrib_str)
        while "5" in distrib_str[2:]:  # 5-card suit shall be a minor
            shuffle(distrib_str)
        distribution = [int(n) for n in distrib_str]
        return self._full_hand(pts=range(15, 18),distribution=distribution)

    def _open_1sa_responder_hand(self, dealer_hand: PlayerHand) -> PlayerHand:
        wished_longest_length = int(4 + 3 * (random() ** 2))
        if wished_longest_length < 5:
            return self._full_hand(pts=range(8, 17), dealed_cards=dealer_hand.cards)
        else:        
            distribution = [wished_longest_length, 1, 3, 9 - wished_longest_length]
            shuffle(distribution)
            return self._full_hand(pts=range(1, 17),
                                   dealed_cards=dealer_hand.cards,
                                   distribution=distribution
                                   )
            
    #---------------------------------------------------------------------------
    # Theme OPEN_BICOLOR
    #---------------------------------------------------------------------------

    def _open_bicolor_constrained_hands(self) -> dict:
        hands: dict[Direction, PlayerHand] = {}
        second_length = 4 if random() < self.BICOLOR_5_4_RATIO else 5
        card_ranges = [range(5, 6), range(second_length, second_length + 1), range(4), range(4)]
        shuffle(card_ranges)
        distribution = self._distribute(card_ranges)
        hands[self.dealer] = self._open_bicolor_dealer_hand(distribution)
        responder = self._player(id=3)
        hands[responder] = self._open_bicolor_responder_hand(hands[self.dealer], distribution)
        return hands

    def _open_bicolor_dealer_hand(self, distribution: list[int]) -> PlayerHand:
        return self._full_hand(pts= range(12, 23), distribution=distribution)

    def _open_bicolor_responder_hand(self,
                                     dealer_hand: PlayerHand,
                                     dealer_distribution: list[int]
                                     ) -> PlayerHand:
        card_ranges = []
        for suit_rank, count in enumerate(dealer_distribution):
            if count == 5:
                min_nbr_cards_to_fit = 5 - suit_rank if suit_rank <= 1 else 3
                card_ranges.append(range(min_nbr_cards_to_fit)) # means < min_nbr
            elif count == 4 and suit_rank >= 2:
                card_ranges.append(range(4))
            else:
                card_ranges.append(range(6))
        return self._full_hand(pts=range(6, 12),
                               dealed_cards=dealer_hand.cards,
                               distribution=self._distribute(card_ranges)
                               )

    #---------------------------------------------------------------------------
    # Common functions
    #---------------------------------------------------------------------------

    def _opening_suit(self, hand: PlayerHand) -> Suit | None:
        """Returns suit if bid engine opens given hand 1 in a suit, else None"""
        return self.SUIT_OPENINGS.get(BidEngine().provide_bid(hand, relative_vuln=0).raw_bid)

    def _pick_cards(self, suit: Suit, nbr: int, dealed_ranks: list[Rank]) -> list[Card]:
        """Returns nbr random cards for a suit excluding dealed_ranks"""
        assert nbr <= 13 - len(dealed_ranks), "number cards to pick > remaining cards"
        remaining_cards = list(c for c in self._get_13_cards(suit) if c.rank not in dealed_ranks)
        shuffle(remaining_cards)
        return remaining_cards[0:nbr]

    def _complete_hand_cards(self, hand_cards: list[Card], dealed_cards: list[Card]) -> None:
        """
        Mutating function which randomly completes given hand cards up to 13, with suits
        not yet in hand, excluding given dealed cards.
        Args
        hand_cards: Cards already loaded in current hand, may be empty.
        dealed_cards: Cards already dealed (distribuées) except whose in hand_cards.
        """
        hand_suits = list(map(lambda card: card.suit, hand_cards)) if hand_cards else []
        remaining_cards = [c for c in get_52_cards() if c not in dealed_cards]
        while len(hand_cards) < 13:
            next_card = remaining_cards.pop()
            if next_card.suit not in hand_suits:
                hand_cards.append(next_card)

    def _player(self, id: int) -> Direction:
        player = self.dealer
        for _ in range(1, id):
            player = player.next()
        return player
    
    def _distribute(self, card_ranges: list[range]) -> list[int]:
        """
        Returns nbr of cards from club (index 0) to spade where each nbr is in
        given range and total is 13.
        Args:
        card_ranges: ranges of cards number for 4 suits from club to spade.
        """
        cards_nbr = [r.start for r in card_ranges]
        assert sum(cards_nbr) <= 13 and sum(r.stop for r in card_ranges) >= 17, \
               "incorrect card ranges !"
        while sum(cards_nbr) < 13:
            suit_index = int(4 * random())
            if cards_nbr[suit_index] < card_ranges[suit_index].stop - 1:
                cards_nbr[suit_index] += 1
        return cards_nbr

    def _full_hand(self,
                   pts: range,
                   dealed_cards: list[Card] = [],
                   distribution: list[int] = []
                   ) -> PlayerHand:
        """
        Returns 13 cards hand in points H range and having given number of cards per suit,
        and excluding already dealed cards.
        Args
        pts: Range of total points H return cards shall reach
        dealed_cards: Cards already dealed (distribuées). May be empty
        distribution: Number cards per suit from clubs to spades, or no constraint if empty.
        """
        assert sum(distribution) in {0, 13}, \
               "Distribution of cards per suit shall totalize 0 or 13 cards !"
        cards: list[Card] = []
        while not self._count_point_H(cards) in pts:
            pile = [c for c in get_52_cards() if c not in dealed_cards]  # Draw pile of remaining cards
            cards = self._get_cards_from(pile, distribution) if distribution else pile[0:13]
        return PlayerHand.from_cards(cards)

    def _get_cards_from(self, available_cards: list[Card], distribution: list[int]) -> list[Card]:
        cards = []
        for card in available_cards:
            suit = card.suit
            if len([c for c in cards if c.suit == suit]) < distribution[suit.value]:
                cards.append(card)
        return cards

    def _get_13_cards(self, suit: Suit) -> list[Card]:
        return [Card(suit, rank) for rank in Rank]

    def _count_point_H(self, cards: list[Card]) -> int:
        return sum(map(lambda c: max(0, c.rank.value[0] - 10) , cards)) if cards else 0

    #---------------------------------------------------------------------------
    # Alternative to _full_hand which may be more performing
    #---------------------------------------------------------------------------

    # def _full_hand_alternative(self, pts: range, distribution: list[int] = []) -> PlayerHand:
    #     """
    #     Returns 13 cards hand in points H range and having given number of cards per suit.
    #     Args
    #     pts: Range of total points H return cards shall reach
    #     distribution: Number cards per suit from clubs to spades, or no constraint if empty.
    #     """
    #     if not distribution:
    #         return self._random_hand_with_points(pts)
        
    #     assert(sum(distribution) == 13, "Distribution of cards per suit shall totalize 13 cards !")
    #     cards = self._get_honor_cards(nbr_cards=distribution, points_range=pts)
    #     for suit in Suit:
    #         remains = distribution[suit.value] - len([c for c in cards if c.suit == suit])
    #         cards.extend(self._pick_small_cards(suit, remains))
    #     return PlayerHand.from_cards(cards)

    # def _random_hand_with_points(self, points_range: range) -> PlayerHand:
    #     cards = []
    #     while self._count_point_H(cards) not in points_range:
    #         deck = get_52_cards()
    #         cards = deck[0:13]
    #     return PlayerHand.from_cards(cards)

    # def _get_honor_cards(self, points_range: range, nbr_cards: list[int] = []) -> list[Card]:
    #     """
    #     Args
    #     points_range: Range of total points H return cards shall reach
    #     nbr_cards: Max number of honors to return by suit from club (index 0) to spade, or empty
    #     """
    #     cards = []
    #     while not self._count_point_H(cards) in points_range:
    #         cards = []
    #         for suit in Suit:
    #             nbr_honors = random * (nbr_cards[suit.value] + 1)
    #             cards.extend(self._pick_honors(suit, nbr_honors))
    #     return cards

    # def _pick_honors(self, suit: Suit, nbr: int) -> list[Card]:
    #     """Returns nbr honor suit cards randomly picked from Jack to Ace"""
    #     HONORS = [
    #         Rank.JACK,
    #         Rank.QUEEN,
    #         Rank.KING,
    #         Rank.ACE,
    #     ]
    #     honor_cards = [Card(suit, honor) for honor in HONORS]
    #     shuffle(honor_cards)
    #     return honor_cards[0:nbr] if nbr > 0 else []

    # def _pick_small_cards(self, suit: Suit, nbr: int) -> list[Card]:
    #     """Returns nbr suit cards randomly picked from 2 to 10"""
    #     small_cards = [Card(suit, rank) for rank in Rank if rank < Rank.JACK]
    #     shuffle(small_cards)
    #     return small_cards[0:nbr] if nbr > 0 else []

