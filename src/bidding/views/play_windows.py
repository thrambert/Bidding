"""This module contains the main window, where the human player bids against the engine."""

import logging

from bridgebots.deal import Deal
from bridgebots.deal_enums import Direction
from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QMainWindow

from bidding.bids.bid_senses import BidSense
from bidding.bids.biddings import final_contract, legal_bids
from bidding.bids.bids import Bid
from bidding.bids.coaching import Coaching
from bidding.bids.hands import MetaSuit
from bidding.bids.sequences import BidChaining, BidDescription
from bidding.deals.deal_engines import DealMaker, Vulnerability
from bidding.views.bid_items import bid_text, length_sentence, points_sentence, sense_sentence
from bidding.views.mat_views import DIRECTION_NAMES, MatScene, MatView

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
    seen_sense_ids: Last sense id of the human player in each deal of the current coaching.
    played_deals:   Number of deals whose bidding was completed in the current coaching.
    perfect_deals:  Number of these deals in which the human player made no incorrect bid.

    Signal
    quit_requested: Emitted when the human player wants to go back to the menu.
    """

    quit_requested = pyqtSignal()

    def __init__(self, robot_delay_ms: int = 700):
        super().__init__()
        self._board = 0
        self.chaining: BidChaining | None = None
        self.coaching: Coaching | None = None
        self.seen_sense_ids: set[int] = set()
        self.played_deals = 0
        self.perfect_deals = 0
        # First incorrect bid of the human player, and the one a robot would have made
        self._first_mistake: tuple[Bid, BidSense] | None = None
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
        self.chaining = None
        self.coaching = coaching
        self.seen_sense_ids.clear()
        self.played_deals = 0
        self.perfect_deals = 0
        self._show_results()
        self.scene.show_meanings(coaching is None or coaching.show_meanings)
        self.scene.history.set_theme_text(coaching.theme.text if coaching else "")
        self.start_deal()

    def start_deal(self, deal: Deal | None = None):
        """Starts bidding on given deal, or on a new one: random, or compliant with coaching."""
        self._robot_timer.stop()
        self._remember_sense()
        self._board += 1
        self._first_mistake = None
        deal = deal or self._create_deal()
        self.setWindowTitle(f"Bidding - Donne {self._board}")
        self.chaining = BidChaining(deal)
        self.scene.set_deal(deal)
        self._prepare_next_bid()

    def _create_deal(self) -> Deal:
        """With coaching, senses already seen are avoided, until there is no other one."""
        if not self.coaching:
            return create_deal(self._board)
        deal = self.coaching.create_deal(self.seen_sense_ids)
        if deal is None:
            logger.info("Theme %s is exhausted: it starts again", self.coaching.theme.name)
            self.seen_sense_ids.clear()
            deal = self.coaching.create_deal()
        return deal

    def _remember_sense(self):
        """Stores last sense id of the human player in current deal, even if not completed."""
        if self.coaching and self.chaining:
            sense_id = self.chaining.last_sense_id(MatScene.HUMAN)
            if sense_id is not None:
                self.seen_sense_ids.add(sense_id)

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
        self._count_completed_deal()
        self._show_selected_lengths()
        self._prepare_next_bid()

    def _play_human_bid(self, bid: Bid):
        """
        With coaching, first bid which differs from the one of a robot is kept in memory,
        unless the latter has no documented sense (id 0): then any bid is accepted.
        """
        best = self.chaining.best_human_bid() if self.coaching else None
        self.chaining.play_human_bid(bid.raw)
        self.scene.add_bid(MatScene.HUMAN, bid)
        if best and best.id and best.raw_bid != bid.raw and not self._first_mistake:
            self._first_mistake = bid, best
        self._count_completed_deal()
        self._show_selected_lengths()
        self._prepare_next_bid()

    def _count_completed_deal(self):
        """
        To call after each bid: with coaching, if it was the last one, updates results and
        shows the best bid instead of the first mistake, or congratulations if there is none.
        """
        if self.coaching and self.chaining.completed():
            self.played_deals += 1
            self.perfect_deals += self._first_mistake is None
            self._show_results()
            if self._first_mistake:
                self.scene.history.set_advice(*self._first_mistake)
            else:
                self.scene.history.congratulate()

    def _show_results(self):
        texts = []
        if self.coaching:
            rate = "–"
            if self.played_deals:
                rate = f"{round(100 * self.perfect_deals / self.played_deals)} %"
            texts = [f"Donnes jouées : {self.played_deals}", f"Taux de réussite : {rate}"]
        self.scene.history.set_result_texts(texts)

    def _show_bid_meaning(self, bid: Bid):
        """Shows what the bid selected by the human player would mean, if played."""
        texts = {}, "", ""
        try:
            texts = self._description_texts(self.chaining.preview_human_bid(bid.raw))
        except Exception:
            logger.exception("Meaning of bid %s can't be computed", bid.raw)
        self.scene.show_bid_meaning(bid, *texts)

    @staticmethod
    def _description_texts(description: BidDescription) -> tuple[dict[MetaSuit, str], str, str]:
        """Returns sentences on suit lengths, points and sense, to show in a popup."""
        sense, distribution, zone = description
        sentences = {
            suit: length_sentence(*spread) for suit, spread in (distribution or {}).items()
        }
        return sentences, points_sentence(zone) if zone else "", sense_sentence(sense)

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
