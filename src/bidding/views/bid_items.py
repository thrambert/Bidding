"""This module represents bidding cards: bids made by players, the bidding box and history."""

from bridgebots.deal_enums import Direction
from PyQt6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QFontMetricsF, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsObject

from bidding.bids.bid_senses import BidSense
from bidding.bids.biddings import bidding_completed
from bidding.bids.bids import PASS, Bid, Forcing, SpecialBid
from bidding.bids.hands import MetaSuit
from bidding.bids.points import PointZone

FONT_FAMILY = "Helvetica Neue"

DIRECTION_NAMES = {
    Direction.NORTH: "Nord",
    Direction.EAST: "Est",
    Direction.SOUTH: "Sud",
    Direction.WEST: "Ouest",
}

_SUIT_STYLES = {
    MetaSuit.CLUBS: ("♣", "#1d7a3a"),
    MetaSuit.DIAMONDS: ("♦", "#e07b00"),
    MetaSuit.HEARTS: ("♥", "#d0202a"),
    MetaSuit.SPADES: ("♠", "#1c3f94"),
    MetaSuit.NO_TRUMP: ("SA", "#333333"),
}
BID_BACKGROUNDS = {  # Of bid cards and bidding box buttons
    MetaSuit.NO_TRUMP: "#cfe2f7",
    MetaSuit.SPADES: "#b8b8b8",
    MetaSuit.HEARTS: "#f9d3dc",
    MetaSuit.DIAMONDS: "#fde0c0",
    MetaSuit.CLUBS: "#e4e4e4",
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


def length_sentence(min_nbr: int, max_nbr: int) -> str:
    """Returns a concise french sentence for a range of cards. Example: au moins 5 cartes"""

    def cards(nbr: int) -> str:
        return f"{nbr} carte{'s' if nbr > 1 else ''}"

    if min_nbr == max_nbr:
        return {0: "chicane", 1: "singleton"}.get(min_nbr, cards(min_nbr))
    if max_nbr == 13:
        return "longueur indéterminée" if min_nbr == 0 else f"au moins {cards(min_nbr)}"
    if min_nbr == 0:
        return f"au plus {cards(max_nbr)}"
    return f"de {min_nbr} à {cards(max_nbr)}"


def points_sentence(zone: PointZone) -> str:
    """Returns a concise french sentence for a zone of points. Example: Points : au moins 12H"""
    low, high = f"{zone.min}{zone.type_min}", f"{zone.max}{zone.type_max}"
    if zone.min == 0 and zone.max == 40:
        text = "inconnus"
    elif zone.min == zone.max:
        text = low
    elif zone.max == 40:
        text = f"au moins {low}"
    elif zone.min == 0:
        text = f"au plus {high}"
    else:
        text = f"de {low} à {high}"
    return f"Points : {text}"


def sense_sentence(sense: BidSense) -> str:
    """
    Returns lines describing sense of a bid: natural or artificial or convention, then
    comment if any, then forcing if any.
    """
    nature = []
    if not sense.artificial:
        nature.append("Enchère naturelle")
    if sense.convention:
        nature.append(f"Convention {sense.convention}")
    elif sense.artificial:
        nature.append("Enchère artificielle")
    lines = [". ".join(nature)]
    if sense.comment:
        lines.append(sense.comment)
    if sense.forcing:
        forcing = Forcing.from_value(sense.forcing)
        text = repr(forcing) if forcing else sense.forcing
        lines.append(text[:1].upper() + text[1:])
    return "\n".join(lines)


def reference_sentence(sense: BidSense) -> str:
    """Returns page of SEF book if known, then sense id."""
    page = f"SEF 2024 page {sense.sef_page}  " if sense.sef_page else ""
    return f"{page}(sense id {sense.id})"


def _font(size: int, bold=True) -> QFont:
    font = QFont(FONT_FAMILY)
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def draw_text(painter: QPainter, rect: QRectF, text: str, color: str, size: int, bold=True):
    painter.setFont(_font(size, bold))
    painter.setPen(QColor(color))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


def capitalized(text: str) -> str:
    """Returns text starting with a capital letter."""
    return text[:1].upper() + text[1:]


def symbol_font(size: int, level: str, symbol: str) -> QFont:
    """Returns the font in which symbol is as high as level written in a font of given size."""
    level_height = QFontMetricsF(_font(size)).tightBoundingRect(level).height()
    symbol_height = QFontMetricsF(_font(size)).tightBoundingRect(symbol).height()
    return _font(max(1, round(size * level_height / symbol_height)))


def _suit_bid_parts(bid: Bid, size: int) -> list[tuple[QFont, str, QRectF]]:
    """Returns (font, text, tight bounding rect) of level and suit symbol."""
    level, symbol = str(bid.level), _SUIT_STYLES[bid.suit][0]
    fonts = (_font(size), symbol_font(size, level, symbol))
    return [
        (font, text, QFontMetricsF(font).tightBoundingRect(text))
        for font, text in zip(fonts, (level, symbol), strict=True)
    ]


def suit_bid_width(bid: Bid, size: int) -> float:
    """Returns width of a suit bid drawn by draw_suit_bid."""
    return sum(tight.width() for _, _, tight in _suit_bid_parts(bid, size)) + size / 10


def draw_suit_bid(painter: QPainter, rect: QRectF, bid: Bid, color: str, size: int):
    """
    Draws level and suit symbol with the same height, centered in rect. Level is
    vertically placed as a text drawn with AlignVCenter, and symbol is aligned on it.
    """
    parts, gap = _suit_bid_parts(bid, size), size / 10
    x = rect.center().x() - suit_bid_width(bid, size) / 2
    metrics = QFontMetricsF(parts[0][0])
    level_baseline = rect.center().y() + (metrics.ascent() - metrics.descent()) / 2
    # Tight rects are relative to the baseline.
    middle = level_baseline + parts[0][2].center().y()
    painter.setPen(QColor(color))
    for font, text, tight in parts:
        painter.setFont(font)
        painter.drawText(QPointF(x - tight.left(), middle - tight.center().y()), text)
        x += tight.width() + gap


def card_colors(bid: Bid) -> tuple[str, str]:
    """Returns (background, text) colors of a bid card."""
    if bid.a_special:
        return _SPECIAL_STYLES[bid.raw][1], "white"
    return BID_BACKGROUNDS[bid.suit], _SUIT_STYLES[bid.suit][1]


class _BidItem(QGraphicsObject):
    """Base class of a card showing a bid. Origin of the item is the top left corner."""

    def __init__(self, bid: Bid, width: float, height: float, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.bid = bid
        self._rect = QRectF(0, 0, width, height)

    def boundingRect(self) -> QRectF:
        return self._rect.adjusted(-2, -2, 2, 2)

    def _colors(self) -> tuple[str, str]:
        """Returns (background, text) colors."""
        return card_colors(self.bid)

    def _text(self) -> str:
        """Pass is written in upper case."""
        return bid_text(self.bid).upper()

    def _draw(self, painter: QPainter, text_rect: QRectF, size: int, border: QPen):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background, color = self._colors()
        painter.setPen(border)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(self._rect, 6, 6)
        if self.bid.a_color:
            draw_suit_bid(painter, text_rect, self.bid, color, size)
        else:
            draw_text(painter, text_rect, self._text(), color, size)


class BidCardItem(_BidItem):
    """
    A bid made by a player, laid on the mat. Cards are square, with a background
    depending on the suit (BID_BACKGROUNDS).
    """

    clicked = pyqtSignal()

    WIDTH = HEIGHT = 50
    STEP_WIDTH = 54  # From a card to the next one, from left to right: they do not overlap
    VISIBLE_HEIGHT = 34  # Part which remains visible when next bid is laid from top to bottom

    def __init__(self, bid: Bid, parent: QGraphicsItem | None = None):
        super().__init__(bid, self.WIDTH, self.HEIGHT, parent)
        if bid.raw == PASS:
            self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def paint(self, painter: QPainter, option, widget=None):
        size = 12 if self.bid.raw == PASS else 17 if self.bid.is_NT() else 21
        self._draw(painter, QRectF(0, 4, self.WIDTH, 28), size, QPen(QColor("#555555")))

    def mousePressEvent(self, event):
        # Accepting press is required to receive release.
        event.setAccepted(event.button() == Qt.MouseButton.LeftButton)

    def mouseReleaseEvent(self, event):
        if self._rect.contains(event.pos()):
            self.clicked.emit()


class BidRowItem(QGraphicsObject):
    """
    Bids made by one player, from left to right, or from top to bottom if vertical, each
    one partly covering the previous one if vertical, or if the row is full.
    Origin of the item is the middle of row top edge.

    Signal
    last_bid_clicked:   Emitted when the last bid of the row is clicked on.
    """

    last_bid_clicked = pyqtSignal()

    MAX_WIDTH = 340

    def __init__(
        self,
        max_length: float | None = None,
        vertical: bool = False,
        parent: QGraphicsItem | None = None,
    ):
        super().__init__(parent)
        self.max_length = max_length or self.MAX_WIDTH
        self.vertical = vertical
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemHasNoContents)
        self.items: list[BidCardItem] = []
        self._animations: list[QPropertyAnimation] = []

    def boundingRect(self) -> QRectF:
        return self.childrenBoundingRect()

    def paint(self, painter: QPainter, option, widget=None):
        pass

    def add_bid(self, bid: Bid, animated: bool = True):
        item = BidCardItem(bid, self)
        item.clicked.connect(lambda: item is self.items[-1] and self.last_bid_clicked.emit())
        item.setZValue(len(self.items))
        self.items.append(item)
        item.setPos(self._positions()[-1] + (QPointF(-40, 0) if self.vertical else QPointF(0, -40)))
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
        if self.vertical:
            room = (self.max_length - BidCardItem.HEIGHT) / gaps_count
            gap = min(BidCardItem.VISIBLE_HEIGHT, room)
            return [QPointF(-BidCardItem.WIDTH / 2, i * gap) for i in range(len(self.items))]
        gap = min(BidCardItem.STEP_WIDTH, (self.max_length - BidCardItem.WIDTH) / gaps_count)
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

    SELECTED_COLOR = "#ffd54f"

    def __init__(self, bid: Bid, width: float, height: float, parent: QGraphicsItem | None = None):
        super().__init__(bid, width, height, parent)
        self._hovered = False
        self.selected = False
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_legal(self, legal: bool):
        self.setEnabled(legal)
        self.setOpacity(1 if legal else 0.22)
        self._hovered = self._hovered and legal
        self.update()

    def set_selected(self, selected: bool):
        """A selected button is highlighted."""
        self.selected = selected
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        if self.selected:
            border = QPen(QColor(self.SELECTED_COLOR), 4)
        elif self._hovered:
            border = QPen(QColor(self.SELECTED_COLOR), 3)
        else:
            border = QPen(QColor("#555555"))
        self._draw(painter, self._rect, 18, border)
        if self.selected:
            highlight = QColor(self.SELECTED_COLOR)
            highlight.setAlpha(70)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(highlight)
            painter.drawRoundedRect(self._rect, 6, 6)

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
    Bidding cards offered to the human player: one row per level, one column per suit,
    and special bids below. A first click on a bid selects it, a second one chooses it.
    If single_click is True, the first click chooses it.
    Origin of the item is the top left corner.

    Signals
    bid_selected:   Emitted with the Bid the player selected.
    bid_chosen:     Emitted with the Bid the player chose.
    """

    bid_selected = pyqtSignal(object)
    bid_chosen = pyqtSignal(object)

    CELL_WIDTH, CELL_HEIGHT, GAP = 62, 31, 4
    PADDING = 12
    WIDTH = 5 * CELL_WIDTH + 4 * GAP + 2 * PADDING
    HEIGHT = 8 * CELL_HEIGHT + 7 * GAP + 2 * PADDING

    def __init__(self, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.buttons: dict[str, BidButtonItem] = {}
        self.selected: Bid | None = None
        self.single_click = False
        for column, suit in enumerate(sorted(MetaSuit, key=lambda s: -s.rank)):
            for level in range(1, 8):
                self._add_button(f"{level}{suit.code}", level - 1, column, 1)
        self._add_button(PASS, 7, 0, 3)
        self._add_button(SpecialBid.X.code, 7, 3, 1)
        self._add_button(SpecialBid.XX.code, 7, 4, 1)
        self.set_legal_bids(set())

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self.WIDTH, self.HEIGHT)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.drawRoundedRect(self.boundingRect(), 12, 12)

    def set_legal_bids(self, raw_bids: set[str]):
        """Only given bids can be clicked. An empty set disables the box. Clears selection."""
        self.select(None)
        for raw_bid, button in self.buttons.items():
            button.set_legal(raw_bid in raw_bids)

    def select(self, bid: Bid | None):
        """Highlights given bid, or none."""
        self.selected = bid
        for raw_bid, button in self.buttons.items():
            button.set_selected(bid is not None and raw_bid == bid.raw)

    def _on_click(self, bid: Bid):
        selected_again = self.selected is not None and self.selected == bid  # Bid != None fails
        if self.single_click or selected_again:
            self.bid_chosen.emit(bid)
        else:
            self.select(bid)
            self.bid_selected.emit(bid)

    def _add_button(self, raw_bid: str, row: int, column: int, span: int):
        width = span * self.CELL_WIDTH + (span - 1) * self.GAP
        button = BidButtonItem(Bid(raw_bid), width, self.CELL_HEIGHT, self)
        button.setPos(
            self.PADDING + column * (self.CELL_WIDTH + self.GAP),
            self.PADDING + row * (self.CELL_HEIGHT + self.GAP),
        )
        button.clicked.connect(self._on_click)
        self.buttons[raw_bid] = button


class BiddingHistoryItem(QGraphicsObject):
    """
    Black strip showing the bids of the current deal: one light gray column per player,
    South first, and one row per round. Below the columns, 7 bands: the first one shows
    the selected bid, which is the last bid of the selected player (North by default),
    unless it is a pass; the 6 other bands show texts set by set_band_texts, or suit
    lengths set by set_suit_bands (bands 2 to 5), points by set_points_band (band 6),
    and sense of the selected bid by set_sense_band (band 7). The id of this sense,
    set by set_sense_id, is shown at the bottom of the strip, below the training theme
    set by set_theme_text and the results set by set_result_texts, which remain from a
    deal to the next one. An advice on a bid of the deal, set by set_advice, is below them,
    or congratulations shown by congratulate.
    A bid of North clears the bands and selects North.

    Signal
    player_selected:    Emitted with the Direction of the player selected by select_player.
    The last band is as high as its text. Origin of the item is the top left corner.
    """

    DIRECTIONS = (Direction.SOUTH, Direction.WEST, Direction.NORTH, Direction.EAST)
    _NAMES = ("S", "O", "N", "E")
    PASS_TEXT, PASS_SIZE_RATIO = "PASSE", 0.6  # Pass is written smaller
    COLUMN_COLOR = "#222429"
    CORNER_RADIUS = 8  # Of columns and of the rectangle of bands
    CARD_MARGIN = 2  # Between a bid card and its cell
    CARD_SCALE = 0.95**2  # Of the card which would fill the cell width but its margins
    FIRST_BAND_BY, FIRST_BAND_END = " par ", " :"  # Around the player, after the bid card
    FIRST_BAND_CARD_FONT_SIZE = 14
    FIRST_BAND_TEXT_COLOR = "#eeeeee"
    VULNERABLE_COLOR, NOT_VULNERABLE_COLOR = "#e5393f", "#3cb371"
    # Rows overlap: a row shows the top of a square bid card, which next row covers.
    COLUMN_WIDTH, GAP, HEADER_HEIGHT, ROW_HEIGHT = 40, 6, 22, 26
    # About 3.5 cm and 6 cm on a 1920x1080 screen of 60 cm, at the default window size.
    # Columns are high enough for 8 rows.
    HEADER_TOP, COLUMN_HEIGHT = 114, 227
    BAND_COUNT, BAND_HEIGHT, BAND_GAP, BAND_FONT_SIZE = 7, 30, 0, 13
    BANDS_TOP_GAP = 8  # Between columns and bands
    DARK_BAND_COLOR, BAND_TEXT_COLOR = "#0B0B0D", "#ababab"
    DARK_BANDS = (2, 4, 6, 7)  # Others are black, as the strip
    FIRST_BAND_HEIGHT = 40
    BAND_WIDTH_RATIO = 1.3  # Bands are wider than the columns, and centered in the strip
    # Space on each side of the bands is the one between columns and bands.
    WIDTH = (4 * COLUMN_WIDTH + 3 * GAP) * BAND_WIDTH_RATIO + 2 * BANDS_TOP_GAP
    DEFAULT_SELECTED = Direction.NORTH
    SUIT_BANDS = (MetaSuit.SPADES, MetaSuit.HEARTS, MetaSuit.DIAMONDS, MetaSuit.CLUBS)
    POINTS_BAND, SENSE_BAND = 6, 7
    CENTERED_BANDS = (POINTS_BAND, SENSE_BAND)
    SUIT_BANDS_INDENT = 29  # About 0.9 cm, added to the left margin of bands 2 to 5
    SENSE_ID_HEIGHT, SENSE_ID_FONT_SIZE = 30, 11
    THEME_HEIGHT, THEME_FONT_SIZE, THEME_COLOR = 26, 14, "#ffd54f"
    RESULT_HEIGHT, RESULT_FONT_SIZE, RESULT_COLOR = 22, 13, "#eeeeee"
    ADVICE_BEFORE, ADVICE_AFTER = "L'enchère ", " n'est pas optimale,"  # Around the bid
    ADVICE_BEST = "il valait mieux annoncer "  # Before the best bid
    BRAVO_TEXT, BRAVO_FONT_SIZE, BRAVO_COLOR = "Bravo !", 20, "#3cb371"
    ADVICE_GAP, ADVICE_HEIGHTS, ADVICE_COLOR = 2, (34, 34, 22), "#ffb300"
    THEME_GAP = 140  # About 4 cm, between the theme and the sense id

    player_selected = pyqtSignal(object)

    def __init__(self, height: float, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self._height = height
        self._first_column = 0
        self.bids: list[Bid] = []
        self.vulnerable: set[Direction] = set()
        self.meanings_shown = True
        self.theme_text = ""
        self.result_texts: list[str] = []
        self.advice: tuple[Bid, BidSense] | None = None
        self.congratulated = False
        self._clear_bands()

    def set_dealer(self, dealer: Direction):
        """Clears bids, band texts and advice or congratulations, selects the default player."""
        self.advice = None
        self.congratulated = False
        self._first_column = self.DIRECTIONS.index(dealer)
        self.bids.clear()
        self._clear_bands()
        self.update()

    def set_vulnerable(self, vulnerable: set[Direction]):
        """Headers of vulnerable players are red, others are green."""
        self.vulnerable = set(vulnerable)
        self.update()

    def header_color(self, player: Direction) -> str:
        return self.VULNERABLE_COLOR if player in self.vulnerable else self.NOT_VULNERABLE_COLOR

    def add_bid(self, bid: Bid):
        """A bid of North clears the bands and selects North."""
        player = self.DIRECTIONS[self.cell(len(self.bids))[1]]
        self.bids.append(bid)
        if player == self.DEFAULT_SELECTED:
            self._clear_bands()
        self.update()

    def select_player(self, player: Direction):
        """Selects the last bid of given player."""
        self.selected_player = player
        self.update()
        self.player_selected.emit(player)

    def set_band_texts(self, texts: list[str]):
        """Sets texts of the bands below the selected bid, from top to bottom."""
        if len(texts) > self.BAND_COUNT - 1:
            raise ValueError(f"At most {self.BAND_COUNT - 1} band texts")
        self.band_texts = texts + [""] * (self.BAND_COUNT - 1 - len(texts))
        self.band_suits = [None] * (self.BAND_COUNT - 1)
        self.update()

    def set_suit_bands(self, sentences: dict[MetaSuit, str]):
        """Bands 2 to 5 show the symbol of each suit, from spades to clubs, then its sentence,
        which starts with a capital letter. An empty dict clears these bands."""
        for band, suit in enumerate(self.SUIT_BANDS):
            self.band_texts[band] = capitalized(sentences.get(suit, ""))
            self.band_suits[band] = suit if suit in sentences else None
        self.update()

    def set_points_band(self, text: str):
        """Band 6 shows points of the player."""
        self.band_texts[self.POINTS_BAND - 2] = text
        self.update()

    def set_sense_band(self, text: str):
        """Band 7 shows sense of the selected bid, on several lines if needed."""
        self.band_texts[self.SENSE_BAND - 2] = text
        self.update()

    def set_sense_id(self, sense_id: int | None):
        """Shows id of the sense of the selected bid at the bottom of the strip."""
        self.sense_id = sense_id
        self.update()

    def sense_id_text(self) -> str:
        return "" if self.sense_id is None else f"Sense id : {self.sense_id}"

    def sense_id_rect(self) -> QRectF:
        return QRectF(0, self._height - self.SENSE_ID_HEIGHT, self.WIDTH, self.SENSE_ID_HEIGHT)

    def show_meanings(self, shown: bool):
        """Shows or hides the bands, and the sense id, whatever the selected bid is."""
        self.meanings_shown = shown
        self.update()

    def set_theme_text(self, text: str):
        """Shows given training theme above the sense id, or nothing if it is empty."""
        self.theme_text = text
        self.update()

    def theme_rect(self) -> QRectF:
        top = self.sense_id_rect().top() - self.THEME_GAP - self.THEME_HEIGHT
        return QRectF(0, top, self.WIDTH, self.THEME_HEIGHT)

    def set_result_texts(self, texts: list[str]):
        """Shows given texts below the training theme, one per line."""
        self.result_texts = list(texts)
        self.update()

    def result_rects(self) -> list[QRectF]:
        top, height = self.theme_rect().bottom(), self.RESULT_HEIGHT
        return [
            QRectF(0, top + line * height, self.WIDTH, height)
            for line in range(len(self.result_texts))
        ]

    def set_advice(self, bid: Bid, best: BidSense):
        """Tells that the bid having given sense was better than bid."""
        self.advice = (bid, best)
        self.update()

    def congratulate(self):
        """Shows congratulations instead of an advice."""
        self.congratulated = True
        self.update()

    def advice_rects(self) -> list[QRectF]:
        """Rects of the 3 lines of the advice: bid, best bid, then its reference."""
        rects, top = [], self.result_rects()[-1].bottom() + self.ADVICE_GAP
        for height in self.ADVICE_HEIGHTS:
            rects.append(QRectF(0, top, self.WIDTH, height))
            top += height
        return rects

    def _paint_advice(self, painter: QPainter):
        bid, best = self.advice
        bid_rect, best_rect, reference_rect = self.advice_rects()
        color = self.ADVICE_COLOR
        self.paint_card_line(painter, bid_rect, self.ADVICE_BEFORE, bid, self.ADVICE_AFTER, color)
        self.paint_card_line(painter, best_rect, self.ADVICE_BEST, Bid(best.raw_bid), "", color)
        text = reference_sentence(best)
        draw_text(painter, reference_rect, text, color, self.RESULT_FONT_SIZE, bold=False)

    def _clear_bands(self):
        """Selects the default player, without emitting signal, and clears band texts."""
        self.selected_player = self.DEFAULT_SELECTED
        self.sense_id: int | None = None
        self.band_texts = [""] * (self.BAND_COUNT - 1)
        self.band_suits: list[MetaSuit | None] = [None] * (self.BAND_COUNT - 1)

    def visible_bids(self) -> list[Bid]:
        """The 3 final passes are not shown once bidding is completed."""
        if bidding_completed([bid.raw for bid in self.bids]):
            return self.bids[:-3]
        return self.bids

    def cell(self, index: int) -> tuple[int, int]:
        """Returns (row, column) of the bid at given index."""
        return divmod(self._first_column + index, len(self.DIRECTIONS))

    def last_bid_index(self, player: Direction) -> int | None:
        """Returns index of the last bid of given player, even a hidden pass, or None."""
        column = self.DIRECTIONS.index(player)
        indexes = [i for i in range(len(self.bids)) if self.cell(i)[1] == column]
        return indexes[-1] if indexes else None

    def selected_bid(self) -> Bid | None:
        """Returns last bid of the selected player, or None if it is a pass."""
        index = self.last_bid_index(self.selected_player)
        bid = None if index is None else self.bids[index]
        return None if bid is None or bid.raw == PASS else bid

    def cell_rect(self, index: int) -> QRectF:
        row, column = self.cell(index)
        rect = self._column_rect(column)
        row_height = self._row_height()
        return QRectF(
            rect.x(), self._columns_top() + 4 + row * row_height, rect.width(), row_height
        )

    def card_rect(self, index: int) -> QRectF:
        """
        Returns rect of the small square bid card at given index. It starts in its cell,
        and its bottom is covered by the card of next row.
        """
        margin, side = self.CARD_MARGIN, self._card_side()
        cell = self.cell_rect(index)
        return QRectF(cell.center().x() - side / 2, cell.y() + margin / 2, side, side)

    def text_rect(self, index: int) -> QRectF:
        """Returns rect of the text of the card at given index: the visible top of the card."""
        card = self.card_rect(index)
        card.setHeight(min(card.height(), self._row_height() - self.CARD_MARGIN))
        return card

    @classmethod
    def _card_side(cls) -> float:
        return (cls.COLUMN_WIDTH - 2 * cls.CARD_MARGIN) * cls.CARD_SCALE

    def _paint_card(self, painter: QPainter, index: int, bid: Bid, size: int):
        """Paints the small bid card at given index."""
        self._draw_card(painter, self.card_rect(index), self.text_rect(index), bid, size)

    @classmethod
    def _draw_card(cls, painter: QPainter, rect: QRectF, text_rect: QRectF, bid: Bid, size: int):
        """Draws a small bid card, as those of the mat. Pass shows PASS_TEXT, smaller."""
        background, color = card_colors(bid)
        painter.save()
        painter.setPen(QPen(QColor("#444444"), 0.5))
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(rect, 3, 3)
        if bid.a_color:
            draw_suit_bid(painter, text_rect, bid, color, size)
        elif bid.raw == PASS:
            pass_size = max(4, round(size * cls.PASS_SIZE_RATIO))
            draw_text(painter, text_rect, cls.PASS_TEXT, color, pass_size)
        else:
            draw_text(painter, text_rect, bid_text(bid), color, size)
        painter.restore()

    def band_rects(self) -> list[QRectF]:
        left = (self.WIDTH - self._band_width()) / 2
        top = self._columns_top() + self.COLUMN_HEIGHT + self.BANDS_TOP_GAP
        return self.description_rects(left, top, self.band_texts[-1])

    @classmethod
    def description_rects(cls, left: float, top: float, last_text: str) -> list[QRectF]:
        """
        Returns rects of the 7 bands describing a bid, from given top left corner.
        The last one is as high as given text.
        """
        rects = []
        for band in range(cls.BAND_COUNT):
            if band == 0:
                height = cls.FIRST_BAND_HEIGHT
            elif band < cls.BAND_COUNT - 1:
                height = cls.BAND_HEIGHT
            else:
                height = cls._last_band_height(last_text)
            rects.append(QRectF(left, top, cls._band_width(), height))
            top += height + cls.BAND_GAP
        return rects

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self.WIDTH, self._height)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.boundingRect(), QColor("black"))
        painter.setBrush(QColor(self.COLUMN_COLOR))
        for column, name in enumerate(self._NAMES):
            rect = self._column_rect(column)
            painter.setPen(Qt.PenStyle.NoPen)  # draw_text sets a pen, which would draw a border
            painter.drawRoundedRect(rect.translated(0, self._columns_top()), *self._corner_radii())
            header = QRectF(rect.x(), self.HEADER_TOP, rect.width(), self.HEADER_HEIGHT - 2)
            color = self.header_color(self.DIRECTIONS[column])
            draw_text(painter, header, name, color, 15, bold=False)
        size = int(max(5, min(14, self._row_height() - 9)))
        painter.setPen(QPen(QColor("#444444"), 0.5))
        for index, bid in enumerate(self.visible_bids()):
            self._paint_card(painter, index, bid, size)
        self._paint_bands(painter)
        draw_text(
            painter, self.theme_rect(), self.theme_text, self.THEME_COLOR, self.THEME_FONT_SIZE
        )
        for rect, text in zip(self.result_rects(), self.result_texts, strict=True):
            draw_text(
                painter, rect, text, self.RESULT_COLOR, self.RESULT_FONT_SIZE, bold=False
            )
        if self.advice:
            self._paint_advice(painter)
        elif self.congratulated:
            rect = self.advice_rects()[0]
            draw_text(painter, rect, self.BRAVO_TEXT, self.BRAVO_COLOR, self.BRAVO_FONT_SIZE)
        if self.sense_id is not None and self.meanings_shown:
            draw_text(
                painter,
                self.sense_id_rect(),
                self.sense_id_text(),
                "#bbbbbb",
                self.SENSE_ID_FONT_SIZE,
                bold=False,
            )

    def bands_visible(self) -> bool:
        """Bands are hidden while there is no selected bid to describe, or on demand."""
        return self.meanings_shown and self.selected_bid() is not None

    def _paint_bands(self, painter: QPainter):
        if not self.bands_visible():
            return
        bid = self.selected_bid()
        rects = self.band_rects()
        colors = [self.COLUMN_COLOR] + [self.band_color(band) for band in range(2, 8)]
        self.paint_band_backgrounds(painter, rects, colors)
        text = f"{self.FIRST_BAND_BY}{DIRECTION_NAMES[self.selected_player]}{self.FIRST_BAND_END}"
        self.paint_card_line(painter, rects[0], "", bid, text, self.FIRST_BAND_TEXT_COLOR)
        self.paint_band_texts(
            painter, rects[1:], self.band_texts, self.band_suits, self.BAND_TEXT_COLOR
        )

    @classmethod
    def band_color(cls, band: int) -> str:
        """Returns background color of given band, from 2 to 7."""
        return cls.DARK_BAND_COLOR if band in cls.DARK_BANDS else "black"

    @classmethod
    def paint_band_backgrounds(cls, painter: QPainter, rects: list[QRectF], colors: list[str]):
        """Bands look like a single rectangle with rounded corners."""
        outline = QPainterPath()
        outline.addRoundedRect(rects[0].united(rects[-1]), *cls._corner_radii())
        painter.save()
        painter.setClipPath(outline)
        # An opaque background hides seams between bands whose edges are not on pixels.
        painter.fillRect(outline.boundingRect(), QColor("black"))
        for rect, color in zip(rects, colors, strict=True):
            painter.fillRect(rect, QColor(color))
        painter.restore()

    @classmethod
    def paint_card_line(
        cls, painter: QPainter, rect: QRectF, before: str, bid: Bid, after: str, color: str
    ):
        """Paints, centered in rect, given texts around a small bid card."""
        font = _font(cls.BAND_FONT_SIZE)
        metrics = QFontMetricsF(font)
        side = cls._card_side()
        before_width, after_width = (
            metrics.horizontalAdvance(before),
            metrics.horizontalAdvance(after),
        )
        left = rect.center().x() - (before_width + side + after_width) / 2
        card = QRectF(left + before_width, rect.center().y() - side / 2, side, side)
        cls._draw_card(painter, card, card, bid, cls.FIRST_BAND_CARD_FONT_SIZE)
        painter.setFont(font)
        painter.setPen(QColor(color))
        align = Qt.AlignmentFlag.AlignVCenter
        painter.drawText(QRectF(left, rect.top(), before_width, rect.height()), align, before)
        painter.drawText(QRectF(card.right(), rect.top(), after_width, rect.height()), align, after)

    @classmethod
    def paint_band_texts(
        cls,
        painter: QPainter,
        rects: list[QRectF],
        texts: list[str],
        suits: list[MetaSuit | None],
        color: str,
    ):
        """
        Paints texts of bands 2 to 7, each one preceded by the symbol of its suit, if any.
        Texts of CENTERED_BANDS are horizontally centered.
        """
        for band, (rect, text, suit) in enumerate(zip(rects, texts, suits, strict=True), start=2):
            indent = cls.SUIT_BANDS_INDENT if 2 <= band <= 1 + len(cls.SUIT_BANDS) else 0
            centered = band in cls.CENTERED_BANDS
            cls.paint_band_text(painter, rect, text, suit, color, centered, indent)

    @classmethod
    def paint_band_text(
        cls,
        painter: QPainter,
        rect: QRectF,
        text: str,
        suit: MetaSuit | None,
        color: str,
        centered: bool = False,
        indent: float = 0,
    ):
        """Paints text of a band, preceded by the symbol of its suit, if any."""
        flags = Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap
        if centered:
            flags |= Qt.AlignmentFlag.AlignHCenter
        text_rect = rect.adjusted(6 + indent, 0, -6, 0)
        if suit:
            symbol, suit_color = _SUIT_STYLES[suit]
            painter.setFont(_font(cls.BAND_FONT_SIZE + 2))
            painter.setPen(QColor(suit_color))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter, symbol)
            text_rect.setLeft(text_rect.left() + 18)
        painter.setFont(_font(cls.BAND_FONT_SIZE, bold=False))
        painter.setPen(QColor(color))
        painter.drawText(text_rect, flags, text)

    @classmethod
    def _last_band_height(cls, text: str, band_width: float | None = None) -> float:
        if not text:
            return cls.BAND_HEIGHT
        metrics = QFontMetrics(_font(cls.BAND_FONT_SIZE, bold=False))
        width = int((band_width or cls._band_width()) - 12)
        bounds = metrics.boundingRect(0, 0, width, 10_000, Qt.TextFlag.TextWordWrap, text)
        return max(cls.BAND_HEIGHT, bounds.height() + 8)

    def _columns_top(self) -> float:
        return self.HEADER_TOP + self.HEADER_HEIGHT

    @classmethod
    def _columns_width(cls) -> float:
        count = len(cls.DIRECTIONS)
        return count * cls.COLUMN_WIDTH + (count - 1) * cls.GAP

    @classmethod
    def _corner_radii(cls) -> tuple[float, float]:
        """Radii of the corners of columns and of the bands rectangle."""
        return cls.CORNER_RADIUS, cls.CORNER_RADIUS

    @classmethod
    def _band_width(cls) -> float:
        return cls._columns_width() * cls.BAND_WIDTH_RATIO

    def _column_rect(self, column: int) -> QRectF:
        """Column rectangle, with a top of 0."""
        left = (self.WIDTH - self._columns_width()) / 2
        x = left + column * (self.COLUMN_WIDTH + self.GAP)
        return QRectF(x, 0, self.COLUMN_WIDTH, self.COLUMN_HEIGHT)

    def _row_height(self) -> float:
        """Rows are narrower when the bidding is too long for the columns."""
        count = len(self.visible_bids())
        rows = self.cell(count - 1)[0] + 1 if count else 1
        if rows == 1:
            return self.ROW_HEIGHT
        room = self.COLUMN_HEIGHT - 8 - self.CARD_MARGIN / 2 - self._card_side()
        return min(self.ROW_HEIGHT, room / (rows - 1))


class BidMeaningPopupItem(QGraphicsObject):
    """
    Popup describing the meaning of a bid of the bidding box, as the bands of the history
    do: a title band "<bid card> Signification :", then suit lengths, points and sense.
    To save height, lengths are on 2 rows: spades and hearts, then diamonds and clubs.
    At the bottom, a button announces the bid. A cross at the top right closes the popup.
    Origin of the item is the top left corner.

    Signals
    announced:  Emitted with the Bid when the announce button is clicked on.
    closed:     Emitted when the cross is clicked on.
    """

    announced = pyqtSignal(object)
    closed = pyqtSignal()

    TITLE = " Signification :"  # After the bid card
    ANNOUNCE_TEXT = "Annoncer "
    FOOTER_HEIGHT, BUTTON_HEIGHT, BUTTON_PADDING = 48, 32, 14
    CLOSE_SIZE, CLOSE_MARGIN = 12, 10
    _H = BiddingHistoryItem
    WIDTH = _H._band_width() * 1.5  # Wide enough for 2 suit lengths on a row
    SUIT_INDENT = 8  # Added to the left margin of suit lengths
    BAND_COLORS = (_H.DARK_BAND_COLOR, "black", _H.DARK_BAND_COLOR, _H.DARK_BAND_COLOR)
    TEXT_COLOR = _H.BAND_TEXT_COLOR  # As the bands of the history
    ANNOUNCE_COLOR = _SPECIAL_STYLES[PASS][1]  # As the pass card
    HIGHLIGHT_TEXT_COLOR = "white"  # Of the title and of the announce button

    def __init__(self, parent: QGraphicsItem | None = None):
        super().__init__(parent)
        self.bid: Bid | None = None
        self.texts = [""] * (self._H.BAND_COUNT - 1)
        self.suits: list[MetaSuit | None] = [None] * (self._H.BAND_COUNT - 1)
        self.setZValue(10)
        self.setAcceptHoverEvents(True)
        self.setVisible(False)

    def set_meaning(
        self, bid: Bid, suit_sentences: dict[MetaSuit, str], points_text: str, sense_text: str
    ):
        """Sets the bid to describe, and its description. Suit sentences start with a capital."""
        self.prepareGeometryChange()
        self.bid = bid
        suits = self._H.SUIT_BANDS
        self.texts = [capitalized(suit_sentences.get(suit, "")) for suit in suits]
        self.texts += [points_text, sense_text]
        self.suits = [suit if suit in suit_sentences else None for suit in suits] + [None, None]
        self.update()

    def band_rects(self) -> list[QRectF]:
        """
        Rects of the bands: title, 2 rows of suit lengths, points, sense,
        then the footer containing the announce button.
        """
        h = self._H
        heights = [h.FIRST_BAND_HEIGHT, h.BAND_HEIGHT, h.BAND_HEIGHT, h.BAND_HEIGHT]
        heights += [h._last_band_height(self.texts[-1], self.WIDTH), self.FOOTER_HEIGHT]
        rects, top = [], 0.0
        for height in heights:
            rects.append(QRectF(0, top, self.WIDTH, height))
            top += height + h.BAND_GAP
        return rects

    def suit_rects(self) -> list[QRectF]:
        """Rects of the suit lengths, in the order of SUIT_BANDS: 2 per row."""
        rects = []
        for row in self.band_rects()[1:3]:
            half = row.width() / 2
            rects += [QRectF(row.left(), row.top(), half, row.height())]
            rects += [QRectF(row.left() + half, row.top(), half, row.height())]
        return rects

    def boundingRect(self) -> QRectF:
        rects = self.band_rects()
        return rects[0].united(rects[-1])

    def close_rect(self) -> QRectF:
        """Rect of the cross, at the top right of the title band."""
        title = self.band_rects()[0]
        size, margin = self.CLOSE_SIZE, self.CLOSE_MARGIN
        return QRectF(title.right() - margin - size, title.center().y() - size / 2, size, size)

    def announce_text(self) -> str:
        return self.ANNOUNCE_TEXT + bid_text(self.bid) if self.bid else ""

    def announce_rect(self) -> QRectF:
        """Rect of the announce button, centered in the footer."""
        footer = self.band_rects()[-1]
        metrics = QFontMetricsF(_font(self._H.BAND_FONT_SIZE, bold=False))
        width = metrics.horizontalAdvance(self.announce_text()) + 2 * self.BUTTON_PADDING
        height = self.BUTTON_HEIGHT
        return QRectF(
            footer.center().x() - width / 2, footer.center().y() - height / 2, width, height
        )

    def paint(self, painter: QPainter, option, widget=None):
        if not self.bid:
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self._H
        rects = self.band_rects()
        colors = [h.COLUMN_COLOR, *self.BAND_COLORS, h.COLUMN_COLOR]
        h.paint_band_backgrounds(painter, rects, colors)
        h.paint_card_line(painter, rects[0], "", self.bid, self.TITLE, self.HIGHLIGHT_TEXT_COLOR)
        suit_count = len(h.SUIT_BANDS)
        for rect, text, suit in zip(
            self.suit_rects(), self.texts[:suit_count], self.suits[:suit_count], strict=True
        ):
            h.paint_band_text(painter, rect, text, suit, self.TEXT_COLOR, indent=self.SUIT_INDENT)
        for rect, text in zip(rects[3:5], self.texts[suit_count:], strict=True):
            h.paint_band_text(painter, rect, text, None, self.TEXT_COLOR, centered=True)
        painter.setPen(QPen(QColor(self.TEXT_COLOR), 2, cap=Qt.PenCapStyle.RoundCap))
        cross = self.close_rect()
        painter.drawLine(cross.topLeft(), cross.bottomRight())
        painter.drawLine(cross.topRight(), cross.bottomLeft())
        button = self.announce_rect()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.ANNOUNCE_COLOR))
        painter.drawRoundedRect(button, 6, 6)
        draw_text(
            painter,
            button,
            self.announce_text(),
            self.HIGHLIGHT_TEXT_COLOR,
            self._H.BAND_FONT_SIZE,
            bold=False,
        )

    def _clickable(self, point: QPointF) -> bool:
        return self.close_rect().contains(point) or self.announce_rect().contains(point)

    def hoverMoveEvent(self, event):
        shape = Qt.CursorShape.PointingHandCursor
        self.setCursor(shape if self._clickable(event.pos()) else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event):
        # Accepting press is required to receive release. It also hides items below.
        event.setAccepted(event.button() == Qt.MouseButton.LeftButton)

    def mouseReleaseEvent(self, event):
        if self.close_rect().contains(event.pos()):
            self.closed.emit()
        elif self.announce_rect().contains(event.pos()):
            self.announced.emit(self.bid)
