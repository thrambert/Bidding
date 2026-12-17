from __future__ import annotations

from enum import Enum

from bridgebots import Rank

from bidding.bids.bid_senses import BidSense
from bidding.bids.bids import Bid, Camp, Forcing, SpecialBid
from bidding.bids.hands import MetaSuit, RichHand
from bidding.bids.hazes import Fit

_BLACKWOOD_ANSWER = [
    "5T",
    "5K",
    "5C",
    "5P",
]


class Control:
    """
    This class is related to a camp. It determines the next control bid to make, and tells
    whether the camp has all controls or is missing one.

    Properties
    camp:               Camp of players who are in a control bids sequence.
    get_all:            True if the camp has all controls.
    trump_set:          Set containing trump suit code or empty if players are not fitted.
    declared_ctrls:     Suit codes for which a control has been declared by the camp.
    done_ctrl_bids:     Control bids made by the camp, in bidding order.
    first_ctrl_floor:   Max(3C, last normal bid before the first control bid).
    """

    def __init__(self, camp: Camp, declared_ctrls: set[str], trump: MetaSuit = None):
        self.camp = camp
        self.get_all = False
        self.trump_set = {trump.code} if trump else set()
        self.declared_ctrls = set(declared_ctrls)  # make a copy
        self.done_ctrl_bids: list[Bid] = []
        self.first_ctrl_floor: Bid | None = None

    def next(self, last_normal_bid: Bid, hand_ctrls: set[str]) -> Bid | None:
        """
        Returns next control Bid, or None if player has no more control to declare,
        which means the camp has all controls or is missing a control.
        """
        if self._ctrls_are_missing(hand_ctrls):
            return None

        known_ctrls = self.declared_ctrls | self.trump_set
        if hand_ctrls | known_ctrls == set(MetaSuit.four_suit_codes()):
            self.get_all = True
            return None
        else:
            new_ctrl = self._new_ctrl(last_normal_bid, hand_ctrls - known_ctrls)
            if new_ctrl and not self.done_ctrl_bids:
                self.first_ctrl_floor = max(last_normal_bid, Bid("3C"))
            self._update_ctrls(new_ctrl)
            return new_ctrl

    def _new_ctrl(self, last_normal_bid: Bid, hand_ctrls_to_declare: set) -> Bid | None:
        suits_to_declare = sorted([MetaSuit.from_code(c) for c in hand_ctrls_to_declare])
        previous_bid = last_normal_bid if last_normal_bid > Bid("3C") else Bid("3C")
        for suit in suits_to_declare:
            if suit > previous_bid.suit:
                return Bid(str(previous_bid.level) + suit.code)
        for suit in suits_to_declare:
            if suit <= previous_bid.suit:
                return Bid(str(1 + previous_bid.level) + suit.code)
        return None

    def _ctrls_are_missing(self, hand_ctrls: set[str]) -> bool:
        """Returns True if partner skipped a ctrl that the player does not have."""
        if not self.done_ctrl_bids:
            return False
        if len(self.done_ctrl_bids) >= 2:
            previous_bid = self.done_ctrl_bids[-2]
        else:
            previous_bid = self.first_ctrl_floor
        known_ctrls = hand_ctrls | self.trump_set
        skipped_bid = previous_bid.first_bid_above()
        while skipped_bid < self.done_ctrl_bids[-1]:
            if skipped_bid.suit_code not in known_ctrls:
                return True
            skipped_bid = skipped_bid.first_bid_above()
        return False

    def _update_ctrls(self, bid: Bid):
        if bid:
            self.declared_ctrls.add(bid.suit_code)
            self.done_ctrl_bids.append(bid)


