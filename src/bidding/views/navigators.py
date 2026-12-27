"""This module switches between the menu and the play window."""

from bidding.bids.coaching import Coaching
from bidding.views.menu_windows import MenuWindow
from bidding.views.play_windows import PlayWindow


class Navigator:
    """
    Shows only one window at a time. The next one is always shown before the current one is
    hidden, as Qt may quit the app when no window is visible.
    """

    def __init__(self):
        self.menu = MenuWindow()
        self.play_window = PlayWindow()
        self.menu.free_bidding_chosen.connect(self.play)
        self.menu.coaching_chosen.connect(self.play)
        self.play_window.quit_requested.connect(self.show_menu)

    def show_menu(self):
        self.menu.show_home()
        self.menu.show()
        self.play_window.hide()

    def play(self, coaching: Coaching | None = None):
        """Plays deals of given coaching, or random ones."""
        self.play_window.start_session(coaching)
        self.play_window.show()
        self.menu.hide()
