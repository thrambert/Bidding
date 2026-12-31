"""This module contains options chosen by the human player, always South, to train on a theme."""

from collections.abc import Collection
from enum import Enum
from typing import ClassVar

from bridgebots.deal import Deal
from bridgebots.deal_enums import Direction
from pydantic import BaseModel, ConfigDict

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bids import PASS
from bidding.bids.sequences import BidChaining
from bidding.bids.training import State, Theme, TrainingDeal


class Position(Enum):
    """
    Position of the human player in his camp. The opener is the first player of the camp to
    speak: he overcalls if the theme is not on opening side.
    """

    OPENER = ("Ouvreur", "Intervenant", Direction.SOUTH)
    RESPONDER = ("Répondant", "Répondant", Direction.NORTH)

    def __init__(self, opening_text: str, overcall_text: str, first_player: Direction):
        self._opening_text = opening_text
        self._overcall_text = overcall_text
        self._first_player = first_player  # First player of North-South to speak

    def text(self, theme: Theme) -> str:
        return self._opening_text if theme.opening_side else self._overcall_text

    def dealer(self, theme: Theme) -> Direction:
        """Returns first player of North-South, or the opponent just before him."""
        return self._first_player if theme.opening_side else self._first_player.offset(3)


class Coaching(BaseModel):
    """
    Theme and its options. See docs/dev Themes encheres.xlsx.

    Properties
    theme:      Theme of all deals.
    position:   Ignored if theme.may_position is False.
    silent:     True if opponents pass, except to open when the theme requires it. Ignored
                unless theme.opp_can_bid is State.MAYBE: other themes impose it.
    show_meanings: True to show the meaning of bids to the human player while he bids.
    """

    model_config = ConfigDict(frozen=True)

    HUMAN: ClassVar[Direction] = Direction.SOUTH
    MAX_TRIES: ClassVar[int] = 200
    MAX_NEW_SENSE_TRIES: ClassVar[int] = 150  # Lasts 1 to 3 seconds

    theme: Theme
    position: Position = Position.OPENER
    silent: bool = True
    show_meanings: bool = False

    @property
    def dealer(self) -> Direction:
        """Without choice of position, the human player is the responder."""
        position = self.position if self.theme.may_position else Position.RESPONDER
        return position.dealer(self.theme)

    def create_deal(self, excluded_sense_ids: Collection[int] = ()) -> Deal | None:
        """
        Returns a deal in which the last sense id of the human player is not an excluded one,
        if he bids as a robot. Returns None if no such deal is found.
        """
        if not excluded_sense_ids:
            return self._create_any_deal()
        for _ in range(self.MAX_NEW_SENSE_TRIES):
            deal = self._create_any_deal()
            if self.expected_sense_id(deal) not in excluded_sense_ids:
                return deal
        return None

    def expected_sense_id(self, deal: Deal) -> int | None:
        """Returns last sense id, other than 0, of the human player if he bids as a robot."""
        chaining = BidChaining(deal)
        while not chaining.completed():
            if self.must_pass(chaining.current_player, chaining.raw_bids):
                chaining.play_robot_pass()
            else:
                chaining.play_robot_bid()
        return chaining.last_sense_id(self.HUMAN)

    def _create_any_deal(self) -> Deal:
        """If opponents speak, the partner of the opener does not pass in first round."""
        training_deal = TrainingDeal(self.dealer, self.theme)
        deal = training_deal.create()
        if not self._opponents_silent():
            for _ in range(self.MAX_TRIES):
                if self._third_player_bids(deal):
                    break
                deal = training_deal.create()
        return deal

    def must_pass(self, player: Direction, raw_bids: list[str]) -> bool:
        """Returns True if given player has to pass after given bids, whatever his hand is."""
        is_opponent = player in (Direction.EAST, Direction.WEST)
        return is_opponent and self._opponents_silent() and bool(raw_bids)

    def _opponents_silent(self) -> bool:
        if self.theme.opp_can_bid is State.MAYBE:
            return self.silent
        return self.theme.opp_can_bid is State.NO

    @staticmethod
    def _third_player_bids(deal: Deal) -> bool:
        engine = BidEngine()
        senses = [
            engine.provide_legal_bid(deal.hands[deal.dealer.offset(i)], relative_vuln=0)
            for i in range(3)
        ]
        return senses[-1].raw_bid != PASS
