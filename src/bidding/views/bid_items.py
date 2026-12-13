"""This module represents bidding cards: bids made by players, and the bidding box."""

from PyQt6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsObject

from bidding.bids.bids import PASS, Bid, SpecialBid
from bidding.bids.hands import MetaSuit

FONT_FAMILY = "Helvetica Neue"

_SUIT_STYLES = {
    MetaSuit.CLUBS: ("♣", "#1d7a3a"),
    MetaSuit.DIAMONDS: ("♦", "#e07b00"),
    MetaSuit.HEARTS: ("♥", "#d0202a"),
    MetaSuit.SPADES: ("♠", "#1c3f94"),
    MetaSuit.NO_TRUMP: ("SA", "#333333"),
}
_SPECIAL_STYLES = {
    PASS: ("Passe", "#2e8b57"),
    SpecialBid.X.code: ("X", "#c62828"),
    SpecialBid.XX.code: ("XX", "#1a4fa3"),
}


def bid_text(bid: Bid) -> str:
    """Returns text to display for a bid. Example: 2♥"""
    if bid.a_special:
        return _SPECIAL_STYLES[bid.raw][0]
    return f"{bid.level}{_SUIT_STYLES[bid.suit][0]}"


def draw_text(painter: QPainter, rect: QRectF, text: str, color: str, size: int, bold=True):
    font = QFont(FONT_FAMILY)
    font.setPixelSize(size)
    font.setBold(bold)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


