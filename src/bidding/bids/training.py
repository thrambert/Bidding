"""
Human player can train to bid for various bidding themes.
This module provides classes for human training.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
import random

from bridgebots.deal import Card, Deal, PlayerHand
from bridgebots.deal_enums import Direction, Rank, Suit

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bids import PASS
from bidding.bids.hands import RichHand
from bidding.deals.deal_engines import get_52_cards
from bidding.deals.distributions import Distribution


class State(Enum):
    NO = 0
    YES = 1
    MAYBE = 2


class Theme(Enum):
    """
    This class lists bid training themes that player can choose to train.
    ____________________________________________________________________________
    Properties
    text:               Readable description
    opening_side:       True if the user belongs to opening side else False.
    may_position:       Boolean position can be chosen or not
    opp_can_bid:        State.NO: they cannot bid, YES: they can, MAYBE: user has
                        to choose yes or no
    """
    OPEN_1_MAJ_FIT = ("Ouverture 1 en majeure avec fit", True, True, State.NO)
    OPEN_2M = ("Ouverture en 2 majeur faible", True, True, State.MAYBE)
    OPEN_BICOLOR = ("Bicolore de l'ouvreur", True, True, State.NO)
    OPEN_1SA = ("Ouverture 1SA", True, True, State.NO)
    OPEN_2SA = ("Ouverture 2SA", True, True, State.NO)
    TAKEOUT_DOUBLE = ("Contre d'appel", False, False, State.MAYBE)
    OVERCALL_1SA = ("Intervention sur ouverture de 1SA", False, True, State.MAYBE)
    RUBENSOHL = ("Convention Rubensohl", True, True, State.YES)

    def __init__(self, text, opening_side, may_position, opp_can_bid):
        """args are automtically set with values defined upside"""
        self.text = text
        self.opening_side = opening_side
        self.may_position = may_position
        self.opp_can_bid = opp_can_bid


class TrainingDeal:
    """
    This class builds a deal with some random for a given training theme,
    and it applies constraints on some players hands depending on the theme.
    The dealer always makes a bid and does not pass when the game begins.
    ____________________________________________________________________________
    Properties
    theme:              Theme for bid training
    dealer:             Direction of the dealer
    """

    BICOLOR_5_4_RATIO = 0.85  # Close to real frequency of 5-4 versus 5-5 hands
    TAKEOUT_DOUBLE_RATIO = 1.0  # Part of deals where bid engine doubles with player 2 hand
    PLAYER_2_MAX_HL = 10  # So that player 2 has no reason to bid over the opening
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

    # ---------------------------------------------------------------------------
    # Theme OPEN_1_MAJ_FIT
    # ---------------------------------------------------------------------------

    def _open_1_maj_fit_constrained_hands(self) -> dict:
        """Returns constrained hands for OPEN_1_MAJ_FIT theme"""
        hands: dict[Direction, PlayerHand] = {}
        trump = random.choice({Suit.SPADES, Suit.HEARTS})
        hands[self.dealer] = self._open_1_maj_fit_dealer_hand(trump)
        responder = self._player(id=3)
        hands[responder] = self._open_1_maj_fit_responder_hand(trump, hands[self.dealer])
        hands[self._player(id=2)] = self._weak_player_2_hand(hands)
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
        nbr_wished_trumps = random.randrange(3, 6)
        cards: list[Card] = []
        while self._count_point_H(cards) < 6:
            cards = self._pick_cards(trump, nbr_wished_trumps, dealer_hand.suits[trump])
            self._complete_hand_cards(cards, dealer_hand.cards)
        return PlayerHand.from_cards(cards)

    # ---------------------------------------------------------------------------
    # Theme OPEN_2M
    # ---------------------------------------------------------------------------

    def _open_2m_constrained_hands(self) -> dict:
        dealer_hand = self._open_2m_dealer_hand()
        responder_hand = self._full_hand(pts=range(8, 17), dealed_cards=dealer_hand.cards)
        return {self.dealer: dealer_hand, self._player(id=3): responder_hand}

    def _open_2m_dealer_hand(self) -> PlayerHand:
        major = Suit.SPADES if random.random() > 0.5 else Suit.HEARTS
        while True:
            cards = self._pick_cards(suit=major, nbr=6, dealed_rks=[], pts=range(4, 11))
            self._complete_hand_cards(cards, [])
            at_most_one_ace = sum([1 for c in cards if c.rank == Rank.ACE]) <= 1
            if self._count_point_H(cards) in range(5, 11) and at_most_one_ace:
                return PlayerHand.from_cards(cards)

    # ---------------------------------------------------------------------------
    # Themes OPEN_1SA and OPEN_2SA
    # ---------------------------------------------------------------------------

    def _open_1sa_constrained_hands(self) -> dict:
        hands: dict[Direction, PlayerHand] = {}
        hands[self.dealer] = self._open_sa_dealer_hand(level=1)
        responder = self._player(id=3)
        hands[responder] = self._open_sa_responder_hand(hands[self.dealer], level=1)
        return hands

    def _open_2sa_constrained_hands(self) -> dict:
        hands: dict[Direction, PlayerHand] = {}
        hands[self.dealer] = self._open_sa_dealer_hand(level=2)
        responder = self._player(id=3)
        hands[responder] = self._open_sa_responder_hand(hands[self.dealer], level=2)
        return hands

    def _open_sa_dealer_hand(self, level: int) -> PlayerHand:
        """Returns a player hand to open 1SA or 2SA depending on level"""
        requested_points = range(20, 22) if level == 2 else range(15, 18)
        while True:
            distribution = list(map(int, random.choice(Distribution.NUM_REGULAR).split("-")))
            random.shuffle(distribution)
            while 5 in distribution[2:]:  # 5-card suit shall be a minor
                random.shuffle(distribution)
            hand = self._full_hand(pts=requested_points, distribution=distribution)
            if self._player_raw_bid(hand) == str(level) + "SA":
                return hand

    def _open_sa_responder_hand(self, dealer_hand: PlayerHand, level: int) -> PlayerHand:
        """Returns a player hand who responds to 1SA or 2SA depending on level"""
        max_length = int(4 + 3 * (random.random() ** 1.5))
        has_long = max_length >= 5
        distribution = [max_length, 1, 3, 9 - max_length] if has_long else []
        random.shuffle(distribution)
        points = range(1 if has_long else 8 if level == 1 else 4, 17)
        return self._full_hand(points, dealer_hand.cards, distribution)

    # ---------------------------------------------------------------------------
    # Theme OPEN_BICOLOR
    # ---------------------------------------------------------------------------

    def _open_bicolor_constrained_hands(self) -> dict:
        hands: dict[Direction, PlayerHand] = {}
        second_length = 4 if random.random() < self.BICOLOR_5_4_RATIO else 5
        card_ranges = [range(5, 6), range(second_length, second_length + 1), range(4), range(4)]
        random.shuffle(card_ranges)
        distribution = self._distribute(card_ranges)
        hands[self.dealer] = self._full_hand(pts=range(12, 23), distribution=distribution)
        responder = self._player(id=3)
        hands[responder] = self._open_bicolor_responder_hand(hands[self.dealer], distribution)
        hands[self._player(id=2)] = self._weak_player_2_hand(hands)
        return hands

    def _open_bicolor_responder_hand(
        self, dealer_hand: PlayerHand, dealer_distribution: list[int]
    ) -> PlayerHand:
        card_ranges = []
        for suit_rank, count in enumerate(dealer_distribution):
            if count == 5:
                min_nbr_cards_to_fit = 5 - suit_rank if suit_rank <= 1 else 3
                card_ranges.append(range(min_nbr_cards_to_fit))  # means < min_nbr
            elif count == 4 and suit_rank >= 2:
                card_ranges.append(range(4))
            else:
                card_ranges.append(range(6))
        return self._full_hand(range(6, 12), dealer_hand.cards, self._distribute(card_ranges))
    
    # ---------------------------------------------------------------------------
    # Theme TAKEOUT_DOUBLE
    # ---------------------------------------------------------------------------

    def _takeout_double_constrained_hands(self) -> dict:
        double_wished = random.random() < self.TAKEOUT_DOUBLE_RATIO
        while True:
            # Both hands are renewed, as a double may be nearly impossible over some dealer hands
            dealer_hand, opening_suit = self._takeout_double_dealer_hand()
            player_2_hand = self._takeout_double_player_2_hand(dealer_hand, opening_suit)
            is_doubled = self._player_2_raw_bid(dealer_hand, player_2_hand) == "X"
            if is_doubled == double_wished:
                return {self.dealer: dealer_hand, self._player(id=2): player_2_hand}

    def _takeout_double_dealer_hand(self) -> tuple[PlayerHand, Suit]:
        """Returns a hand which opens 1 in a suit according to bid engine, and this suit"""
        while True:
            hand = self._full_hand(pts=range(12, 23))
            opening_suit = self._opening_suit(hand)
            if opening_suit is not None:
                return hand, opening_suit

    def _takeout_double_player_2_hand(
        self, dealer_hand: PlayerHand, opening_suit: Suit
    ) -> PlayerHand:
        """Returns a hand with at most 2 cards in opening suit"""
        while True:
            hand = self._full_hand(pts=range(12, 15), dealed_cards=dealer_hand.cards)
            if len(hand.suits[opening_suit]) <= 2:
                return hand

    # ---------------------------------------------------------------------------
    # Theme OVERCALL_1SA
    # ---------------------------------------------------------------------------

    def _overcall_1sa_constrained_hands(self) -> dict:
        hands: dict[Direction, PlayerHand] = {}
        hands[self.dealer] = self._open_sa_dealer_hand(level=1)
        overcaller = self._player(id=2)
        hands[overcaller] = self._overcall_1sa_overcaller_hand(hands[self.dealer])
        return hands

    def _overcall_1sa_overcaller_hand(self, dealer_hand: PlayerHand) -> PlayerHand:
        """Constant VARIANT_LENGTHS: Distribution / suit from clubs to spades"""
        VARIANT_LENGTHS = [
            "5040",  # bicolor_minor_major
            "5004",
            "0540",
            "0504",
            "4050",  # bicolor_major_minor
            "0450",
            "4005",
            "0405",
            "0054",  # bicolor_major
            "0045",
            "6000",  # unicolor
            "0600",
            "0060",
            "0006",
        ]
        while True:
            # Lengths are renewed, as 9 points H may be impossible with the cards left by dealer
            lengths = list(map(int, list(random.choice(VARIANT_LENGTHS))))
            remain = 13 - sum(lengths)
            card_ranges = [range(0, remain + 1) if n == 0 else range(n, n + 1) for n in lengths]
            pile = [c for c in get_52_cards() if c not in dealer_hand.cards]
            cards = self._get_cards_from(pile, self._distribute(card_ranges))
            if self._count_point_H(cards) in range(9, 16):
                return PlayerHand.from_cards(cards)

    # ---------------------------------------------------------------------------
    # Theme RUBENSOHL
    # ---------------------------------------------------------------------------

    def _rubensohl_constrained_hands(self) -> dict:
        while True:
            dealer_hand = self._open_sa_dealer_hand(level=1)
            overcaller_hand = self._overcall_1sa_overcaller_hand(dealer_hand)
            if self._player_2_raw_bid(dealer_hand, overcaller_hand) != PASS:
                break
        hands = {self.dealer: dealer_hand, self._player(id=2): overcaller_hand}
        hands[self._player(id=3)] = self._rubensohl_responder_hand(hands)
        return hands

    def _rubensohl_responder_hand(self, hands: list[PlayerHand]) -> PlayerHand:
        dealed_cards = [card for hand in hands.values() for card in hand.cards]
        may_texas = random.random() < 0.5
        required_min_points = 4 if may_texas else 8
        while True:
            cards = []
            if may_texas:
                suit, nbr = self._long_suit_for_texas(dealed_cards)
                cards = self._pick_cards(suit, nbr, [c.rank for c in dealed_cards if c.suit == suit])
            self._complete_hand_cards(cards, dealed_cards)
            if self._count_point_H(cards) >= required_min_points:
                break
        return PlayerHand.from_cards(cards)

    # ---------------------------------------------------------------------------
    # Common functions
    # ---------------------------------------------------------------------------

    def _weak_player_2_hand(self, hands: dict[Direction, PlayerHand]) -> PlayerHand:
        """Returns a hand of at most PLAYER_2_MAX_HL points HL, excluding cards of given hands"""
        dealed_cards = [card for hand in hands.values() for card in hand.cards]
        while True:
            cards: list[Card] = []
            self._complete_hand_cards(cards, dealed_cards)
            hand = PlayerHand.from_cards(cards)
            if RichHand(hand).points_HL <= self.PLAYER_2_MAX_HL:
                return hand

    def _player_raw_bid(self, player_hand: PlayerHand) -> str:
        """Returns bid of player, according to bid engine"""
        return BidEngine().provide_bid(player_hand, relative_vuln=0).raw_bid
        
    def _player_2_raw_bid(self, dealer_hand: PlayerHand, player_2_hand: PlayerHand) -> str:
        """Returns bid of player 2 over dealer opening, according to bid engine"""
        engine = BidEngine()
        engine.provide_bid(dealer_hand, relative_vuln=0)
        return engine.provide_legal_bid(player_2_hand, relative_vuln=0).raw_bid

    def _opening_suit(self, hand: PlayerHand) -> Suit | None:
        """Returns suit if bid engine opens given hand 1 in a suit, else None"""
        return self.SUIT_OPENINGS.get(BidEngine().provide_bid(hand, relative_vuln=0).raw_bid)

    def _long_suit_for_texas(self, dealed_cards: list[Card]) -> tuple[Suit, int]:
        """Returns a random suit and its nbr requested cards, checking that
        dealed cards in that suit are no more than (13 - nbr)."""
        compliant_suits = []
        for suit in Suit:
            nbr = 5 if suit in (Suit.SPADES, Suit.HEARTS) else 6
            if nbr + sum(map(lambda c: c.suit == suit, dealed_cards)) <= 13:
                compliant_suits.append((suit, nbr))
        return random.choice(compliant_suits)

    def _pick_cards(
        self, suit: Suit, nbr: int, dealed_rks: list[Rank], pts: range = range(0, 11)
    ) -> list[Card]:
        """Returns nbr random cards for a suit excluding dealed_ranks inside range of points"""
        remaining_cards = [c for c in self._get_13_cards(suit) if c.rank not in dealed_rks]
        assert nbr <= 13 - len(dealed_rks), "number cards to pick > remaining cards"
        assert pts.start <= self._count_point_H(remaining_cards), "pts too high"
        while True:
            picked_cards = random.sample(remaining_cards, nbr)
            if self._count_point_H(picked_cards) in pts:
                return picked_cards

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
        assert sum(cards_nbr) <= 13 and sum(r.stop for r in card_ranges) >= 17, (
            "incorrect card ranges !"
        )
        while sum(cards_nbr) < 13:
            suit_index = random.randrange(0, 4)
            if cards_nbr[suit_index] < card_ranges[suit_index].stop - 1:
                cards_nbr[suit_index] += 1
        return cards_nbr

    def _full_hand(
        self, pts: range, dealed_cards: Sequence[Card] = (), distribution: Sequence[int] = ()
    ) -> PlayerHand:
        """
        Returns 13 cards hand in points H range and having given number of cards per suit,
        and excluding already dealed cards.
        Args
        pts: Range of total points H return cards shall reach.
        dealed_cards: Cards already dealed (distribuées), may be empty.
        distribution: Cards count per suit from clubs to spades, or no constraint if empty.
        """
        assert sum(distribution) in {0, 13}, (
            "Distribution of cards per suit shall totalize 0 or 13 cards !"
        )
        cards: list[Card] = []
        while self._count_point_H(cards) not in pts:
            # Draw pile of remaining cards
            pile = [c for c in get_52_cards() if c not in dealed_cards]
            cards = self._get_cards_from(pile, distribution) if distribution else pile[0:13]
        return PlayerHand.from_cards(cards)

    def _get_cards_from(
        self, available_cards: list[Card], distribution: Sequence[int]
    ) -> list[Card]:
        cards = []
        for card in available_cards:
            suit = card.suit
            if len([c for c in cards if c.suit == suit]) < distribution[suit.value]:
                cards.append(card)
        return cards

    def _get_13_cards(self, suit: Suit) -> list[Card]:
        return [Card(suit, rank) for rank in Rank]

    def _count_point_H(self, cards: list[Card]) -> int:
        return sum(map(lambda c: max(0, c.rank.value[0] - 10), cards)) if cards else 0
