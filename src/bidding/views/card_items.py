"""This module represents playing cards held by a player."""

from math import ceil

from bridgebots.deal import Card, PlayerHand
from bridgebots.deal_enums import Suit
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QPainter, QPainterPath
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsObject

from bidding.views.card_pixmaps import CardPixmaps


class CardItem(QGraphicsItem):
    """
    A playing card, which is raised when mouse is over it.
    Origin of the item is the middle of card top edge.
    """

    WIDTH, HEIGHT = 120, 186
    RAISE = 22

    def __init__(self, card: Card, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.card = card
        self._raised = False
        self.setAcceptHoverEvents(True)

    def boundingRect(self) -> QRectF:
        return QRectF(-self.WIDTH / 2, -self.RAISE, self.WIDTH, self.HEIGHT + self.RAISE)

    def shape(self) -> QPainterPath:
        # Raised card keeps its initial bottom, else it would flicker under the mouse.
        path = QPainterPath()
        path.addRect(self.boundingRect() if self._raised else self._card_rect())
        return path

    def paint(self, painter: QPainter, option, widget=None):
        scale = option.levelOfDetailFromTransform(painter.worldTransform())
        ratio = min(4, max(1, ceil(scale * painter.device().devicePixelRatioF())))
        pixmap = CardPixmaps.get(
            CardPixmaps.code(self.card), self.WIDTH * ratio, self.HEIGHT * ratio
        )
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(self._card_rect(), pixmap, QRectF(pixmap.rect()))

    def hoverEnterEvent(self, event):
        self._set_raised(True)

    def hoverLeaveEvent(self, event):
        self._set_raised(False)

    def _set_raised(self, raised: bool):
        self.prepareGeometryChange()
        self._raised = raised
        self.update()

    def _card_rect(self) -> QRectF:
        top = -self.RAISE if self._raised else 0
        return QRectF(-self.WIDTH / 2, top, self.WIDTH, self.HEIGHT)


class HandFanItem(QGraphicsObject):
    """
    A hand displayed as a fan: cards are rotated around a same pivot, below the hand.
    Origin of the item is the middle of top edge of the central card.
    """

    RADIUS = 900
    STEP_ANGLE = 3.2

    def __init__(self, hand: PlayerHand, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemHasNoContents)
        cards = self.sorted_cards(hand)
        self.card_items = [CardItem(card, self) for card in cards]
        for index, item in enumerate(self.card_items):
            item.setTransformOriginPoint(0, self.RADIUS)
            item.setRotation((index - (len(cards) - 1) / 2) * self.STEP_ANGLE)
            item.setZValue(index)

    def boundingRect(self) -> QRectF:
        return self.childrenBoundingRect()

    def paint(self, painter: QPainter, option, widget=None):
        pass

    @staticmethod
    def sorted_cards(hand: PlayerHand) -> list[Card]:
        """Sorts cards by suits, alternating black and red as far as possible."""
        order = [Suit.SPADES, Suit.HEARTS, Suit.CLUBS, Suit.DIAMONDS]
        if not hand.suits[Suit.HEARTS]:
            order = [Suit.SPADES, Suit.DIAMONDS, Suit.CLUBS]
        elif not hand.suits[Suit.CLUBS]:
            order = [Suit.HEARTS, Suit.SPADES, Suit.DIAMONDS]
        return [
            Card(suit, rank) for suit in order for rank in sorted(hand.suits[suit], reverse=True)
        ]
