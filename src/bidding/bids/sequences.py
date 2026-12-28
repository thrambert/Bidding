"""
This module manages sequence of bids made during a game.
"""

import logging
from copy import deepcopy

from bridgebots.deal import Deal
from bridgebots.deal_enums import Direction

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bid_histories import BidHistory
from bidding.bids.bid_senses import BidSense
from bidding.bids.biddings import legal_bids
from bidding.bids.bids import PASS
from bidding.bids.hands import MetaSuit, RichHand
from bidding.bids.points import PointZone
from bidding.utils import MyDataException

logger = logging.getLogger(__name__)

BidDescription = tuple[BidSense, dict[MetaSuit, tuple[int, int]] | None, PointZone | None]


class BidChaining:
    """
    This class successively considers player's hand to determine which bid to make.
    It starts from the dealer, then go to the next player in a clockwise
    direction, and stops after 3 passes.

    Properties
    deal:             The given deal.
    current_player:   Current player's direction.
    bid_chain:        Biddings made by each player.
    raw_bids:         All raw bids, in order from the dealer.
    _pass_count:      Number of consecutive pass made in last bids.
    _bid_engine:      Instance of engine class.
    """

    def __init__(self, deal: Deal):
        self.deal = deal
        self.current_player: Direction = deal.dealer
        self.bid_chain: dict[Direction, list[BidSense]] = {d: [] for d in Direction}
        self.raw_bids: list[str] = []
        self._pass_count = 0
        self._bid_engine = BidEngine()

    def run(self, debug: bool):
        """This function is used for test only. In real life, UI will ask for a bid."""
        self._print_header_to_terminal(debug)
        while not self.completed():
            if len(self.raw_bids) > 30:
                raise MyDataException("Too many bids for same deal !")
            player_hand = self.deal.hands[self.current_player]
            bid_sense = self._bid_engine.provide_bid(player_hand, self._relative_vuln())
            self._print_bid_to_terminal(debug, bid_sense)
            self._add_bid(bid_sense)

        self._write_satisfied_rule_ids_in_file()

    def play_robot_bid(self) -> BidSense:
        """Makes engine bid for the current player, then goes to the next one."""
        hand = self.deal.hands[self.current_player]
        bid_sense = self._bid_engine.provide_legal_bid(hand, self._relative_vuln())
        self._add_bid(bid_sense)
        return bid_sense

    def play_robot_pass(self) -> BidSense:
        """Makes the current player pass whatever his hand is, then goes to the next one."""
        return self.play_human_bid(PASS)

    def play_human_bid(self, raw_bid: str) -> BidSense:
        """Records bid chosen by the human player, then goes to the next one."""
        hand = self.deal.hands[self.current_player]
        bid_sense = self._bid_engine.interpret_bid(hand, self._relative_vuln(), raw_bid)
        self._add_bid(bid_sense)
        return bid_sense

    def preview_human_bid(self, raw_bid: str) -> BidDescription:
        """
        Returns sense of given bid of the human player, and the cards distribution and
        points it shows, as if it were played, without playing it.
        """
        engine = deepcopy(self._bid_engine)
        hand = self.deal.hands[self.current_player]
        sense = engine.interpret_bid(hand, self._relative_vuln(), raw_bid)
        return self._describe(engine, sense)

    def best_human_bid(self) -> BidDescription | None:
        """
        Returns the bid a robot would make instead of the human player, described as in
        preview_human_bid, without playing it. Returns None if rules lead to no legal bid:
        the pass a robot makes in this case is not an advice.
        """
        engine = deepcopy(self._bid_engine)
        hand = self.deal.hands[self.current_player]
        try:
            sense = engine.provide_bid(hand, self._relative_vuln())
        except Exception:
            logger.exception("Best bid can't be computed after %s", self.raw_bids)
            return None
        if sense.raw_bid not in legal_bids(self.raw_bids):
            logger.warning("Illegal best bid %s after %s", sense.raw_bid, self.raw_bids)
            return None
        return self._describe(engine, sense)

    def _describe(self, engine: BidEngine, sense: BidSense) -> BidDescription:
        """Returns description of a bid of the current player, already stored in given engine."""
        rank = self._rank(self.raw_bids + [sense.raw_bid], self.current_player)
        if rank is None:
            return sense, None, None
        return sense, engine.haze.cards_distribution(rank), engine.haze.points(rank)

    def _add_bid(self, bid_sense: BidSense):
        self._pass_count = self._pass_count + 1 if bid_sense.raw_bid == PASS else 0
        self.bid_chain[self.current_player].append(bid_sense)
        self.raw_bids.append(bid_sense.raw_bid)
        self.current_player = self.current_player.next()

    def haze_rank(self, direction: Direction) -> int | None:
        """Returns rank of given player in haze, 1 for the opener, or None before opening."""
        return self._rank(self.raw_bids, direction)

    def _rank(self, raw_bids: list[str], direction: Direction) -> int | None:
        """Returns rank of given player after given bids, 1 for the opener, or None."""
        opening = next((i for i, raw_bid in enumerate(raw_bids) if raw_bid != PASS), None)
        if opening is None:
            return None
        opener = self.deal.dealer.offset(opening)
        return next(k + 1 for k in range(4) if opener.offset(k) == direction)

    def cards_distribution(self, direction: Direction) -> dict[MetaSuit, tuple[int, int]] | None:
        """Returns min and max number of cards per suit deduced from bidding, or None."""
        rank = self.haze_rank(direction)
        return None if rank is None else self._bid_engine.haze.cards_distribution(rank)

    def points(self, direction: Direction) -> PointZone | None:
        """Returns zone of points deduced from bidding, or None."""
        rank = self.haze_rank(direction)
        return None if rank is None else self._bid_engine.haze.points(rank)

    def last_sense(self, direction: Direction) -> BidSense | None:
        """Returns sense of the last bid of given player, or None."""
        senses = self.bid_chain[direction]
        return senses[-1] if senses else None

    def completed(self) -> bool:
        dealer_bids = self.bid_chain[self.deal.dealer]
        if len(dealer_bids) == 1 and dealer_bids[0].raw_bid == PASS:
            return self._pass_count == 4
        else:
            return self._pass_count == 3

    def _relative_vuln(self) -> int:
        """returns -1 :unfavorable vulnerability, 0: neutral, 1: favorable."""
        if self.current_player in [Direction.NORTH, Direction.SOUTH]:
            return int(self.deal.ew_vulnerable) - int(self.deal.ns_vulnerable)
        else:
            return int(self.deal.ns_vulnerable) - int(self.deal.ew_vulnerable)

    def _write_satisfied_rule_ids_in_file(self):
        bid_senses = self._get_bid_senses_chronology()
        BidHistory.add_all_in_file(s._rule_id for s in bid_senses if s._rule_id)

    def _get_bid_senses_chronology(self) -> list[BidSense]:
        bid_sense_history = []
        for i in range(0, 10):
            for dir in Direction:
                if i >= len(self.bid_chain[dir]):
                    return bid_sense_history
                bid_sense_history.append(self.bid_chain[dir][i])
        return bid_sense_history

    def _print_header_to_terminal(self, debug: bool):
        if debug:
            print()
            print(self._deal_cards_repr())
            print("=" * 80)

    def _print_bid_to_terminal(self, debug: bool, bid_sense: BidSense):
        if debug:
            id = bid_sense.id
            pbid = "-" if bid_sense.raw_bid == PASS else bid_sense.raw_bid
            print(f"{self.current_player.name:<5}  {pbid:<3}   ", f"sense {id}" if id else "")

    def _deal_cards_repr(self) -> list[str]:
        """Returns list of rich hands repr sorted from North to West"""
        hands = [v for k, v in sorted(self.deal.hands.items(), key=lambda item: item[0])]
        rich_hands_repr = [f"{RichHand(h)}" for h in hands]
        return rich_hands_repr
