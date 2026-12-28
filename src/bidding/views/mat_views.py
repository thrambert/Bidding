"""This module represents the bridge table: mat, players, their bids and the human hand."""

from bridgebots.deal import Deal
from bridgebots.deal_enums import Direction
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsObject, QGraphicsScene, QGraphicsView

from bidding.bids.bids import Bid
from bidding.bids.hands import MetaSuit
from bidding.views.bid_items import (
    DIRECTION_NAMES,
    BestBidPopupItem,
    BiddingBoxItem,
    BiddingHistoryItem,
    BidMeaningPopupItem,
    BidRowItem,
    draw_text,
)
from bidding.views.card_items import HandFanItem


class SeatItem(QGraphicsObject):
    """
    Name of a player, red if vulnerable else white, with a "D" disc for the dealer, and
    a gold border for the player who has to bid. Origin is the middle of top edge.
    """

    WIDTH, HEIGHT = 130, 28

    def __init__(self, direction: Direction, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.direction = direction
        self.vulnerable = False
        self.dealer = False
        self.active = False

    def set_status(self, vulnerable: bool, dealer: bool):
        self.vulnerable = vulnerable
        self.dealer = dealer
        self.update()

    def set_active(self, active: bool):
        self.active = active
        self.update()

    def boundingRect(self) -> QRectF:
        return self._rect().adjusted(-3, -3, 3, 3)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._rect()
        painter.setPen(QPen(QColor("#ffd54f"), 4) if self.active else Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#b3261e" if self.vulnerable else "#eeeeee"))
        painter.drawRoundedRect(rect, 6, 6)
        color = "white" if self.vulnerable else "#222222"
        draw_text(painter, rect, DIRECTION_NAMES[self.direction], color, 15)
        if self.dealer:
            disc = QRectF(rect.left() + 5, rect.top() + 5, 18, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#222222"))
            painter.drawEllipse(disc)
            draw_text(painter, disc, "D", "white", 12)

    def _rect(self) -> QRectF:
        return QRectF(-self.WIDTH / 2, 0, self.WIDTH, self.HEIGHT)


class SquareButtonItem(QGraphicsObject):
    """Square button with rounded corners. Origin is the top left corner."""

    clicked = pyqtSignal()

    SIDE, RADIUS, FONT_SIZE = 72, 10, 13

    def __init__(self, text: str, color: str, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.text = text
        self.color = color
        self._hovered = False
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def boundingRect(self) -> QRectF:
        return self._rect().adjusted(-2, -2, 2, 2)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#ffd54f"), 3) if self._hovered else Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.color))
        painter.drawRoundedRect(self._rect(), self.RADIUS, self.RADIUS)
        draw_text(painter, self._rect(), self.text, "white", self.FONT_SIZE)

    def hoverEnterEvent(self, event):
        self._hovered = True
        self.update()

    def hoverLeaveEvent(self, event):
        self._hovered = False
        self.update()

    def mousePressEvent(self, event):
        # Accepting press is required to receive release.
        event.setAccepted(event.button() == Qt.MouseButton.LeftButton)

    def mouseReleaseEvent(self, event):
        if self._rect().contains(event.pos()):
            self.clicked.emit()

    def _rect(self) -> QRectF:
        return QRectF(0, 0, self.SIDE, self.SIDE)


class MatScene(QGraphicsScene):
    """
    The mat: bids are laid in front of each player, the bidding box is in the center, and
    the hand of the human player is at the bottom. The bidding history is on the right,
    below the buttons to quit and to get a new deal.

    A bid clicked on once in the bidding box is described by a popup below it, once its
    meaning is given by show_bid_meaning. Clicked on again, or announced, it is chosen.

    Signals
    bid_selected:   Emitted with the Bid of the bidding box the human player clicked on once.
    bid_chosen:     Emitted with the Bid chosen by the human player.
    best_bid_closed: Emitted when the human player closes the popup of the best bid.
    """

    bid_selected = pyqtSignal(object)
    bid_chosen = pyqtSignal(object)
    best_bid_closed = pyqtSignal()
    POPUP_GAP = 4  # Between the selected button and the popup

    MAT_WIDTH, HEIGHT = 860, 860
    WIDTH = MAT_WIDTH + BiddingHistoryItem.WIDTH
    HUMAN = Direction.SOUTH
    _SEATS = {
        Direction.NORTH: QPointF(430, 18),
        Direction.EAST: QPointF(745, 235),
        Direction.SOUTH: QPointF(430, 552),
        Direction.WEST: QPointF(115, 235),
    }
    _ROWS = {
        Direction.NORTH: QPointF(430, 58),
        Direction.EAST: QPointF(745, 275),
        Direction.SOUTH: QPointF(430, 460),
        Direction.WEST: QPointF(115, 275),
    }
    _SIDE_ROW_HEIGHT = 320  # East and West bids are laid from top to bottom
    _BOX_TOP = 149
    _FAN_TOP = 620
    _BUTTONS_TOP, _BUTTONS_GAP = 12, 24

    def __init__(self, parent=None):
        super().__init__(0, 0, self.WIDTH, self.HEIGHT, parent)
        self.seats = {d: SeatItem(d) for d in Direction}
        self.bid_rows = {
            d: BidRowItem(self._SIDE_ROW_HEIGHT, vertical=True)
            if d in (Direction.EAST, Direction.WEST)
            else BidRowItem()
            for d in Direction
        }
        for direction in Direction:
            self.seats[direction].setPos(self._SEATS[direction])
            self.bid_rows[direction].setPos(self._ROWS[direction])
            self.addItem(self.seats[direction])
            self.addItem(self.bid_rows[direction])
            self.bid_rows[direction].last_bid_clicked.connect(
                lambda d=direction: self.history.select_player(d)
            )

        self.bidding_box = BiddingBoxItem()
        self.bidding_box.setPos((self.MAT_WIDTH - BiddingBoxItem.WIDTH) / 2, self._BOX_TOP)
        self.bidding_box.bid_selected.connect(self.bid_selected)
        self.bidding_box.bid_chosen.connect(self._choose_bid)
        self.addItem(self.bidding_box)
        self.popup = BidMeaningPopupItem()
        self.popup.announced.connect(self._choose_bid)
        self.popup.closed.connect(self.close_popup)
        self.addItem(self.popup)
        self.best_bid_popup = BestBidPopupItem()
        self.best_bid_popup.announced.connect(self._close_best_bid)
        self.best_bid_popup.closed.connect(self._close_best_bid)
        self.addItem(self.best_bid_popup)
        self.history = BiddingHistoryItem(self.HEIGHT)
        self.history.setPos(self.MAT_WIDTH, 0)
        self.addItem(self.history)
        self.quit_button = SquareButtonItem("Quitter", "#b3261e")
        self.new_deal_button = SquareButtonItem("Nouvelle\ndonne", "#2e8b57")
        side, gap = SquareButtonItem.SIDE, self._BUTTONS_GAP
        left = self.MAT_WIDTH + (BiddingHistoryItem.WIDTH - 2 * side - gap) / 2
        for index, button in enumerate((self.new_deal_button, self.quit_button)):
            button.setPos(left + index * (side + gap), self._BUTTONS_TOP)
            self.addItem(button)
        self.fan: HandFanItem | None = None
        self._message = ""

    def set_deal(self, deal: Deal):
        """Clears the table, then shows the new hand of the human player."""
        self.best_bid_popup.setVisible(False)
        for direction in Direction:
            self.bid_rows[direction].clear()
            self.seats[direction].set_status(
                deal.is_vulnerable(direction), direction == deal.dealer
            )
        self.history.set_dealer(deal.dealer)
        self.history.set_vulnerable({d for d in Direction if deal.is_vulnerable(d)})
        if self.fan:
            self.removeItem(self.fan)
        self.fan = HandFanItem(deal.hands[self.HUMAN])
        self.fan.setPos(self.MAT_WIDTH / 2, self._FAN_TOP)
        self.addItem(self.fan)
        self._set_message("")

    def add_bid(self, direction: Direction, bid: Bid, animated: bool = True):
        self.bid_rows[direction].add_bid(bid, animated)
        self.history.add_bid(bid)

    def set_current_player(self, direction: Direction | None):
        for seat_direction, seat in self.seats.items():
            seat.set_active(seat_direction == direction)

    def ask_human_bid(self, legal_raw_bids: set[str]):
        self.bidding_box.set_legal_bids(legal_raw_bids)

    def block_human_bid(self):
        self.close_popup()
        self.bidding_box.set_legal_bids(set())

    def show_bid_meaning(
        self, bid: Bid, suit_sentences: dict[MetaSuit, str], points_text: str, sense_text: str
    ):
        """Shows meaning of given bid in a popup below its button, inside the mat."""
        self.popup.set_meaning(bid, suit_sentences, points_text, sense_text)
        button = self.bidding_box.buttons[bid.raw].sceneBoundingRect()
        width = self.popup.boundingRect().width()
        margin = self.POPUP_GAP
        left = min(max(button.center().x() - width / 2, margin), self.MAT_WIDTH - width - margin)
        self.popup.setPos(left, button.bottom() + self.POPUP_GAP)
        self.popup.setVisible(True)

    def close_popup(self):
        """Hides the popup and unselects the bid of the bidding box."""
        self.popup.setVisible(False)
        self.bidding_box.select(None)

    def show_best_bid(
        self, bid: Bid, suit_sentences: dict[MetaSuit, str], points_text: str, sense_text: str
    ):
        """Shows the bid a robot would have made, in a popup centered on the bidding box."""
        self.best_bid_popup.set_meaning(bid, suit_sentences, points_text, sense_text)
        center = self.bidding_box.sceneBoundingRect().center()
        self.best_bid_popup.setPos(center - self.best_bid_popup.boundingRect().center())
        self.best_bid_popup.setVisible(True)

    def _close_best_bid(self):
        self.best_bid_popup.setVisible(False)
        self.best_bid_closed.emit()

    def _choose_bid(self, bid: Bid):
        self.close_popup()
        self.bid_chosen.emit(bid)

    def show_result(self, text: str):
        """Replaces the bidding box by given text."""
        self.set_current_player(None)
        self.block_human_bid()
        self._set_message(text)

    def drawBackground(self, painter: QPainter, rect: QRectF):
        gradient = QRadialGradient(QPointF(self.MAT_WIDTH / 2, self.HEIGHT * 0.4), 800)
        gradient.setColorAt(0, QColor("#2f8a5b"))
        gradient.setColorAt(1, QColor("#14492f"))
        painter.fillRect(rect, gradient)
        # Margins left by the view around the scene must be black beside the history.
        right = max(rect.right(), self.MAT_WIDTH)
        painter.fillRect(
            QRectF(QPointF(self.MAT_WIDTH, rect.top()), QPointF(right, rect.bottom())),
            QColor("black"),
        )

    def drawForeground(self, painter: QPainter, rect: QRectF):
        if self._message:
            box = self.bidding_box.sceneBoundingRect()
            draw_text(painter, box, self._message, "white", 30)

    def _set_message(self, text: str):
        self._message = text
        self.bidding_box.setVisible(not text)
        self.update()


class MatView(QGraphicsView):
    """View which always shows the whole mat, whatever the window size is."""

    def __init__(self, scene: MatScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setMinimumSize(732, 516)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def _fit(self):
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
