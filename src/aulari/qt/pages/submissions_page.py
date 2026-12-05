"""Submissions page: assignments of the selected courses and their state (RF17, 15.5).

The list is fetched the first time the page is shown and after every sync,
not at start: it needs one request per assignment. 'Due in N days' is drawn
in gold for pending assignments due within DUE_SOON_DAYS.
"""

import functools
import time

from PySide6.QtCore import Signal
from PySide6.QtGui import QBrush, QColor, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QPushButton,
    QTableWidgetItem,
    QWidget,
)

from aulari.extras import SubmissionRow
from aulari.qt import theme
from aulari.qt.pages.base import Page, fit_columns, note_label, read_only_table
from aulari.qt.session import Session
from aulari.texts import text
from aulari.ui.summary import submission_rows

SUBMITTED = "submitted"
DUE_SOON_DAYS = 7
SECONDS_PER_DAY = 24 * 60 * 60
COLUMN_KEYS = ["column_task", "column_course", "column_due", "column_status", "column_grade"]
STATUS_COLUMN = COLUMN_KEYS.index("column_status")


def is_pending(row: SubmissionRow) -> bool:
    """Return True if the assignment has not been submitted yet."""
    result = row.status != SUBMITTED
    return result


def days_left(duedate: int, now: float) -> int | None:
    """Return the whole days until the due date, or None if there is none or it passed."""
    result = None
    if duedate and duedate >= now:
        result = int((duedate - now) // SECONDS_PER_DAY)
    return result


def status_text(row: SubmissionRow, status: str, now: float) -> tuple[str, bool]:
    """Return the state to show and whether it is due soon (drawn in gold)."""
    result = (status, False)
    left = days_left(row.duedate, now)
    if is_pending(row) and left is not None and left <= DUE_SOON_DAYS:
        label = text("due_today") if left == 0 else text("due_in_days", count=left)
        result = (label, True)
    return result


class SubmissionsPage(Page):
    """Table of assignments with the filter 'Pending / All'."""

    pending_count_changed = Signal(int)

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        """Create the filter and the empty table."""
        super().__init__(text("nav_submissions"), parent)
        self._session = session
        self._rows: list[SubmissionRow] = []
        self._loaded = False
        self.pending_button = QPushButton(text("submissions_pending"))
        self.all_button = QPushButton(text("submissions_all"))
        self.filter = QButtonGroup(self)
        for button in (self.pending_button, self.all_button):
            button.setCheckable(True)
            self.filter.addButton(button)
            self.actions.addWidget(button)
        self.pending_button.setChecked(True)
        self.filter.buttonClicked.connect(self._fill)

        self.table = read_only_table([text(key) for key in COLUMN_KEYS])
        self.note = note_label(text("loading"))
        self.body.addWidget(self.note)
        self.body.addWidget(self.table, stretch=1)
        session.sync_finished.connect(self._invalidate)
        session.courses_changed.connect(self._invalidate)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt method name
        """Fetch the list the first time the page is shown."""
        super().showEvent(event)
        if not self._loaded:
            self.load()

    def _invalidate(self, _value: object) -> None:
        """The courses or their files changed: fetch again now if visible, else later."""
        self._loaded = False
        if self.isVisible():
            self.load()

    def load(self) -> None:
        """Fetch the submissions of the selected courses."""
        self._loaded = True
        self.note.setText(text("loading"))
        self.note.setVisible(True)
        task = functools.partial(self._session.app.submissions, self._session.choices)
        self._session.run(task, self._loaded_rows)

    def _loaded_rows(self, rows: object) -> None:
        """Main thread: keep the rows, show them and report the pending count."""
        self._rows = list(rows)
        pending = [row for row in self._rows if is_pending(row)]
        done = len(self._rows) - len(pending)
        self.set_summary(text("submissions_subtitle", pending=len(pending), done=done))
        self.pending_count_changed.emit(len(pending))
        self._fill()

    def _fill(self) -> None:
        """Show the rows that pass the filter."""
        only_pending = self.pending_button.isChecked()
        shown = [row for row in self._rows if is_pending(row) or not only_pending]
        cells = submission_rows(shown)
        now = time.time()
        colors = theme.colors_for(theme.is_dark(QApplication.instance()))
        self.table.setRowCount(len(shown))
        for index, row in enumerate(shown):
            alias, name, due, status, grade, _comments = cells[index]
            label, soon = status_text(row, status, now)
            values = [name, alias, due, label, grade]
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(value))
            if soon:
                item = self.table.item(index, STATUS_COLUMN)
                item.setBackground(QBrush(QColor(colors["gold"])))
                item.setForeground(QBrush(QColor(colors["on_gold"])))
        self.note.setText(text("no_rows"))
        self.note.setVisible(not shown)
        fit_columns(self.table)
