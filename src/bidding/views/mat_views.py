"""This module represents the bridge table: mat, players, their bids and the human hand."""

from bridgebots.deal import Deal
from bridgebots.deal_enums import Direction
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsObject, QGraphicsScene, QGraphicsView

from bidding.bids.bids import Bid
from bidding.views.bid_items import BiddingBoxItem, BidRowItem, draw_text
from bidding.views.card_items import HandFanItem

DIRECTION_NAMES = {
    Direction.NORTH: "Nord",
    Direction.EAST: "Est",
    Direction.SOUTH: "Sud",
    Direction.WEST: "Ouest",
}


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


class MatScene(QGraphicsScene):
    """
    The mat: bids are laid in front of each player, the bidding box is in the center, and
    the hand of the human player is at the bottom.

    Signal
    bid_chosen:     Emitted with the Bid chosen by the human player.
    """

    bid_chosen = pyqtSignal(object)

    WIDTH, HEIGHT = 1200, 860
    HUMAN = Direction.SOUTH
    _SEATS = {
        Direction.NORTH: QPointF(600, 18),
        Direction.EAST: QPointF(1015, 235),
        Direction.SOUTH: QPointF(600, 552),
        Direction.WEST: QPointF(185, 235),
    }
    _ROWS = {
        Direction.NORTH: QPointF(600, 58),
        Direction.EAST: QPointF(1015, 275),
        Direction.SOUTH: QPointF(600, 460),
        Direction.WEST: QPointF(185, 275),
    }
    _BOX_TOP = 170
    _FAN_TOP = 620

    def __init__(self, parent=None):
        super().__init__(0, 0, self.WIDTH, self.HEIGHT, parent)
        self.seats = {d: SeatItem(d) for d in Direction}
        self.bid_rows = {d: BidRowItem() for d in Direction}
        for direction in Direction:
            self.seats[direction].setPos(self._SEATS[direction])
            self.bid_rows[direction].setPos(self._ROWS[direction])
            self.addItem(self.seats[direction])
            self.addItem(self.bid_rows[direction])

        self.bidding_box = BiddingBoxItem()
        self.bidding_box.setPos((self.WIDTH - BiddingBoxItem.WIDTH) / 2, self._BOX_TOP)
        self.bidding_box.bid_chosen.connect(self.bid_chosen)
        self.addItem(self.bidding_box)
        self.fan: HandFanItem | None = None
        self._message = ""

    def set_deal(self, deal: Deal):
        """Clears the table, then shows the new hand of the human player."""
        for direction in Direction:
            self.bid_rows[direction].clear()
            self.seats[direction].set_status(
                deal.is_vulnerable(direction), direction == deal.dealer
            )
        if self.fan:
            self.removeItem(self.fan)
        self.fan = HandFanItem(deal.hands[self.HUMAN])
        self.fan.setPos(self.WIDTH / 2, self._FAN_TOP)
        self.addItem(self.fan)
        self._set_message("")

    def add_bid(self, direction: Direction, bid: Bid, animated: bool = True):
        self.bid_rows[direction].add_bid(bid, animated)

    def set_current_player(self, direction: Direction | None):
        for seat_direction, seat in self.seats.items():
            seat.set_active(seat_direction == direction)

    def ask_human_bid(self, legal_raw_bids: set[str]):
        self.bidding_box.set_legal_bids(legal_raw_bids)

    def block_human_bid(self):
        self.bidding_box.set_legal_bids(set())

    def show_result(self, text: str):
        """Replaces the bidding box by given text."""
        self.set_current_player(None)
        self.block_human_bid()
        self._set_message(text)

    def drawBackground(self, painter: QPainter, rect: QRectF):
        gradient = QRadialGradient(QPointF(self.WIDTH / 2, self.HEIGHT * 0.4), 800)
        gradient.setColorAt(0, QColor("#2f8a5b"))
        gradient.setColorAt(1, QColor("#14492f"))
        painter.fillRect(rect, gradient)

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
        self.setMinimumSize(720, 516)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def _fit(self):
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
