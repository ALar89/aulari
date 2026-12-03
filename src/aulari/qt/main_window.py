"""Main window: the login screen, or the sidebar with one page per section.

Layout from design.md sections 15.2 and 15.4. The selected section is drawn
by the system style (a list row), so it looks native on each system.
"""

import logging

import keyring.errors
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from aulari.app import CampusApp
from aulari.qt.login.login_screen import LoginScreen
from aulari.qt.logo import LogoWidget
from aulari.qt.pages.base import Page, PendingPage
from aulari.qt.pages.settings_page import SettingsPage
from aulari.qt.worker import Worker
from aulari.texts import text
from aulari.ui import url_handler
from aulari.ui.messages import error_message

SIDEBAR_WIDTH = 236
LOGO_SIZE = 22
SIDEBAR_MARGIN = 12
MIN_WIDTH = 900
MIN_HEIGHT = 600
# Text keys of the main sections, in sidebar order (design.md section 15.2).
SECTION_KEYS = [
    "nav_courses",
    "nav_news",
    "nav_submissions",
    "nav_grades",
    "nav_announcements",
    "nav_calendar",
]


class MainWindow(QMainWindow):
    """The only window of the application; dialogs open on top of it."""

    def __init__(self, app: CampusApp) -> None:
        """Create the login screen and the main area; show the one the session needs."""
        super().__init__()
        self._app = app
        self.worker = Worker(self)
        self.setWindowTitle(text("app_title"))
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        self.login = LoginScreen(app, self.worker)
        self.login.logged_in.connect(self.show_main)
        self.main_area = self._build_main_area()
        self.screens = QStackedWidget()
        self.screens.addWidget(self.login)
        self.screens.addWidget(self.main_area)
        self.setCentralWidget(self.screens)
        self._remove_leftover_handler()
        self.show_start()

    def _build_main_area(self) -> QWidget:
        """Return the sidebar with the pages and select the first section."""
        self.pages = QStackedWidget()
        for key in SECTION_KEYS:
            self._add_page(PendingPage(text(key)))
        self.settings_page = SettingsPage(self._app)
        self._add_page(self.settings_page)

        self.sections = self._section_list([text(key) for key in SECTION_KEYS])
        self.bottom = self._section_list([text("nav_settings")])
        self.sections.currentRowChanged.connect(self._section_selected)
        self.bottom.currentRowChanged.connect(self._bottom_selected)

        result = QWidget()
        layout = QHBoxLayout(result)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._sidebar())
        layout.addWidget(self.pages, stretch=1)
        self.sections.setCurrentRow(0)
        return result

    def _remove_leftover_handler(self) -> None:
        """Remove a moodlemobile:// registration left by a closed or crashed login."""
        try:
            url_handler.unregister(self._app.app_dir)
        except OSError:
            # Not Windows or Linux, or the registry is not writable: nothing to clean.
            logging.getLogger(__name__).debug("No URL handler cleanup possible")

    def show_start(self) -> None:
        """Show the main area when there is a stored session, otherwise the login."""
        logged_in = False
        try:
            logged_in = self._app.is_logged_in()
        except keyring.errors.KeyringError as error:
            QMessageBox.critical(self, text("app_title"), error_message(error))
        if logged_in:
            self.show_main()
        else:
            self.show_login()

    def show_login(self) -> None:
        """Show the login screen at its first step; the status bar is hidden."""
        self.login.show_step1()
        self.screens.setCurrentWidget(self.login)
        self.statusBar().setVisible(False)

    def show_main(self) -> None:
        """Show the sidebar and the pages, with the status bar."""
        self.screens.setCurrentWidget(self.main_area)
        self.statusBar().setVisible(True)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt method name
        """Stop waiting for the browser before closing (socket and URL handler)."""
        self.login.stop_waiting()
        super().closeEvent(event)

    def _add_page(self, page: Page) -> None:
        """Add a page to the stack and send its messages to the status bar."""
        self.pages.addWidget(page)
        page.status_message.connect(self.statusBar().showMessage)

    def _section_list(self, names: list[str]) -> QListWidget:
        """Return a list with one row per section name, as tall as its rows."""
        result = QListWidget()
        result.addItems(names)
        result.setFrameShape(QListWidget.Shape.NoFrame)
        result.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        result.setFixedHeight(result.sizeHintForRow(0) * len(names) + 2 * result.frameWidth())
        return result

    def _sidebar(self) -> QWidget:
        """Return the sidebar: logo and name, the sections and, at the bottom, Settings."""
        result = QWidget()
        result.setFixedWidth(SIDEBAR_WIDTH)
        logo = LogoWidget(LOGO_SIZE)
        name = QLabel(text("app_title"))
        font = QFont(name.font())
        font.setBold(True)
        font.setPointSize(font.pointSize() + 2)
        name.setFont(font)
        brand = QHBoxLayout()
        brand.addWidget(logo)
        brand.addWidget(name, stretch=1)

        layout = QVBoxLayout(result)
        layout.setContentsMargins(SIDEBAR_MARGIN, SIDEBAR_MARGIN, SIDEBAR_MARGIN, SIDEBAR_MARGIN)
        layout.addLayout(brand)
        layout.addSpacing(SIDEBAR_MARGIN)
        layout.addWidget(self.sections)
        layout.addStretch(1)
        layout.addWidget(self.bottom)
        return result

    def _section_selected(self, row: int) -> None:
        """Show the page of a main section; Settings is no longer selected."""
        if row >= 0:
            self.bottom.setCurrentRow(-1)
            self.pages.setCurrentIndex(row)

    def _bottom_selected(self, row: int) -> None:
        """Show the Settings page; no main section stays selected."""
        if row >= 0:
            self.sections.setCurrentRow(-1)
            self.pages.setCurrentIndex(len(SECTION_KEYS) + row)