class _BidItem(QGraphicsObject):
    """Base class of a card showing a bid. Origin of the item is the top left corner."""

    def __init__(self, bid: Bid, width: float, height: float, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.bid = bid
        self._rect = QRectF(0, 0, width, height)

    def boundingRect(self) -> QRectF:
        return self._rect.adjusted(-2, -2, 2, 2)

    def _draw(self, painter: QPainter, text_rect: QRectF, size: int, border: QPen):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.bid.a_special:
            background, color = _SPECIAL_STYLES[self.bid.raw][1], "white"
        else:
            background, color = "white", _SUIT_STYLES[self.bid.suit][1]
        painter.setPen(border)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(self._rect, 6, 6)
        draw_text(painter, text_rect, bid_text(self.bid), color, size)


class BidCardItem(_BidItem):
    """A bid made by a player, laid on the mat."""

    WIDTH, HEIGHT = 58, 80
    VISIBLE_WIDTH = 46  # Part which remains visible when next bid is laid over

    def __init__(self, bid: Bid, parent: QGraphicsItem | None = None):
        super().__init__(bid, self.WIDTH, self.HEIGHT, parent)

    def paint(self, painter: QPainter, option, widget=None):
        size = 15 if self.bid.raw == PASS else 18 if self.bid.is_NT() else 22
        self._draw(painter, QRectF(0, 4, self.VISIBLE_WIDTH, 28), size, QPen(QColor("#555555")))


class BidRowItem(QGraphicsObject):
    """
    Bids made by one player, from left to right, each one partly covering the previous one.
    Origin of the item is the middle of row top edge.
    """

    MAX_WIDTH = 340

    def __init__(self, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemHasNoContents)
        self.items: list[BidCardItem] = []
        self._animations: list[QPropertyAnimation] = []

    def boundingRect(self) -> QRectF:
        return self.childrenBoundingRect()

    def paint(self, painter: QPainter, option, widget=None):
        pass

    def add_bid(self, bid: Bid, animated: bool = True):
        item = BidCardItem(bid, self)
        item.setZValue(len(self.items))
        self.items.append(item)
        item.setPos(self._positions()[-1] + QPointF(0, -40))
        self._move_items(animated)

    def clear(self):
        self._stop_animations()
        for item in self.items:
            item.setParentItem(None)
            if item.scene():
                item.scene().removeItem(item)
        self.items.clear()

    def _positions(self) -> list[QPointF]:
        """Cards are more overlapped when there are too many of them for the row."""
        gaps_count = max(1, len(self.items) - 1)
        gap = min(BidCardItem.VISIBLE_WIDTH, (self.MAX_WIDTH - BidCardItem.WIDTH) / gaps_count)
        width = BidCardItem.WIDTH + gap * (len(self.items) - 1)
        return [QPointF(i * gap - width / 2, 0) for i in range(len(self.items))]

    def _move_items(self, animated: bool):
        self._stop_animations()
        for item, position in zip(self.items, self._positions(), strict=True):
            if not animated:
                item.setPos(position)
                continue
            animation = QPropertyAnimation(item, b"pos", self)
            animation.setDuration(250)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.setEndValue(position)
            animation.start()
            self._animations.append(animation)

    def _stop_animations(self):
        for animation in self._animations:
            animation.stop()
            animation.deleteLater()
        self._animations.clear()


class BidButtonItem(_BidItem):
    """A bid of the bidding box, which can be clicked when it is legal."""

    clicked = pyqtSignal(object)

    def __init__(self, bid: Bid, width: float, height: float, parent: QGraphicsItem | None = None):
        super().__init__(bid, width, height, parent)
        self._hovered = False
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_legal(self, legal: bool):
        self.setEnabled(legal)
        self.setOpacity(1 if legal else 0.22)
        self._hovered = self._hovered and legal
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        border = QPen(QColor("#ffd54f"), 3) if self._hovered else QPen(QColor("#555555"))
        self._draw(painter, self._rect, 18, border)

    def hoverEnterEvent(self, event):
        self._hovered = self.isEnabled()
        self.update()

    def hoverLeaveEvent(self, event):
        self._hovered = False
        self.update()

    def mousePressEvent(self, event):
        # Accepting press is required to receive release.
        event.setAccepted(event.button() == Qt.MouseButton.LeftButton)

    def mouseReleaseEvent(self, event):
        if self._rect.contains(event.pos()):
            self.clicked.emit(self.bid)


class BiddingBoxItem(QGraphicsObject):
    """
    Bidding cards offered to the human player: one column per level, one row per suit,
    and special bids below. Origin of the item is the top left corner.

    Signal
    bid_chosen:     Emitted with the Bid the player clicked on.
    """

    bid_chosen = pyqtSignal(object)

    CELL_WIDTH, CELL_HEIGHT, GAP = 54, 36, 5
    PADDING = 12
    WIDTH = 7 * CELL_WIDTH + 6 * GAP + 2 * PADDING
    HEIGHT = 6 * CELL_HEIGHT + 5 * GAP + 2 * PADDING

    def __init__(self, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.buttons: dict[str, BidButtonItem] = {}
        for row, suit in enumerate(sorted(MetaSuit, key=lambda s: -s.rank)):
            for level in range(1, 8):
                self._add_button(f"{level}{suit.code}", row, level - 1, 1)
        self._add_button(PASS, 5, 0, 3)
        self._add_button(SpecialBid.X.code, 5, 3, 2)
        self._add_button(SpecialBid.XX.code, 5, 5, 2)
        self.set_legal_bids(set())

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self.WIDTH, self.HEIGHT)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.drawRoundedRect(self.boundingRect(), 12, 12)

    def set_legal_bids(self, raw_bids: set[str]):
        """Only given bids can be clicked. An empty set disables the box."""
        for raw_bid, button in self.buttons.items():
            button.set_legal(raw_bid in raw_bids)

    def _add_button(self, raw_bid: str, row: int, column: int, span: int):
        width = span * self.CELL_WIDTH + (span - 1) * self.GAP
        button = BidButtonItem(Bid(raw_bid), width, self.CELL_HEIGHT, self)
        button.setPos(
            self.PADDING + column * (self.CELL_WIDTH + self.GAP),
            self.PADDING + row * (self.CELL_HEIGHT + self.GAP),
        )
        button.clicked.connect(self.bid_chosen)
        self.buttons[raw_bid] = button
