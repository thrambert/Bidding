import pytest
from bridgebots.deal_enums import Direction
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from bidding.bids.coaching import Coaching, Position
from bidding.bids.training import Theme
from bidding.utils import Asset
from bidding.views.menu_windows import OptionsPage
from bidding.views.play_windows import PlayWindow

OPTIONS = {"theme": Theme.OPEN_1SA, "position": Position.RESPONDER}


@pytest.fixture
def window():
    window = PlayWindow()
    window.show()
    yield window
    window._robot_timer.stop()
    window.hide()


@pytest.fixture(scope="module", autouse=True)
def app():
    Asset.set_project_root()
    return QApplication.instance() or QApplication([])


def _start(window, coaching: Coaching | None):
    """Starts a session, until South has to bid."""
    window.start_session(coaching)
    while window.chaining.current_player != Direction.SOUTH:
        window._play_robot_bid()
        window._robot_timer.stop()  # Else it would bid for South


def _click(window, raw_bid: str):
    view = window.centralWidget()
    button = window.scene.bidding_box.buttons[raw_bid]
    point = view.mapFromScene(button.sceneBoundingRect().center())
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)


def _strip_image(window):
    """Returns image of the strip below the columns, without theme and results."""
    history = window.scene.history
    history.set_theme_text("")
    history.set_result_texts([])
    view = window.centralWidget()
    top = history._columns_top() + history.COLUMN_HEIGHT + 2
    rect = history.boundingRect().adjusted(4, top, -4, 0)
    area = view.mapFromScene(history.mapRectToScene(rect)).boundingRect()
    return view.viewport().grab(area).toImage()


def _is_black(image) -> bool:
    return all(
        image.pixelColor(x, y).name() == "#000000"
        for x in range(0, image.width(), 2)
        for y in range(0, image.height(), 2)
    )


@pytest.mark.parametrize("theme", list(Theme))
def test_option_is_proposed_for_each_theme_and_hides_by_default(theme):
    page = OptionsPage()
    page.set_theme(theme)
    assert [button.text() for button in page.meanings_buttons.values()] == ["✓ Masquer", "Afficher"]
    assert page.coaching().show_meanings is False
    page.meanings_buttons[True].click()
    assert page.coaching().show_meanings is True


def test_single_click_plays_bid_when_meanings_are_hidden(window):
    _start(window, Coaching(**OPTIONS))
    _click(window, "3SA")
    assert window.chaining.raw_bids[2:] == ["3SA"]
    assert not window.scene.popup.isVisible()


def test_two_clicks_are_required_when_meanings_are_shown(window):
    _start(window, Coaching(**OPTIONS, show_meanings=True))
    _click(window, "3SA")
    assert len(window.chaining.raw_bids) == 2
    assert window.scene.popup.isVisible()
    _click(window, "3SA")
    assert window.chaining.raw_bids[2:] == ["3SA"]


def test_strip_describes_bid_only_when_meanings_are_shown(window):
    for shown in (True, False):
        _start(window, Coaching(**OPTIONS, show_meanings=shown))
        history = window.scene.history
        assert history.selected_bid() is not None and history.sense_id is not None
        assert history.bands_visible() == shown
        assert _is_black(_strip_image(window)) != shown


def test_free_bidding_shows_meanings_after_a_theme_hiding_them(window):
    window.start_session(Coaching(**OPTIONS))
    _start(window, None)
    assert window.scene.history.meanings_shown
    _click(window, "7SA")
    assert window.scene.popup.isVisible()
