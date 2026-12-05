"""News page: files downloaded in the last days, grouped by day (design.md 15.5, RF14).

The list comes from the registry (no network), so it is read again every
time the course list changes: at start and after each sync. What was
downloaded after the last 'Mark all as seen' is drawn in bold, and the
sidebar shows 'New' next to the section. Single files can be marked as not
seen (to keep them as a reminder) or as seen.
"""

import functools
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from aulari.app import NEWS_DAYS, NewsItem
from aulari.qt.pages.base import Page, note_label
from aulari.qt.pages.courses_page import open_folder
from aulari.qt.primary_button import ChoiceButton
from aulari.qt.session import Session
from aulari.texts import text

FILTER_ALL = "all"
FILTER_NEW = "new"
FILTER_VERSIONS = "versions"
FILTER_KEYS = {
    FILTER_ALL: "news_filter_all",
    FILTER_NEW: "news_filter_new",
    FILTER_VERSIONS: "news_filter_versions",
}
COLUMN_KEYS = ["column_file", "column_course", "column_section", "column_time"]
WEEK_DAYS = 7
TIME_FORMAT = "%H:%M"
DIALOG_WIDTH = 640
DIALOG_HEIGHT = 480
FOLDER_ROLE = Qt.ItemDataRole.UserRole
ITEM_ROLE = Qt.ItemDataRole.UserRole + 1  # index of the row in the loaded items


def day_group(moment: datetime, today: date) -> str:
    """Return the text key of the group of a download: today, yesterday, this week, earlier."""
    days = (today - moment.date()).days
    if days <= 0:
        result = "news_today"
    elif days == 1:
        result = "news_yesterday"
    elif days < WEEK_DAYS:
        result = "news_this_week"
    else:
        result = "news_earlier"
    return result


def passes_filter(item: NewsItem, kind: str) -> bool:
    """Return True if the item is shown with the filter 'all', 'new' or 'versions'."""
    result = kind == FILTER_ALL or (kind == FILTER_VERSIONS) == item.is_new_version
    return result


def file_label(item: NewsItem) -> str:
    """Return the file name, tagged when it is a new version."""
    result = item.name
    if item.is_new_version:
        result = f"{result} {text('change_new_version_tag')}"
    return result


class NewsFileDialog(QDialog):
    """Novedades.txt shown inside the app, read-only."""

    def __init__(self, content: str, parent: QWidget | None = None) -> None:
        """Create the text view and a close button."""
        super().__init__(parent)
        self.setWindowTitle(text("news_window_title"))
        self.resize(DIALOG_WIDTH, DIALOG_HEIGHT)
        view = QPlainTextEdit(content)
        view.setReadOnly(True)
        close = QPushButton(text("close_button"))
        close.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addWidget(view)
        layout.addWidget(close)


