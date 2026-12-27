"""This module contains options chosen by the human player, always South, to train on a theme."""

from enum import Enum
from typing import ClassVar

from bridgebots.deal import Deal
from bridgebots.deal_enums import Direction
from pydantic import BaseModel, ConfigDict

from bidding.bids.bid_engines import BidEngine
from bidding.bids.bids import PASS
from bidding.bids.training import Theme, TrainingDeal


class Position(Enum):
    """Position of the human player in his camp, when the theme lets him choose it."""

    OPENER = ("Ouvreur", Direction.SOUTH)
    RESPONDER = ("Répondant", Direction.NORTH)

    def __init__(self, text: str, dealer: Direction):
        self.text = text
        self.dealer = dealer


class Coaching(BaseModel):
    """
    Theme and its options. See docs/dev Themes encheres.xlsx.

    Properties
    theme:      Theme of all deals.
    position:   Ignored if theme.may_position is False.
    silent:     True if opponents pass, except to open when the theme requires it. It can be
                False only if theme.may_silent: other themes are always in opponents silence.
    """

    model_config = ConfigDict(frozen=True)

    MAX_TRIES: ClassVar[int] = 200

    theme: Theme
    position: Position = Position.OPENER
    silent: bool = True

    @property
    def dealer(self) -> Direction:
        """Without choice of position, West opens, then North and South intervene."""
        return self.position.dealer if self.theme.may_position else Direction.WEST

    def create_deal(self) -> Deal:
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
        return self.silent or not self.theme.may_silent

    @staticmethod
    def _third_player_bids(deal: Deal) -> bool:
        engine = BidEngine()
        senses = [
            engine.provide_legal_bid(deal.hands[deal.dealer.offset(i)], relative_vuln=0)
            for i in range(3)
        ]
        return senses[-1].raw_bid != PASS
