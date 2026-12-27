"""This module contains the main window, where the human player bids against the engine."""

import logging

from bridgebots.deal import Deal
from bridgebots.deal_enums import Direction
from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QMainWindow

from bidding.bids.biddings import final_contract, legal_bids
from bidding.bids.bids import Bid
from bidding.bids.coaching import Coaching
from bidding.deals.deal_engines import DealMaker, Vulnerability
from bidding.views.bid_items import bid_text, length_sentence, points_sentence, sense_sentence
from bidding.views.mat_views import DIRECTION_NAMES, MatScene, MatView
from bidding.bids.sequences import BidChaining

logger = logging.getLogger(__name__)


def create_deal(board: int) -> Deal:
    """Returns a random deal, with dealer and vulnerability of given board number (from 1)."""
    index = board - 1
    vulnerability = list(Vulnerability)[(index + index // 4) % 4]
    return DealMaker(Direction(index % 4), vulnerability).create_random()


class PlayWindow(QMainWindow):
    """
    Window of the mat. Human player is South, other players are robots.

    Properties
    scene:          The mat.
    chaining:       Bidding of the current deal.
    coaching:       Theme of the deals and its options, or None if deals are random.

    Signal
    quit_requested: Emitted when the human player wants to go back to the menu.
    """

    quit_requested = pyqtSignal()

    def __init__(self, robot_delay_ms: int = 700):
        super().__init__()
        self._board = 0
        self.chaining: BidChaining | None = None
        self.coaching: Coaching | None = None
        self.scene = MatScene(self)
        self.scene.bid_chosen.connect(self._play_human_bid)
        self.scene.bid_selected.connect(self._show_bid_meaning)
        self.scene.history.player_selected.connect(self._show_selected_lengths)
        self.scene.quit_button.clicked.connect(self._quit)
        self.scene.new_deal_button.clicked.connect(lambda: self.start_deal())
        self.setCentralWidget(MatView(self.scene, self))
        self.resize(round(MatScene.WIDTH), 900)

        self._robot_timer = QTimer(self, singleShot=True, interval=robot_delay_ms)
        self._robot_timer.timeout.connect(self._play_robot_bid)

        shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.New), self)
        shortcut.activated.connect(lambda: self.start_deal())

    def start_session(self, coaching: Coaching | None = None):
        """Starts a first deal of given coaching, or a random one. Next deals will be alike."""
        self._board = 0
        self.coaching = coaching
        self.scene.history.set_theme_text(coaching.theme.text if coaching else "")
        self.start_deal()

    def start_deal(self, deal: Deal | None = None):
        """Starts bidding on given deal, or on a new one: random, or compliant with coaching."""
        self._robot_timer.stop()
        self._board += 1
        deal = deal or self._create_deal()
        self.setWindowTitle(f"Bidding - Donne {self._board}")
        self.chaining = BidChaining(deal)
        self.scene.set_deal(deal)
        self._prepare_next_bid()

    def _create_deal(self) -> Deal:
        return self.coaching.create_deal() if self.coaching else create_deal(self._board)

    def _quit(self):
        self._robot_timer.stop()
        self.quit_requested.emit()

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
        if self.coaching and self.coaching.must_pass(player, self.chaining.raw_bids):
            sense = self.chaining.play_robot_pass()
        else:
            sense = self.chaining.play_robot_bid()
        self.scene.add_bid(player, Bid(sense.raw_bid))
        self._show_selected_lengths()
        self._prepare_next_bid()

    def _play_human_bid(self, bid: Bid):
        self.chaining.play_human_bid(bid.raw)
        self.scene.add_bid(MatScene.HUMAN, bid)
        self._show_selected_lengths()
        self._prepare_next_bid()

    def _show_bid_meaning(self, bid: Bid):
        """Shows what the bid selected by the human player would mean, if played."""
        sentences, points, sense_text = {}, "", ""
        try:
            sense, distribution, zone = self.chaining.preview_human_bid(bid.raw)
        except Exception:
            logger.exception("Meaning of bid %s can't be computed", bid.raw)
        else:
            sentences = {
                suit: length_sentence(*spread) for suit, spread in (distribution or {}).items()
            }
            points = points_sentence(zone) if zone else ""
            sense_text = sense_sentence(sense)
        self.scene.show_bid_meaning(bid, sentences, points, sense_text)

    def _show_selected_lengths(self):
        """Shows suit lengths, points and sense of the last bid of the selected player."""
        history = self.scene.history
        distribution = zone = sense = None
        if self.chaining and history.selected_bid():
            distribution = self.chaining.cards_distribution(history.selected_player)
            zone = self.chaining.points(history.selected_player)
            sense = self.chaining.last_sense(history.selected_player)
        sentences = {
            suit: length_sentence(*spread) for suit, spread in (distribution or {}).items()
        }
        history.set_suit_bands(sentences)
        history.set_points_band(points_sentence(zone) if zone else "")
        history.set_sense_band(sense_sentence(sense) if sense else "")
        history.set_sense_id(sense.id if sense else None)

    def _result_text(self) -> str:
        contract = final_contract(self.chaining.raw_bids)
        if contract is None:
            return "Passe général"
        bid, double, turns = contract
        declarer = self.chaining.deal.dealer.offset(turns)
        return f"Contrat : {bid_text(bid)} {double}".rstrip() + f" par {DIRECTION_NAMES[declarer]}"
