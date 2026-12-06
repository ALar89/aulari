"""Submissions page: assignments, quizzes and VPL labs of the selected courses (RF17, 15.5).

The list is fetched the first time the page is shown and after every sync,
not at start: it needs one request per assignment. 'Due in N days' is drawn
in gold for pending assignments due within DUE_SOON_DAYS. The user can mark
assignments as done (handed in outside the campus, or not needed): the mark
is kept in Aulari only, Moodle never hears of it. Quizzes and VPL labs come
from the calendar and are done only when the user marks them (one may try a
quiz again for a better grade; VPL cannot be read with the mobile token).
The calendar is told about every mark, to repaint it.
"""

import dataclasses
import functools
import time

from PySide6.QtCore import Signal
from PySide6.QtGui import QBrush, QColor, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QPushButton,
    QTableWidgetItem,
    QWidget,
)

from aulari.extras import SubmissionRow
from aulari.qt import theme
from aulari.qt.pages.base import Page, fit_columns, note_label, read_only_table
from aulari.qt.primary_button import ChoiceButton
from aulari.qt.session import Session
from aulari.summary import submission_rows
from aulari.texts import text

SUBMITTED = "submitted"
DUE_SOON_DAYS = 7
SECONDS_PER_DAY = 24 * 60 * 60
COLUMN_KEYS = ["column_task", "column_course", "column_due", "column_status", "column_grade"]
STATUS_COLUMN = COLUMN_KEYS.index("column_status")


def is_pending(row: SubmissionRow) -> bool:
    """Return True if the assignment is neither submitted nor marked as done."""
    result = row.status != SUBMITTED and not row.done
    return result


def days_left(duedate: int, now: float) -> int | None:
    """Return the whole days until the due date, or None if there is none or it passed."""
    result = None
    if duedate and duedate >= now:
        result = int((duedate - now) // SECONDS_PER_DAY)
    return result


def status_text(row: SubmissionRow, status: str, now: float) -> tuple[str, bool]:
    """Return the state to show and whether it is due soon (drawn in gold)."""
    result = (text("submission_done_local"), False) if row.done else (status, False)
    left = days_left(row.duedate, now)
    if is_pending(row) and left is not None and left <= DUE_SOON_DAYS:
        label = text("due_in_days", count=left)
        if left == 0:
            label = text("due_today")
        elif left == 1:
            label = text("due_tomorrow")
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
        self._shown: list[SubmissionRow] = []
        self._loaded = False
        self.pending_button = ChoiceButton(text("submissions_pending"))
        self.all_button = ChoiceButton(text("submissions_all"))
        self.filter = QButtonGroup(self)
        filters = QHBoxLayout()
        for button in (self.pending_button, self.all_button):
            self.filter.addButton(button)
            filters.addWidget(button)
        filters.addStretch(1)
        self.pending_button.setChecked(True)
        self.filter.buttonClicked.connect(self._fill)
        self.mark_done_button = QPushButton(text("submissions_mark_done"))
        self.mark_done_button.clicked.connect(functools.partial(self._mark_selected, True))
        self.unmark_button = QPushButton(text("submissions_unmark_done"))
        self.unmark_button.clicked.connect(functools.partial(self._mark_selected, False))
        self.actions.addWidget(self.mark_done_button)
        self.actions.addWidget(self.unmark_button)

        self.table = read_only_table([text(key) for key in COLUMN_KEYS])
        # Several rows can be marked at once (Ctrl or Shift).
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.note = note_label(text("loading"))
        self.body.addLayout(filters)
        self.body.addWidget(self.note)
        self.body.addWidget(self.table, stretch=1)
        self.body.addWidget(note_label(text("submissions_footnote")))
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
        """Main thread: keep the rows and show them."""
        self._rows = list(rows)
        self._fill()

    def _fill(self) -> None:
        """Show the rows that pass the filter and report the pending count."""
        pending = [row for row in self._rows if is_pending(row)]
        done = len(self._rows) - len(pending)
        self.set_summary(text("submissions_subtitle", pending=len(pending), done=done))
        self.pending_count_changed.emit(len(pending))
        only_pending = self.pending_button.isChecked()
        shown = [row for row in self._rows if is_pending(row) or not only_pending]
        self._shown = shown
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

    def _mark_selected(self, done: bool) -> None:
        """Mark the selected assignments, quizzes and VPLs as done (True) or remove the mark."""
        indexes = self.table.selectionModel().selectedRows()
        rows = [self._shown[index.row()] for index in indexes]
        assignments = sorted({row.assignment_id for row in rows if row.assignment_id})
        quizzes = sorted({row.quiz_id for row in rows if row.quiz_id})
        vpls = sorted({row.vpl_id for row in rows if row.vpl_id})
        if rows:
            task = functools.partial(
                self._session.app.set_submissions_done, assignments, done, quizzes, vpls
            )
            self._session.run(task, self._marked)
            updated = []
            for row in self._rows:
                kept = row
                if (
                    (row.assignment_id and row.assignment_id in assignments)
                    or (row.quiz_id and row.quiz_id in quizzes)
                    or (row.vpl_id and row.vpl_id in vpls)
                ):
                    kept = dataclasses.replace(row, done=done)
                updated.append(kept)
            self._rows = updated
            self._fill()
        else:
            self.status_message.emit(text("submissions_pick_one"))

    def _marked(self, value: object) -> None:
        """Main thread: the mark is stored (the table already shows it); tell the calendar."""
        self._session.marks_changed.emit(value)
