"""Announcements page: titles of the news forums of the selected courses (RF16, 15.5).

Never the text: 'Open on the campus' opens the announcement in the browser
and marks it as read (only its id is stored). The list is fetched the
first time the page is shown and after every sync, as on Submissions.
"""

import dataclasses
import functools

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QShowEvent
from PySide6.QtWidgets import QButtonGroup, QPushButton, QTableWidgetItem, QWidget

from aulari.extras import AnnouncementRow
from aulari.organizer import to_local_time
from aulari.qt.pages.base import Page, fit_columns, note_label, read_only_table
from aulari.qt.primary_button import ChoiceButton
from aulari.qt.session import Session
from aulari.texts import text

UNREAD_MARK = "●"
DATE_FORMAT = "%d/%m/%Y %H:%M"
COLUMN_KEYS = ["column_subject", "column_course", "column_date"]


def subject_label(row: AnnouncementRow) -> str:
    """Return the subject, with a dot in front while it is unread."""
    result = row.subject if row.read else f"{UNREAD_MARK} {row.subject}"
    return result


class AnnouncementsPage(Page):
    """Table of announcements with the filter 'All / Unread'."""

    unread_count_changed = Signal(int)

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        """Create the filter, the open button and the empty table."""
        super().__init__(text("nav_announcements"), parent)
        self._session = session
        self._rows: list[AnnouncementRow] = []
        self._shown: list[AnnouncementRow] = []
        self._loaded = False
        self.all_button = ChoiceButton(text("announcements_filter_all"))
        self.unread_button = ChoiceButton(text("announcements_filter_unread"))
        self.filter = QButtonGroup(self)
        for button in (self.all_button, self.unread_button):
            button.clicked.connect(self._fill)
            self.filter.addButton(button)
            self.actions.addWidget(button)
        self.all_button.setChecked(True)
        self.open_button = QPushButton(text("announcements_open"))
        self.open_button.clicked.connect(self._open_selected)
        self.actions.addWidget(self.open_button)

        self.table = read_only_table([text(key) for key in COLUMN_KEYS])
        self.table.cellDoubleClicked.connect(self._open_row)
        self.note = note_label(text("loading"))
        self.body.addWidget(self.note)
        self.body.addWidget(self.table, stretch=1)
        self.body.addWidget(note_label(text("announcements_footnote")))
        session.sync_finished.connect(self._invalidate)
        session.courses_changed.connect(self._invalidate)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt method name
        """Fetch the list the first time the page is shown."""
        super().showEvent(event)
        if not self._loaded:
            self.load()

    def _invalidate(self, _value: object) -> None:
        """The courses changed: fetch again now if visible, else later."""
        self._loaded = False
        if self.isVisible():
            self.load()

    def load(self) -> None:
        """Fetch the announcements of the selected courses."""
        self._loaded = True
        self.note.setText(text("loading"))
        self.note.setVisible(True)
        task = functools.partial(self._session.app.announcements, self._session.choices)
        self._session.run(task, self._loaded_rows)

    def _loaded_rows(self, rows: object) -> None:
        """Main thread: keep the rows and show them."""
        self._rows = list(rows)
        self._fill()

    def _fill(self) -> None:
        """Show the rows that pass the filter and report the unread count."""
        unread = [row for row in self._rows if not row.read]
        self.set_summary(text("announcements_subtitle", unread=len(unread), total=len(self._rows)))
        self.unread_count_changed.emit(len(unread))
        self._shown = unread if self.unread_button.isChecked() else list(self._rows)
        bold = QFont(self.table.font())
        bold.setBold(True)
        self.table.setRowCount(len(self._shown))
        for index, row in enumerate(self._shown):
            date = to_local_time(row.time).strftime(DATE_FORMAT) if row.time else ""
            for column, value in enumerate([subject_label(row), row.course_alias, date]):
                item = QTableWidgetItem(value)
                if not row.read:
                    item.setFont(bold)
                self.table.setItem(index, column, item)
        fit_columns(self.table)
        self.note.setText(text("no_rows"))
        self.note.setVisible(not self._shown)

    def _open_selected(self) -> None:
        """Open the selected announcement."""
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self._open_row(rows[0].row(), 0)
        else:
            self.status_message.emit(text("announcements_pick_one"))

    def _open_row(self, index: int, _column: int) -> None:
        """Open an announcement on the campus and mark it as read."""
        row = self._shown[index]
        QDesktopServices.openUrl(QUrl(row.url))
        if not row.read:
            task = functools.partial(self._session.app.mark_announcements_read, [row.discussion_id])
            self._session.run(task, self._marked)
            updated = []
            for item in self._rows:
                kept = item
                if item.discussion_id == row.discussion_id:
                    kept = dataclasses.replace(item, read=True)
                updated.append(kept)
            self._rows = updated
            self._fill()

    def _marked(self, _value: object) -> None:
        """Main thread: the read mark is stored (the table already shows it)."""
