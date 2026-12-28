from __future__ import annotations

from enum import Enum

from bidding.bids.hands import MetaSuit


class SpecialBid(Enum):
    PASS = "passe", "passe"
    X = "X", "contre"
    XX = "XX", "surcontre"

    def __init__(self, code, text):
        self.code = code
        self.text = text

    @staticmethod
    def all_values() -> list:
        return [b.code for b in SpecialBid]


PASS = SpecialBid.PASS.code


class Camp(Enum):
    OPEN = (1, 3)
    INT = (2, 4)

    @classmethod
    def from_rank(cls, rank: int) -> Camp:
        return cls.OPEN if rank in Camp.OPEN.value else cls.INT

    @staticmethod
    def partner_rank(player_rank: int) -> int:
        return player_rank + (2 if player_rank <= 2 else -2)

    def other_camp(self) -> Camp:
        return Camp.OPEN if self.name == Camp.INT.name else Camp.INT

    def contains(self, rank: int) -> bool:
        return rank in self.value

    def other_rank(self, rank: int) -> int | None:
        for rk in self.value:
            if rk != rank:
                return rk
        return None


class Bid:
    """
    This class manages bid and its component as level, suit, or special bid.

    Properties
    raw:        String raw value, Examples: 3SA, 4P, X, passe
    level:      Level of the bid. Example 3SA is level 3, PASSE is level 0.
    suit_code:  1 or 2 caps chr in french or "" for special bid. Examples: C, SA, M
    suit:       MetaSuit instance, or None if special bid or symbolic (M, m, E)
    a_color:    True if bid is related to spade, heart, diamond or club.
    a_special:  True if it is a special bid, means in enum SpecialBid.
    a_symbol:   True if suit_code is a symbolic suit code, see below.
    any_bid:    True if bid == "o" means it symbolize any bid including special bid.
    """

    SYMBOLIC_SUIT_CODES = [
        "M",  # Majeure
        "m",  # mineure
        "E",  # any of 4 colors
    ]
    SUIT_CODES_BY_GROUP = {"m": ["T", "K"], "M": ["C", "P"], "E": ["T", "K", "C", "P"]}

    def __init__(self, value: str):
        self.raw = value
        self.level = int(value[0]) if value[0].isdigit() else 0
        self.a_special = value in SpecialBid.all_values()
        self.suit_code = value[1:] if self.level >= 1 else ""
        self.suit = MetaSuit.from_code(self.suit_code) if self.suit_code else None
        self.a_color = self.suit and self.suit != MetaSuit.NO_TRUMP
        self.a_symbol = self.suit_code in self.SYMBOLIC_SUIT_CODES
        self.any_bid = value == "o"

    def __eq__(self, bid2) -> bool:
        return self.raw == bid2.raw

    def __hash__(self):
        return hash(self.raw)

    def __lt__(self, bid2) -> bool:
        if self.level == bid2.level:
            return self.suit < bid2.suit
        else:
            return self.level < bid2.level

    def __gt__(self, bid2) -> bool:
        if self.level == bid2.level:
            return self.suit > bid2.suit
        else:
            return self.level > bid2.level

    def __le__(self, bid2) -> bool:
        return not self > bid2

    def __ge__(self, bid2) -> bool:
        return not self < bid2

    def bid_match(self, other_bid: Bid) -> bool:
        if self == other_bid or other_bid.any_bid:
            return True
        elif other_bid.suit_code in self.SUIT_CODES_BY_GROUP.keys():
            same_level = self.level == other_bid.level
            suit_is_ok = self.suit_code in self.SUIT_CODES_BY_GROUP[other_bid.suit_code]
            return same_level and suit_is_ok
        else:
            return False

    def first_bid_above(self, for_suit: MetaSuit = None) -> Bid:
        """
        Returns first suit bid higher than self, in given suit if filled, else in closest.
        Returns pass if level 7 is exceeded."""
        suit = for_suit if for_suit else self.suit.next_suit()
        level = self.level + (1 if suit <= self.suit else 0)
        if level <= 7:
            return Bid(str(level) + suit.code)
        else:
            return Bid(PASS)

    def first_bid_above_or_pass(self, suit: MetaSuit) -> Bid:
        """Returns a bid in given suit above self bid, or pass if self suit equals given suit"""
        if suit == self.suit:
            return Bid(PASS)
        else:
            return self.first_bid_above(suit)

    def replace_suit_with(self, suit_code: str) -> Bid:
        """Returns a new bid in which suit code is replaced by given one"""
        if self.level:
            raw_bid = str(self.level) + suit_code
        else:
            raw_bid = self.raw
        return Bid(raw_bid)

    def is_NT(self) -> bool:
        if self.suit:
            return self.suit == MetaSuit.NO_TRUMP
        else:
            return False

    @staticmethod
    def valid_raw_bid(value: str) -> bool:
        bid = Bid(value)
        if bid.a_special or bid.any_bid:
            return True
        if bid.level not in range(1, 8):
            return False
        return bid.suit or bid.a_symbol

    @staticmethod
    def game_bid(suit: MetaSuit) -> Bid:
        """Returns bid for game (manche) in given suit or no_trump"""
        return Bid(str(suit.game_level()) + suit.code)

    @staticmethod
    def highest_level(points: int) -> int:
        """Returns highest level of bid allowed for given points of the camp"""
        if points < 20:
            return 0
        elif points > 40:
            return 7
        else:
            return _POINTS_TABLE[points]


class Forcing(Enum):
    ONCE = "forcing"
    ROUND = "manche"
    AUTO = "autoforcing"
    PASS = "passe"

    @staticmethod
    def from_value(value: str) -> Forcing | None:
        for item in Forcing:
            if item.value == value:
                return item
        return None

    def __repr__(self) -> str:
        match self:
            case self.ONCE:
                return "forcing pour un tour"
            case self.ROUND:
                return "forcing de manche"
            case self.AUTO:
                return "forcing et autoforcing"
            case self.PASS:
                return "forcing passe"


class Family(Enum):
    BICOL_OPEN = "Bicolore de l'ouvreur"
    BICOL_INTERV = "Bicolore naturel du camp de l'intervention"
    MICHAEL = "Michael's cuebid précisé"
    BICOL_N4 = "Intervention bicolore du N°4 par cuebid"
    DRURY = "Drury"
    RUBEN = "Rubensohl"

    @staticmethod
    def is_prefix_of(value: str) -> bool:
        for family in Family:
            if value.startswith(family.name):
                return True
        return False


class SuitsToStop(Enum):
    OPP = "opp"
    UNNAMED = "unnamed"

    @staticmethod
    def from_value(value: str) -> SuitsToStop | None:
        for item in SuitsToStop:
            if item.value == value:
                return item
        return None


# Nbr of points to allow a bid at a given level
_POINTS_TABLE = {
    20: 1,
    21: 1,
    22: 1,
    23: 2,
    24: 2,
    25: 3,
    26: 3,
    27: 4,
    28: 4,
    29: 4,
    30: 5,
    31: 5,
    32: 5,
    33: 6,
    34: 6,
    35: 6,
    36: 6,
    37: 7,
    38: 7,
    39: 7,
    40: 7,
}
