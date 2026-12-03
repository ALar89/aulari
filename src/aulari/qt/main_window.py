"""Main window: sidebar with the sections, one page per section, status bar.

Layout from design.md section 15.2. The selected section is drawn by the
system style (a list row), so it looks native on each system.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from aulari.app import CampusApp
from aulari.qt.pages.base import Page, PendingPage
from aulari.qt.pages.settings_page import SettingsPage
from aulari.texts import text

SIDEBAR_WIDTH = 236
LOGO_SIZE = 32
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

    def __init__(self, app: CampusApp, icon: QIcon) -> None:
        """Create the sidebar, the pages and the status bar; show the first page."""
        super().__init__()
        self._app = app
        self.setWindowTitle(text("app_title"))
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        self.pages = QStackedWidget()
        for key in SECTION_KEYS:
            self._add_page(PendingPage(text(key)))
        self.settings_page = SettingsPage(app)
        self._add_page(self.settings_page)

        self.sections = self._section_list([text(key) for key in SECTION_KEYS])
        self.bottom = self._section_list([text("nav_settings")])
        self.sections.currentRowChanged.connect(self._section_selected)
        self.bottom.currentRowChanged.connect(self._bottom_selected)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._sidebar(icon))
        layout.addWidget(self.pages, stretch=1)
        self.setCentralWidget(central)
        self.statusBar()  # created now so pages can show messages in it
        self.sections.setCurrentRow(0)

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

    def _sidebar(self, icon: QIcon) -> QWidget:
        """Return the sidebar: logo and name, the sections and, at the bottom, Settings."""
        result = QWidget()
        result.setFixedWidth(SIDEBAR_WIDTH)
        logo = QLabel()
        logo.setPixmap(icon.pixmap(QSize(LOGO_SIZE, LOGO_SIZE)))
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
