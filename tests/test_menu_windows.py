from copy import deepcopy

import pytest
from bridgebots.deal_enums import Direction
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from bidding.bids.bid_senses import _senses_by_id
from bidding.bids.bids import PASS, Bid
from bidding.bids.coaching import Coaching, Position
from bidding.bids.training import State, Theme
from bidding.utils import Asset
from bidding.views.bid_items import sense_sentence
from bidding.views.navigators import Navigator


@pytest.fixture(scope="module")
def app():
    Asset.set_project_root()
    return QApplication.instance() or QApplication([])


@pytest.fixture
def navigator(app):
    navigator = Navigator()
    navigator.play_window._robot_timer.setInterval(0)
    navigator.show_menu()
    yield navigator
    navigator.play_window._robot_timer.stop()
    navigator.play_window.hide()
    navigator.menu.hide()


def _click(button):
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def _click_item(window, item):
    view = window.centralWidget()
    point = view.mapFromScene(item.sceneBoundingRect().center())
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)


def _select(navigator, theme):
    _click(navigator.menu.home_page.coaching_button)
    _click(navigator.menu.themes_page.theme_buttons[theme])
    return navigator.menu.options_page


def test_home_buttons_are_big_squares_of_different_colors(navigator):
    home = navigator.menu.home_page
    assert (home.free_button.text(), home.coaching_button.text()) == ("Enchère libre", "Coaching")
    for button in (home.free_button, home.coaching_button):
        assert button.width() == button.height() >= 200
    assert home.free_button.styleSheet() != home.coaching_button.styleSheet()


def test_free_bidding(navigator):
    _click(navigator.menu.home_page.free_button)
    window = navigator.play_window
    assert window.isVisible() and not navigator.menu.isVisible()
    assert window.coaching is None
    assert window.scene.history.theme_text == ""
    first = window.chaining.deal
    _click_item(window, window.scene.new_deal_button)
    assert window.chaining.deal is not first
    _click_item(window, window.scene.quit_button)
    assert navigator.menu.isVisible() and not window.isVisible()
    assert not window._robot_timer.isActive()


def test_themes_are_all_listed(navigator):
    _click(navigator.menu.home_page.coaching_button)
    page = navigator.menu.themes_page
    assert navigator.menu.pages.currentWidget() is page
    assert [b.text() for b in page.theme_buttons.values()] == [t.text for t in Theme]
    _click(page.back_button)
    assert navigator.menu.pages.currentWidget() is navigator.menu.home_page


@pytest.mark.parametrize("theme", list(Theme))
def test_only_options_of_theme_are_shown(navigator, theme):
    options = _select(navigator, theme)
    assert navigator.menu.pages.currentWidget() is options
    assert not navigator.play_window.isVisible()
    assert bool(options.position_buttons) == theme.may_position
    assert bool(options.silence_buttons) == (theme.opp_can_bid is State.MAYBE)


def test_position_is_kept_for_next_deals(navigator):
    options = _select(navigator, Theme.OPEN_1SA)
    opener, responder = options.position_buttons.values()
    assert (opener.text(), responder.text()) == ("✓ Ouvreur", "Répondant")
    _click(responder)
    assert (opener.text(), responder.text()) == ("Ouvreur", "✓ Répondant")
    assert not opener.isChecked()
    _click(options.start_button)
    window = navigator.play_window
    assert window.coaching == Coaching(theme=Theme.OPEN_1SA, position=Position.RESPONDER)
    assert window.scene.history.theme_text == "Ouverture 1SA"
    for _ in range(3):
        assert window.chaining.deal.dealer == Direction.NORTH
        _click_item(window, window.scene.new_deal_button)


@pytest.mark.parametrize("theme", [theme for theme in Theme if theme.may_position])
def test_first_position_text(navigator, theme):
    texts = [button.text() for button in _select(navigator, theme).position_buttons.values()]
    assert texts == ["✓ Ouvreur" if theme.opening_side else "✓ Intervenant", "Répondant"]


def test_speaking_opponents(navigator):
    options = _select(navigator, Theme.TAKEOUT_DOUBLE)
    _click(options.silence_buttons[False])
    _click(options.start_button)
    assert navigator.play_window.coaching == Coaching(theme=Theme.TAKEOUT_DOUBLE, silent=False)


def test_theme_is_forgotten_by_free_bidding(navigator):
    _click(_select(navigator, Theme.OPEN_1SA).start_button)
    _click_item(navigator.play_window, navigator.play_window.scene.quit_button)
    assert navigator.menu.pages.currentWidget() is navigator.menu.home_page
    _click(navigator.menu.home_page.free_button)
    assert navigator.play_window.coaching is None
    assert navigator.play_window.scene.history.theme_text == ""


@pytest.mark.parametrize("theme", [t for t in Theme if t.opp_can_bid is not State.YES])
def test_silent_opponents_pass_after_opening(navigator, theme):
    window = navigator.play_window
    window.start_session(Coaching(theme=theme, position=Position.RESPONDER))
    for _ in range(5):
        while not window.chaining.completed():
            if window.chaining.current_player == Direction.SOUTH:
                window.scene.bid_chosen.emit(_robot_choice(window))
            else:
                QTest.qWait(1)
        dealer = window.chaining.deal.dealer
        for index, raw_bid in enumerate(window.chaining.raw_bids[1:], 1):
            if dealer.offset(index) in (Direction.EAST, Direction.WEST):
                assert raw_bid == PASS
        assert window.chaining.raw_bids[0] != PASS
        window.start_deal()


def _robot_choice(window):
    """Returns the bid the engine would choose for South."""
    return Bid(deepcopy(window.chaining).play_robot_bid().raw_bid)


def test_strip_layout(navigator):
    window = navigator.play_window
    history = window.scene.history
    for button in (window.scene.quit_button, window.scene.new_deal_button):
        rect = button.mapRectToScene(button._rect())
        assert rect.width() == rect.height()
        assert history.sceneBoundingRect().contains(rect)
        assert rect.bottom() < history.HEADER_TOP
    assert history.theme_rect().bottom() < history.sense_id_rect().top()


def test_theme_is_below_the_longest_sense(navigator):
    history = navigator.play_window.scene.history
    for sense in _senses_by_id().values():
        history.set_sense_band(sense_sentence(sense))
        assert history.band_rects()[-1].bottom() <= history.theme_rect().top(), sense.id
