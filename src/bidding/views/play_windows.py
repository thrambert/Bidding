"""This module contains the main window, where the human player bids against the engine."""

from bridgebots.deal import Deal
from bridgebots.deal_enums import Direction
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QMainWindow

from bidding.bids.auctions import final_contract, legal_bids
from bidding.bids.bids import Bid
from bidding.deals.deal_engines import DealMaker, Vulnerability
from bidding.views.bid_items import bid_text
from bidding.views.mat_views import DIRECTION_NAMES, MatScene, MatView
from bidding.views.mats import BidChaining


def create_deal(board: int) -> Deal:
    """Returns a random deal, with dealer and vulnerability of given board number (from 1)."""
    index = board - 1
    vulnerability = list(Vulnerability)[(index + index // 4) % 4]
    return DealMaker(Direction(index % 4), vulnerability).create_random()


class PlayWindow(QMainWindow):
    """
    Main window. Human player is South, other players are robots.

    Properties
    scene:          The mat.
    chaining:       Bidding of the current deal.
    """

    def __init__(self, robot_delay_ms: int = 700):
        super().__init__()
        self._board = 0
        self.chaining: BidChaining | None = None
        self.scene = MatScene(self)
        self.scene.bid_chosen.connect(self._play_human_bid)
        self.setCentralWidget(MatView(self.scene, self))
        self.resize(1200, 900)

        self._robot_timer = QTimer(self, singleShot=True, interval=robot_delay_ms)
        self._robot_timer.timeout.connect(self._play_robot_bid)

        new_deal = self.addToolBar("Jeu").addAction("Nouvelle donne")
        new_deal.setShortcut(QKeySequence.StandardKey.New)
        new_deal.triggered.connect(lambda: self.start_deal())

    def start_deal(self, deal: Deal | None = None):
        """Starts bidding on given deal, or on a random one."""
        self._robot_timer.stop()
        self._board += 1
        deal = deal or create_deal(self._board)
        self.setWindowTitle(f"Bidding - Donne {self._board}")
        self.chaining = BidChaining(deal)
        self.scene.set_deal(deal)
        self._prepare_next_bid()

    def _prepare_next_bid(self):
        self.scene.block_human_bid()
        if self.chaining.completed():
            self.scene.show_result(self._result_text())
            return
        player = self.chaining.current_player
        self.scene.set_current_player(player)
        if player == MatScene.HUMAN:
            self.scene.ask_human_bid(legal_bids(self.chaining.raw_bids))
        else:
            self._robot_timer.start()

    def _play_robot_bid(self):
        player = self.chaining.current_player
        sense = self.chaining.play_robot_bid()
        self.scene.add_bid(player, Bid(sense.raw_bid))
        self._prepare_next_bid()

    def _play_human_bid(self, bid: Bid):
        self.chaining.play_human_bid(bid.raw)
        self.scene.add_bid(MatScene.HUMAN, bid)
        self._prepare_next_bid()

    def _result_text(self) -> str:
        contract = final_contract(self.chaining.raw_bids)
        if contract is None:
            return "Passe général"
        bid, double, turns = contract
        declarer = self.chaining.deal.dealer.offset(turns)
        return f"Contrat : {bid_text(bid)} {double}".rstrip() + f" par {DIRECTION_NAMES[declarer]}"