class NewsPage(Page):
    """Tree of recent downloads, with day groups and a filter."""

    unseen_changed = Signal(bool)  # True if something was downloaded after 'seen'

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        """Create the filter, the actions and the empty tree."""
        super().__init__(text("nav_news"), parent)
        self._session = session
        self._items: list[NewsItem] = []
        self.filter = QButtonGroup(self)
        self.filter_buttons: dict[str, ChoiceButton] = {}
        filters = QHBoxLayout()
        for kind, key in FILTER_KEYS.items():
            button = ChoiceButton(text(key))
            button.clicked.connect(self._fill)
            self.filter.addButton(button)
            self.filter_buttons[kind] = button
            filters.addWidget(button)
        filters.addStretch(1)
        self.mark_unseen_button = QPushButton(text("news_mark_unseen"))
        self.mark_unseen_button.clicked.connect(functools.partial(self._mark_selected, False))
        self.mark_one_seen_button = QPushButton(text("news_mark_one_seen"))
        self.mark_one_seen_button.clicked.connect(functools.partial(self._mark_selected, True))
        filters.addWidget(self.mark_unseen_button)
        filters.addWidget(self.mark_one_seen_button)
        self.filter_buttons[FILTER_ALL].setChecked(True)
        self.open_folder_button = QPushButton(text("open_folder"))
        self.open_folder_button.clicked.connect(self._open_selected)
        self.open_file_button = QPushButton(text("news_open_file"))
        self.open_file_button.clicked.connect(self._open_file)
        self.mark_seen_button = QPushButton(text("news_mark_seen"))
        self.mark_seen_button.clicked.connect(self._mark_seen)
        for button in (self.open_folder_button, self.open_file_button, self.mark_seen_button):
            self.actions.addWidget(button)

        self.tree = QTreeWidget()
        # Several files can be marked at once (Ctrl or Shift).
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setHeaderLabels([text(key) for key in COLUMN_KEYS])
        self.tree.header().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        self.tree.itemDoubleClicked.connect(self._open_item)
        self.note = note_label(text("loading"))
        self.body.addLayout(filters)
        self.body.addWidget(self.note)
        self.body.addWidget(self.tree, stretch=1)
        self.body.addWidget(note_label(text("news_footnote")))
        session.courses_changed.connect(self._courses_changed)

    def _courses_changed(self, _choices: object) -> None:
        """At start and after every sync: read the list again."""
        self.load()

    def load(self) -> None:
        """Read the recent downloads from the registry."""
        self._session.run(self._session.app.recent_news, self._loaded)

    def _loaded(self, items: object) -> None:
        """Main thread: keep the items, show them and report whether some are unseen."""
        self._items = list(items)
        unseen = [item for item in self._items if not item.seen]
        self.set_summary(
            text("news_subtitle", count=len(self._items), days=NEWS_DAYS, unseen=len(unseen))
        )
        self.unseen_changed.emit(bool(unseen))
        self._fill()

    def _selected_filter(self) -> str:
        """Return the filter whose button is checked."""
        result = FILTER_ALL
        for kind, button in self.filter_buttons.items():
            if button.isChecked():
                result = kind
        return result

    def _fill(self) -> None:
        """Show the items that pass the filter, under their day group."""
        kind = self._selected_filter()
        today = datetime.now().astimezone().date()
        groups: dict[str, QTreeWidgetItem] = {}
        self.tree.clear()
        for index, item in enumerate(self._items):
            if passes_filter(item, kind):
                key = day_group(item.downloaded_at, today)
                if key not in groups:
                    groups[key] = QTreeWidgetItem(self.tree, [text(key)])
                    groups[key].setFirstColumnSpanned(True)
                row = QTreeWidgetItem(
                    groups[key],
                    [
                        file_label(item),
                        item.course_alias,
                        item.section,
                        item.downloaded_at.strftime(TIME_FORMAT),
                    ],
                )
                row.setData(0, FOLDER_ROLE, str(item.folder) if item.folder else "")
                row.setData(0, ITEM_ROLE, index)
                if not item.seen:
                    self._make_bold(row)
        self.tree.expandAll()
        header = self.tree.header()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.note.setText(text("news_none"))
        self.note.setVisible(not groups)

    def _make_bold(self, row: QTreeWidgetItem) -> None:
        """Draw every column of a row in bold (not seen yet)."""
        font = QFont(self.tree.font())
        font.setBold(True)
        for column in range(len(COLUMN_KEYS)):
            row.setFont(column, font)

    def _open_item(self, row: QTreeWidgetItem, _column: int) -> None:
        """Open the folder that holds the file of a row (day groups have none)."""
        folder = row.data(0, FOLDER_ROLE)
        if folder:
            open_folder(Path(folder))
        elif row.parent() is not None:
            self.status_message.emit(text("course_folder_missing"))

    def _open_selected(self) -> None:
        """Open the folder of the selected file."""
        row = self.tree.currentItem()
        if row is not None and row.parent() is not None:
            self._open_item(row, 0)
        else:
            self.status_message.emit(text("news_pick_one"))

    def _open_file(self) -> None:
        """Show Novedades.txt inside the app (it is written by Aulari, RF14)."""
        path = self._session.app.news_file()
        if path is None:
            self.status_message.emit(text("news_none"))
        else:
            task = functools.partial(path.read_text, encoding="utf-8")
            self._session.run(task, self._show_file)

    def _show_file(self, content: object) -> None:
        """Main thread: show the text of Novedades.txt."""
        NewsFileDialog(str(content), self).exec()

    def _mark_seen(self) -> None:
        """Mark everything as seen, then read the list again."""
        self._session.run(self._session.app.mark_news_seen, self._seen_done)

    def _seen_done(self, _value: object) -> None:
        """Main thread: the mark is stored."""
        self.load()

    def _mark_selected(self, seen: bool) -> None:
        """Mark the selected files as seen (True) or not seen (False), e.g. as a reminder."""
        rows = [row for row in self.tree.selectedItems() if row.parent() is not None]
        chosen = [self._items[row.data(0, ITEM_ROLE)] for row in rows]
        if chosen:
            task = functools.partial(self._session.app.set_news_seen, chosen, seen)
            self._session.run(task, self._seen_done)
        else:
            self.status_message.emit(text("news_pick_one"))
