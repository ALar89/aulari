"""Sidebar: logo, campus selector, sections, Settings and the account (design.md 15.2).

The selected section is drawn by the system style (a list row), so it looks
native on each system. Counters ('2' pending submissions) go after the
section name.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from aulari import organizer
from aulari.app import CampusApp
from aulari.qt import theme
from aulari.qt.badge import GoldBadge
from aulari.qt.logo import LogoWidget
from aulari.texts import text

SIDEBAR_WIDTH = 236
LOGO_SIZE = 22
MARGIN = 12
NAME_POINT_SIZE_STEP = 2
ROW_PADDING = 10  # pixels left and right of a section name
ROW_HEIGHT = 32  # pixels of a section row
SELECTED_ALPHA_LIGHT = 0.06  # opacity of the text colour behind the selected section
SELECTED_ALPHA_DARK = 0.08
BAR_WIDTH = 3  # pixels of the accent bar of the selected section
BOX_RADIUS = 8  # pixels of the rounded corners of the box around the sections
BOX_PADDING = 2  # pixels between that box and the rows
# Windows 11 draws the rows itself (a soft selection with an accent bar).
NATIVE_ROWS_STYLE = "windows11"
# Text keys of the main sections, in sidebar order (design.md section 15.2).
SECTION_KEYS = [
    "nav_courses",
    "nav_news",
    "nav_submissions",
    "nav_grades",
    "nav_announcements",
    "nav_calendar",
]
SUBMISSIONS_ROW = SECTION_KEYS.index("nav_submissions")
NEWS_ROW = SECTION_KEYS.index("nav_news")
ANNOUNCEMENTS_ROW = SECTION_KEYS.index("nav_announcements")
BADGE_MARGIN = 6  # pixels between the 'New' badge and the right edge of its row
SCHEME_SEPARATOR = "://"


def campus_name(site_url: str) -> str:
    """Return how a campus is shown: 'host · year', or only the host if it has no year."""
    host = site_url.split(SCHEME_SEPARATOR, 1)[-1].split("/", 1)[0]
    label = organizer.site_label(site_url)
    result = host if label == host else f"{host} · {label}"
    return result


def box_style() -> str:
    """Return the style sheet of the box around the section lists: rounded corners.

    The styles draw it as a square of the base colour (Windows 11 too).
    """
    result = (
        "QListWidget { background: palette(base); border: 1px solid palette(base);"
        f" border-radius: {BOX_RADIUS}px; padding: {BOX_PADDING}px; outline: 0; }}"
    )
    return result


def section_style(dark: bool, text_color: str, accent: str) -> str:
    """Return the style sheet of the section lists for styles without a good look.

    Fusion draws the rows with no padding and a full highlight bar, and
    macOS tight rows with the system's bright selection. This draws them as
    Windows 11 does: the rounded box, rows of one height with rounded
    corners, the selected one on a soft grey with an accent bar on its left.
    The text colour is set too: a widget with a style sheet keeps the
    colours it had when the sheet was set.
    """
    alpha = SELECTED_ALPHA_DARK if dark else SELECTED_ALPHA_LIGHT
    text = QColor(text_color)
    rgb = f"{text.red()}, {text.green()}, {text.blue()}"
    result = (
        box_style() + f"QListWidget::item {{ height: {ROW_HEIGHT}px; padding: 0 {ROW_PADDING}px;"
        f" border: none; border-left: {BAR_WIDTH}px solid transparent; border-radius: 6px;"
        f" color: {text_color}; }}"
        f"QListWidget::item:hover {{ background: rgba({rgb}, {alpha / 2}); }}"
        f"QListWidget::item:selected {{ background: rgba({rgb}, {alpha});"
        f" border-left: {BAR_WIDTH}px solid {accent}; color: {text_color}; }}"
    )
    return result


class SectionList(QListWidget):
    """A list with one row per section name, as tall as its rows."""

    def __init__(self, names: list[str], parent: QWidget | None = None) -> None:
        """Add the rows and fix the height to fit them."""
        super().__init__(parent)
        self.addItems(names)
        self.setFrameShape(QListWidget.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._apply_style()
        self.setFixedHeight(self.sizeHintForRow(0) * len(names) + 2 * self.frameWidth())
        theme.on_scheme_change(self._scheme_changed)

    def _apply_style(self) -> None:
        """Round the box; draw the rows too, unless the style draws them well (Windows 11)."""
        app = QApplication.instance()
        if app.style().name().lower() == NATIVE_ROWS_STYLE:
            self.setStyleSheet(box_style())
        else:
            dark = theme.is_dark(app)
            text_color = app.palette().color(QPalette.ColorRole.WindowText).name()
            accent = theme.colors_for(dark)["accent"]
            self.setStyleSheet(section_style(dark, text_color, accent))

    def _scheme_changed(self, _scheme: Qt.ColorScheme) -> None:
        """Take the colours of the new scheme."""
        self._apply_style()


class Sidebar(QWidget):
    """The left column of the main window."""

    site_chosen = Signal(str)  # URL of the campus picked in the selector
    logout_requested = Signal()

    def __init__(self, app: CampusApp, parent: QWidget | None = None) -> None:
        """Create every part; the campus selector shows the active campus."""
        super().__init__(parent)
        self._app = app
        self.setFixedWidth(SIDEBAR_WIDTH)
        self.campus = QComboBox()
        self.campus.setAccessibleName(text("campus_selector_name"))
        self.sections = SectionList([text(key) for key in SECTION_KEYS])
        self.bottom = SectionList([text("nav_settings")])
        self.news_badge = self._news_badge()
        self.sections.setItemWidget(self.sections.item(NEWS_ROW), self.news_badge)
        self.account_campus = QLabel()
        self.account_campus.setEnabled(False)  # secondary text colour
        self.logout_button = QPushButton(text("logout_button"))
        self.logout_button.setFlat(True)
        self.logout_button.clicked.connect(self.logout_requested.emit)
        self.refresh_campus()
        self.campus.activated.connect(self._campus_activated)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.addLayout(self._brand())
        layout.addWidget(self.campus)
        layout.addSpacing(MARGIN)
        layout.addWidget(self.sections)
        layout.addStretch(1)
        layout.addWidget(self.bottom)
        layout.addWidget(self._separator())
        layout.addLayout(self._account())

    def _brand(self) -> QHBoxLayout:
        """Return the logo and the app name."""
        result = QHBoxLayout()
        name = QLabel(text("app_title"))
        font = QFont(name.font())
        font.setBold(True)
        font.setPointSize(font.pointSize() + NAME_POINT_SIZE_STEP)
        name.setFont(font)
        result.addWidget(LogoWidget(LOGO_SIZE))
        result.addWidget(name, stretch=1)
        return result

    def _separator(self) -> QFrame:
        """Return a thin horizontal line."""
        result = QFrame()
        result.setFrameShape(QFrame.Shape.HLine)
        result.setFrameShadow(QFrame.Shadow.Sunken)
        return result

    def _account(self) -> QVBoxLayout:
        """Return 'My account', the campus and the log out button."""
        result = QVBoxLayout()
        title = QLabel(text("account_title"))
        font = QFont(title.font())
        font.setBold(True)
        title.setFont(font)
        result.addWidget(title)
        result.addWidget(self.account_campus)
        result.addWidget(self.logout_button, alignment=Qt.AlignmentFlag.AlignLeft)
        return result

    def refresh_campus(self) -> None:
        """Fill the campus selector with the saved campuses and select the active one."""
        self.campus.blockSignals(True)
        self.campus.clear()
        for url in self._app.sites():
            self.campus.addItem(campus_name(url), url)
        self.campus.setCurrentIndex(self.campus.findData(self._app.settings.site_url))
        self.campus.blockSignals(False)
        self.account_campus.setText(campus_name(self._app.settings.site_url))

    def _campus_activated(self, index: int) -> None:
        """Ask the window to switch to the campus picked by the user."""
        url = self.campus.itemData(index)
        if url != self._app.settings.site_url:
            self.site_chosen.emit(url)

    def _set_count(self, row: int, key: str, count: int) -> None:
        """Show a number after a section name (none for 0)."""
        label = text(key)
        if count > 0:
            label = f"{label}  ({count})"
        self.sections.item(row).setText(label)

    def set_submissions_count(self, count: int) -> None:
        """Show the number of pending submissions after 'Submissions'."""
        self._set_count(SUBMISSIONS_ROW, "nav_submissions", count)

    def set_announcements_count(self, count: int) -> None:
        """Show the number of unread announcements after 'Announcements'."""
        self._set_count(ANNOUNCEMENTS_ROW, "nav_announcements", count)

    def set_news_new(self, new: bool) -> None:
        """Show or hide the gold 'New' badge in the row of 'News'."""
        self.news_badge.setVisible(new)

    def _news_badge(self) -> QWidget:
        """Return the 'New' badge, drawn over the right end of the News row.

        It lets the clicks through, so the row is still selected as usual.
        """
        result = QWidget()
        result.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(result)
        layout.setContentsMargins(0, 0, BADGE_MARGIN, 0)
        layout.addStretch(1)
        layout.addWidget(GoldBadge(text("badge_new")), alignment=Qt.AlignmentFlag.AlignVCenter)
        result.setVisible(False)
        return result

    def set_busy(self, busy: bool) -> None:
        """Lock the campus selector and the log out button while a task runs."""
        self.campus.setEnabled(not busy)
        self.logout_button.setEnabled(not busy)