class Slam:
    """
    This class concerns players of the same camp who envisage a slam (chelem)
    using a suit as trump.
    It calculates next bid to make by this camp, considering that opposit camp
    IS PASSING.

    Properties
    camp:                Camp of players who envisage a slam.
    trump:               Trump suit for which camp players are fitted.
    trumps_count:        Number of trump cards the camp has.
    camp_points:         Min HLD points for camp.
    last_normal_bid:     Last bid made which was not a special one (X, XX, passe).
    stage:               Stage in blackwood process.
    """

    class Stage(Enum):
        CTRLS = 0
        KEYS_ASK = (1,)
        KEYS_R = (2,)  # response
        QUEEN_ASK = (3,)
        QUEEN_R = (4,)  # response
        STOP = 5

    def __init__(self, camp: Camp, fit: Fit, pts: int, ctrls: set):
        """
        Args
        camp: camp the player belongs to,
        fit: camp fit,
        pts: camp min points count,
        ctrls: Suit codes that the camp has already declared as control.
        """
        self.camp = camp
        self.trump = fit.suit
        self.trumps_count = fit.length
        self.camp_points = pts
        self.stage = self.Stage.CTRLS
        self.control = Control(camp, ctrls, fit.suit)

    def next_bid(self, hand: RichHand, partner_bid: Bid, last_normal_bid: Bid) -> BidSense:
        self.last_normal_bid = last_normal_bid
        if partner_bid.raw == "4SA":
            self.stage = self.Stage.KEYS_ASK
        elif self.stage in (self.Stage.KEYS_ASK, self.Stage.KEYS_R):
            # Partner may be a human player, who does not follow blackwood sequence.
            if partner_bid.raw not in _BLACKWOOD_ANSWER:
                return self._conclude_wo_answer(partner_bid)
            self.stage = self.Stage.KEYS_R
        if self.stage == self.Stage.CTRLS and (ctrl_sense := self._next_control(hand)):
            return ctrl_sense

        match self.stage:
            case self.Stage.STOP:
                return BidSense.passe()
            case self.Stage.KEYS_ASK:
                return self._blackwood_answer(hand)
            case self.Stage.KEYS_R:
                return self._blackwood_redemand(hand, partner_bid)
            case self.Stage.QUEEN_ASK:
                return self._queen_answer(hand, partner_bid)
            case self.Stage.QUEEN_R:
                return self._bid_after_queen_answer(partner_bid)

    def _next_control(self, hand: RichHand) -> BidSense:
        if self.last_normal_bid.level >= 6:
            return self._conclude_at_slam_level()
        ctrl_bid = self.control.next(self.last_normal_bid, hand.controlled_suit_codes())
        if ctrl_bid:
            return BidSense(id=0, raw_bid=ctrl_bid.raw, suit_control=True)
        elif self.control.get_all:
            if self.last_normal_bid < Bid("4SA"):
                self.stage = self.Stage.KEYS_ASK
                return self._blackwood_sense(Bid("4SA"))
            # Too late to ask for keys: without them, no grand slam.
            return self._conclude(min(6, Bid.highest_level(self.camp_points)))
        else:
            self.stage = self.Stage.STOP
            return self._trump_game_retreat()
        return None

    def _conclude_wo_answer(self, partner_bid: Bid) -> BidSense:
        """Partner chose the contract if he bid no trump, else camp plays its trump."""
        if partner_bid.is_NT():
            self.stage = self.Stage.STOP
            return BidSense.passe()
        return self._trump_game_retreat()

    def _conclude_at_slam_level(self) -> BidSense:
        """Searching controls would lead above 7: 6SA is a contract, else bid the slam."""
        if self.last_normal_bid.is_NT():
            self.stage = self.Stage.STOP
            return BidSense.passe()
        return self._conclude(6)

    def _blackwood_sense(self, bid: Bid) -> BidSense:
        """Returns bid sense for blackwood or for its answer"""
        return BidSense(
            id=0,
            raw_bid=bid.raw,
            convention="Blackwood",
            artificial=True,
            forcing=Forcing.ONCE,
        )

    def _queen_quest_sense(self, bid: Bid) -> BidSense:
        """Returns bid sense asking for trump queen, or answering for it"""
        if bid.level == 5 and bid.suit != self.trump:  # The queen is asked at level 5, below trump
            return BidSense(
                id=0,
                raw_bid=bid.raw,
                convention="Blackwood",
                artificial=True,
                forcing=Forcing.ONCE,
                comment="demande au partenaire s'il a la dame d'atout",
            )
        elif bid.suit == self.trump:
            return BidSense(id=0, raw_bid=bid.raw)
        else:
            return BidSense(
                id=0,
                raw_bid=bid.raw,
                convention="Blackwood",
                artificial=True,
            )

    def _blackwood_answer(self, hand: RichHand) -> BidSense:
        self.stage = self.Stage.KEYS_R
        nbr_keys, has_queen = hand.blackwood_keys(self.trump)
        index = 3 if has_queen and nbr_keys == 2 else nbr_keys % 3
        bid = Bid(_BLACKWOOD_ANSWER[index])
        if bid <= self.last_normal_bid:
            return BidSense.passe()  # An opponent bid above 4SA
        return self._blackwood_sense(bid)

    def _blackwood_redemand(self, hand: RichHand, partner_bid: Bid) -> BidSense:
        camp_nbr_keys, camp_has_queen = self._get_camp_keys(hand, partner_bid.raw)
        if camp_nbr_keys <= 3:
            return self._trump_game_retreat()
        elif camp_nbr_keys == 5 or self.trumps_count >= 9 or camp_has_queen:
            # Keys are sufficient: small slam whatever points are. Grand slam requires 5 keys.
            grand_slam = camp_nbr_keys == 5 and Bid.highest_level(self.camp_points) == 7
            return self._conclude(7 if grand_slam else 6)
        else:
            return self._ask_for_queen(partner_bid)

    def _ask_for_queen(self, partner_bid: Bid) -> BidSense:
        """Asks for trump queen, or doubles if an opponent bid after partner's answer."""
        if self.last_normal_bid != partner_bid:
            self.stage = self.Stage.STOP
            return BidSense(id=0, raw_bid=SpecialBid.X.code, forcing=Forcing.PASS)
        next_bid = partner_bid.first_bid_above()
        if next_bid.suit == self.trump:
            next_bid = next_bid.first_bid_above()
        if next_bid.suit < self.trump:
            self.stage = self.Stage.QUEEN_ASK
            return self._queen_quest_sense(next_bid)
        else:
            return self._trump_game_retreat()

    def _queen_answer(self, hand: RichHand, partner_bid: Bid) -> BidSense:
        """
        In case player has trump queen, this function returns most economical
        king suit below trump if any, else small slam.
        When player does not have trump queen, this function returns a bid on
        trump at minimum level.
        See SEF page 65.
        """
        self.stage = self.Stage.QUEEN_R
        if hand.has_queen(self.trump):
            king_suit_code = self._get_king_suit_below_trump(hand)
            answer_suit_code = king_suit_code if king_suit_code else self.trump.code
            bid = Bid("6" + answer_suit_code)
        else:
            bid = partner_bid.first_bid_above_or_pass(self.trump)
        return self._queen_quest_sense(bid)

    def _bid_after_queen_answer(self, partner_bid: Bid) -> BidSense:
        """Queen is asked with 4 keys only: one is missing, hence no grand slam."""
        self.stage = self.Stage.STOP
        partner_has_a_king = partner_bid.level == 6 and partner_bid.suit != self.trump
        return self._conclude(6) if partner_has_a_king else BidSense.passe()

    def _trump_game_retreat(self) -> BidSense:
        """Returns bid for game (manche) or just higher if game bid is exceeded"""
        return self._conclude(self.trump.game_level())

    def _conclude(self, level: int) -> BidSense:
        """
        Ends the sequence with a trump bid at given level. If this level is exceeded,
        returns pass when last bid is on trump, else lowest trump bid above it if any.
        """
        self.stage = self.Stage.STOP
        bid = Bid(str(level) + self.trump.code)
        if not bid > self.last_normal_bid:
            bid = self.last_normal_bid.first_bid_above_or_pass(self.trump)
        if bid.level > 7:
            return BidSense.passe()
        return BidSense(id=0, raw_bid=bid.raw, forcing=Forcing.PASS)

    def _get_camp_keys(self, hand: RichHand, partner_raw_bid: str) -> tuple:
        """Returns (camp nbr of keys, True if the camp has trump queen else False)"""
        player_keys, player_queen = hand.blackwood_keys(self.trump)
        partner_queen = _BLACKWOOD_ANSWER.index(partner_raw_bid) == 3
        partner_keys = 2 if partner_queen else _BLACKWOOD_ANSWER.index(partner_raw_bid)
        partner_keys += 3 if player_keys + partner_keys < 3 else 0
        return (player_keys + partner_keys, player_queen or partner_queen)

    def _get_king_suit_below_trump(self, hand: RichHand) -> str:
        """
        Returns lowest suit code having a king, or "" if none. Suits above trump are
        ignored, as they would prevent from stopping at small slam.
        """
        king_suits = [s for s in hand.get_suits_having(Rank.KING) if s < self.trump]
        return min(king_suits).code if king_suits else ""
