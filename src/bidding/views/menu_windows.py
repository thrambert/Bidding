"""This module contains the menu shown when the app starts."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from bidding.bids.coaching import Coaching, Position
from bidding.bids.training import State, Theme
from bidding.views.windowers import Windower


def _button(text: str, color: str, font_size: int = 18, radius: int = 12) -> QPushButton:
    """Returns a rounded button."""
    button = QPushButton(text)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setStyleSheet(
        f"QPushButton {{ background: {color}; color: white; border: 3px solid transparent;"
        f" border-radius: {radius}px; font-size: {font_size}px; font-weight: bold;"
        " padding: 10px 18px; }"
        "QPushButton:hover, QPushButton:focus { border-color: #ffd54f; }"
    )
    return button


class ChoiceButton(QPushButton):
    """Checkable button: gray, then gold with a check mark when it is chosen."""

    CHECK_MARK = "✓ "

    def __init__(self, text: str):
        super().__init__(self.CHECK_MARK + text)
        self._label = text
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QPushButton { background: #4a4d55; color: #dddddd; border: 3px solid #4a4d55;"
            " border-radius: 12px; font-size: 18px; font-weight: bold; padding: 10px 18px; }"
            "QPushButton:hover { border-color: #ffd54f; }"
            "QPushButton:checked { background: #ffd54f; color: #222222; border-color: white; }"
        )
        self.ensurePolished()
        self.setFixedWidth(self.sizeHint().width())  # Same width with or without check mark
        self.toggled.connect(self._show_state)
        self._show_state(False)

    def _show_state(self, checked: bool):
        self.setText(self.CHECK_MARK + self._label if checked else self._label)


def _title(text: str, font_size: int = 28) -> QLabel:
    label = QLabel(text, alignment=Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet(f"color: white; font-size: {font_size}px; font-weight: bold;")
    return label


class HomePage(QWidget):
    """Two big square buttons."""

    BUTTON_SIDE = 240
    FREE_COLOR, COACHING_COLOR = "#2e8b57", "#1a4fa3"

    def __init__(self):
        super().__init__()
        self.free_button = _button("Enchère libre", self.FREE_COLOR, 26, 28)
        self.coaching_button = _button("Coaching", self.COACHING_COLOR, 26, 28)
        layout = QHBoxLayout(self)
        layout.setSpacing(40)
        layout.addStretch()
        for button in (self.free_button, self.coaching_button):
            button.setFixedSize(self.BUTTON_SIDE, self.BUTTON_SIDE)
            layout.addWidget(button)
        layout.addStretch()


class ThemesPage(QWidget):
    """List of themes."""

    theme_selected = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.theme_buttons: dict[Theme, QPushButton] = {}
        self.back_button = _button("Retour", "#4a4d55")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(120, 30, 120, 30)
        layout.setSpacing(14)
        layout.addWidget(_title("Choisis un thème"))
        layout.addStretch()
        for theme in Theme:
            button = _button(theme.text, HomePage.COACHING_COLOR)
            button.clicked.connect(lambda _, t=theme: self.theme_selected.emit(t))
            self.theme_buttons[theme] = button
            layout.addWidget(button)
        layout.addStretch()
        layout.addWidget(self.back_button, alignment=Qt.AlignmentFlag.AlignCenter)


class OptionsPage(QWidget):
    """
    Options allowed by the theme: position of the player, and silence of opponents. Whatever
    the theme is, meaning of bids can be hidden or shown.

    Signal
    validated:  Emitted with the Coaching when the start button is clicked on.
    """

    validated = pyqtSignal(object)
    SILENCE_TEXTS = {True: "Adversaires silencieux", False: "Adversaires parlent"}
    MEANINGS_TEXTS = {False: "Masquer", True: "Afficher"}

    def __init__(self):
        super().__init__()
        self.theme: Theme | None = None
        self.position_buttons: dict[Position, QPushButton] = {}
        self.silence_buttons: dict[bool, QPushButton] = {}
        self.meanings_buttons: dict[bool, QPushButton] = {}
        self.start_button = _button("Commencer", HomePage.FREE_COLOR)
        self.start_button.clicked.connect(lambda: self.validated.emit(self.coaching()))
        self.back_button = _button("Retour", "#4a4d55")
        self._title = _title("")
        self._options = QVBoxLayout()
        self._options.setSpacing(14)
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(self.back_button)
        footer.addWidget(self.start_button)
        footer.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(60, 30, 60, 30)
        layout.addWidget(self._title)
        layout.addStretch()
        layout.addLayout(self._options)
        layout.addStretch()
        layout.addLayout(footer)

    def set_theme(self, theme: Theme):
        """Shows options of given theme. The first choice of each one is checked."""
        self.theme = theme
        self._title.setText(theme.text)
        Windower.clear(self._options)
        self.position_buttons = {}
        self.silence_buttons = {}
        if theme.may_position:
            texts = {position: position.text(theme) for position in Position}
            self.position_buttons = self._add_choices("Ta position", texts)
        if theme.opp_can_bid is State.MAYBE:
            self.silence_buttons = self._add_choices("Adversaires", self.SILENCE_TEXTS)
        self.meanings_buttons = self._add_choices("Signification des enchères", self.MEANINGS_TEXTS)

    def coaching(self) -> Coaching:
        options = {"show_meanings": self._checked(self.meanings_buttons)}
        if self.position_buttons:
            options["position"] = self._checked(self.position_buttons)
        if self.silence_buttons:
            options["silent"] = self._checked(self.silence_buttons)
        return Coaching(theme=self.theme, **options)

    def _add_choices[T](self, title: str, texts: dict[T, str]) -> dict[T, QPushButton]:
        """Adds a row of exclusive buttons, one per text."""
        self._options.addWidget(_title(title, 20))
        row = QHBoxLayout()
        row.addStretch()
        buttons = {}
        group = None
        for value, text in texts.items():
            button = ChoiceButton(text)
            group = group or QButtonGroup(button)  # Deleted with the first button
            group.addButton(button)
            row.addWidget(button)
            buttons[value] = button
        next(iter(buttons.values())).setChecked(True)
        row.addStretch()
        self._options.addLayout(row)
        return buttons

    @staticmethod
    def _checked[T](buttons: dict[T, QPushButton]) -> T:
        return next(value for value, button in buttons.items() if button.isChecked())


class MenuWindow(QMainWindow):
    """
    Menu: home page, then for coaching the list of themes and the options of the chosen one.

    Signals
    free_bidding_chosen:    Emitted when the player wants random deals.
    coaching_chosen:        Emitted with the Coaching chosen by the player.
    """

    free_bidding_chosen = pyqtSignal()
    coaching_chosen = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Bidding - Menu")
        self.home_page = HomePage()
        self.themes_page = ThemesPage()
        self.options_page = OptionsPage()
        self.pages = QStackedWidget()
        self.pages.setObjectName("menu")
        self.pages.setStyleSheet("#menu { background: #14492f; }")
        for page in (self.home_page, self.themes_page, self.options_page):
            self.pages.addWidget(page)
        self.setCentralWidget(self.pages)
        self.resize(760, 520)

        self.home_page.free_button.clicked.connect(lambda: self.free_bidding_chosen.emit())
        self.home_page.coaching_button.clicked.connect(self.show_themes)
        self.themes_page.theme_selected.connect(self._select_theme)
        self.themes_page.back_button.clicked.connect(self.show_home)
        self.options_page.back_button.clicked.connect(self.show_themes)
        self.options_page.validated.connect(self.coaching_chosen)

    def show_home(self):
        self.pages.setCurrentWidget(self.home_page)

    def show_themes(self):
        self.pages.setCurrentWidget(self.themes_page)

    def _select_theme(self, theme: Theme):
        self.options_page.set_theme(theme)
        self.pages.setCurrentWidget(self.options_page)
