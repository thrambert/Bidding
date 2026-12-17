from __future__ import annotations

import logging
from functools import cached_property

from pydantic import BaseModel, computed_field

from bidding.bids.bid_senses import BidSense
from bidding.bids.bids import Bid, Camp
from bidding.bids.hands import Distribution, MetaSuit
from bidding.bids.points import PointZone
from bidding.utils import MyDataException

logger = logging.getLogger(__name__)


class Fit(BaseModel):
    """
    This class describes a fit in a suit that players of the same camp have identified.

    Properties
    suit:           Suit for which these players are fitted.
    player_count:   Player's min number of fitted cards.
    partner_count:  Partner's min number of fitted cards.
    length:         min number of fitted cards for the camp.
    """

    suit: MetaSuit
    player_count: int = 0
    partner_count: int = 0

    @computed_field
    @cached_property
    def length(self) -> int:
        return self.player_count + self.partner_count

    def major(self) -> bool:
        return self.suit.is_major()

    def minor(self) -> bool:
        return self.suit.is_minor()

    def _cards_gap(self) -> int:
        return abs(self.player_count - self.partner_count)

    def __lt__(self, other: Fit) -> bool:
        if self.length == other.length:
            return self.minor() and other.major()
        return self.length < other.length

    def __str__(self):
        return (
            f"Fit à {self.suit.text} de ({self.player_count}, {self.partner_count})"
            f" = {self.length} cartes"
        )

    @staticmethod
    def get_best(fits: list[Fit]) -> Fit:
        """Returns best fit from given list"""
        if not fits:
            raise MyDataException("L'argument passé à la méthode Fit.get_best est vide.")
        if len(fits) == 1:
            return fits[0]
        fits = sorted(fits, reverse=True)
        # a) Major 8th is a priority
        if fits[0].minor() and fits[1].major() and fits[1].length >= 8:
            return fits[1]
        # b) First fit is longer
        if fits[0].length > fits[1].length:
            return fits[0]
        # c) Two highest fits have same length: sorting puts a major first
        if fits[0].major() != fits[1].major():
            return fits[0]
        if fits[0].length >= 8:
            fit_2nd_better = fits[1]._cards_gap() < fits[0]._cards_gap()
        else:
            fit_2nd_better = fits[1]._cards_gap() > fits[0]._cards_gap()
        return fits[1] if fit_2nd_better else fits[0]


class HazySuit(BaseModel):
    """
    This class stores information on a suit inside a player hand deducted from
    bidding.

    Properties
    suit:       MetaSuit instance is based on
    min_nbr:    Minimum number of cards declared by player through bidding.
    max_nbr:    Maximum number of cards declared.
    announced:  True if this suit has been naturally announced by player.
    stop:       True if at least one stop declared by player for this suit.
    control:    True if a control on the suit has been declared by player.
    force:      True if a force in the suit has been declared by player.
    """

    suit: MetaSuit
    min_nbr: int = 0
    max_nbr: int = 13
    announced: bool = False
    stop: bool = False
    control: bool = False
    force: bool = False

    def set_length(self, expr: str):
        """Arg expr: <n, <=n, >=n, >n, or n (means =n)"""
        min_value, max_value = self._get_length_interval(expr)
        if max_value < self.min_nbr or min_value > self.max_nbr:
            logger.warning(
                "Uncompliant cards nbrs for %s: old spread (%s, %s), new (%s, %s)",
                self.suit.text,
                self.min_nbr,
                self.max_nbr,
                min_value,
                max_value,
            )
            self.min_nbr = min_value
            self.max_nbr = max_value
        else:
            self.min_nbr = max(self.min_nbr, min_value)
            self.max_nbr = min(self.max_nbr, max_value)

    def set_bools(self, bools: dict):
        self.stop = self.stop or bools["stop"]
        self.control = self.control or bools["control"]
        self.force = self.force or bools["force"]

    def cards_range(self) -> tuple[int, int]:
        """Returns min and max number of cards"""
        return (self.min_nbr, self.max_nbr)

    def _get_length_interval(self, expr: str) -> tuple[int, int]:
        """Arg expr: <n, <=n, >=n, >n, =n, or n (means =n). Returns min and max inclusive values"""
        if expr[0].isdigit() or expr[0] == "=":
            return int(expr.lstrip("=")), int(expr.lstrip("="))
        inclusive = expr[1] == "="
        compact_expr = expr.replace("=", "")
        greater_than = compact_expr[0] == ">"
        value = int(compact_expr[1:]) + (0 if inclusive else 2 * greater_than - 1)
        return (value, 13) if greater_than else (0, value)


class HazyHand:
    """
    This class stores information on a player hand deducted from bidding.

    Properties
    rank:           Rank of the player in bidding from 1 to 4. 1 is the opener.
    camp:           Camp the player belongs to.
    points:         A point zone for self hand.
    distribution:   French distrib the hand matches with.
    h_suits:        Dict of the four hazy suits.
    """

    def __init__(self, rank: int):
        self.rank = rank
        self.camp = Camp.from_rank(rank)
        self.points = PointZone()
        self.distribution: Distribution = None
        self.h_suits = {suit: HazySuit(suit=suit) for suit in MetaSuit.four_suits()}

    def store(self, sense: BidSense, bid: Bid, par_bid: Bid, to_stop: dict):
        """Arg to_stop: dict[SuitsToStop, set[str]]"""
        self._set_suits_length(sense.four_suits_count())
        if sense.points:
            self.points = PointZone(sense.points)
        if sense.distribution:
            self.distribution = Distribution(sense.distribution)
            self._apply_distribution()
        if sense.par_suit_count:
            self.h_suits[par_bid.suit].set_length(sense.par_suit_count)
        if sense.suit_count:
            self.h_suits[bid.suit].set_length(sense.suit_count)
        if sense.suits_to_stop():
            self._set_stopped_suits(to_stop[sense.suits_to_stop()])
        if bid.a_color:
            self.h_suits[bid.suit].set_bools(sense.player_suit_type())
        if bid.a_color and not sense.artificial:
            self.h_suits[bid.suit].announced = True

    def min_lengths(self) -> dict[MetaSuit, int]:
        return {suit: h_suit.min_nbr for suit, h_suit in self.h_suits.items()}

    def _apply_distribution(self):
        if self.distribution.semi_regular():
            for suit in MetaSuit.four_suits():
                self.h_suits[suit].set_length(">=2")

    def _set_suits_length(self, suits_count: list[str]):
        """arg 'suits_count' gives count expr for suits from club to spade."""
        for suit_rank, count_expr in enumerate(suits_count):
            if count_expr:
                suit = MetaSuit.from_rank(suit_rank)
                self.h_suits[suit].set_length(count_expr)

    def _set_stopped_opp_suits(self, opp_suits_codes: list[str]):
        for suit in [MetaSuit.from_code(c) for c in opp_suits_codes]:
            self.h_suits[suit].stop = True

    def _set_stopped_suits(self, suits_codes: set[str]):
        for suit in [MetaSuit.from_code(c) for c in suits_codes]:
            self.h_suits[suit].stop = True


class Haze:
    """
    This class gather information on each player's hand deducted from bidding.

    Properties
    hands:          dict {rank: HazyHand}
    """

    def __init__(self):
        self.hands = {rank: HazyHand(rank) for rank in range(1, 5)}

    def cards_count(self, player_rank: int, suit: MetaSuit) -> int:
        """Returns min number of cards in given player hand for given suit."""
        return self.hands[player_rank].h_suits[suit].min_nbr

    def cards_distribution(self, player_rank: int) -> dict[MetaSuit, tuple[int, int]]:
        """Returns a tuple of min and max number of cards per suit."""
        return {s: h.cards_range() for s, h in self.hands[player_rank].h_suits.items()}

    def points(self, player_rank: int) -> PointZone:
        return self.hands[player_rank].points

    def store(self, sense: BidSense, rank: int, par_bid: Bid, to_stop: dict):
        """Arg to_stop: dict[SuitsToStop, set[str]"""
        bid = Bid(sense.raw_bid)
        self.hands[rank].store(sense, bid, par_bid, to_stop)

    def set_implicit_fit(self, suit: MetaSuit, camp: Camp, partner_rank: int):
        """arg partner_rank corresponds to the player whose number of cards is known."""
        player_rank = camp.other_rank(partner_rank)
        partner_nbr_cards = self.cards_count(partner_rank, suit)
        player_nbr_cards = self.cards_count(player_rank, suit)
        player_nbr_min = max(player_nbr_cards, 8 - partner_nbr_cards)
        self.hands[player_rank].h_suits[suit].set_length(f">={player_nbr_min}")

    def fit(self, player_cards_count: dict[MetaSuit, int], partner_rank: int) -> Fit:
        """Returns best fit for a player and his partner, with 7, 8 or more cards."""
        partner_cards_count = self.hands[partner_rank].min_lengths()
        fit_candidates = [
            Fit(suit=s, player_count=player_cards_count[s], partner_count=partner_cards_count[s])
            for s in MetaSuit.four_suits()
        ]
        return Fit.get_best(fit_candidates)

    def declared_controls(self, camp: Camp) -> set[str]:
        h_suits = self._merged_suits(camp)
        ctrls = [s.code for s in MetaSuit.four_suits() if h_suits[s].control]
        return set(ctrls)

    def stop_opp_suits(self, camp: Camp) -> bool:
        """Returns True if given camp stops all suits naturally announced by opponents camp"""
        camp_h_suits = self._merged_suits(camp)
        opp_camp = camp.other_camp()
        opp_h_suits = self._merged_suits(opp_camp)
        opp_suits = [s for s, value in opp_h_suits.items() if value.announced]
        no_stops = [1 for s in opp_suits if not camp_h_suits[s].stop]
        return len(no_stops) == 0

    def _merged_suits(self, camp: Camp) -> dict[MetaSuit, HazySuit]:
        a, b = camp.value
        a_suits, b_suits = self.hands[a].h_suits, self.hands[b].h_suits
        merged = {suit: HazySuit(suit=suit) for suit in MetaSuit.four_suits()}
        for s in MetaSuit.four_suits():
            merged[s].min_nbr = a_suits[s].min_nbr + b_suits[s].min_nbr
            merged[s].max_nbr = a_suits[s].max_nbr + b_suits[s].max_nbr
            merged[s].announced = a_suits[s].announced or b_suits[s].announced
            merged[s].stop = a_suits[s].stop or b_suits[s].stop
            merged[s].control = a_suits[s].control or b_suits[s].control
            merged[s].force = a_suits[s].force or b_suits[s].force
        return merged
