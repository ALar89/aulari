"""Grades page: the current grade of each selected course and its detail (RF18, 15.5).

The list is fetched the first time the page is shown and after every sync.
A double click (or 'Show detail') opens the grade report of the course. The
progress bar of graded items is left out for now (decided on 2026-12-03).
"""

import functools

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from aulari.extras import CourseGrade
from aulari.qt.pages.base import Page, fit_columns, note_label, read_only_table
from aulari.qt.session import Session
from aulari.texts import text
from aulari.ui.summary import item_rows

DETAIL_WIDTH = 640
DETAIL_HEIGHT = 420
ITEM_COLUMN_KEYS = ["column_item", "column_grade", "column_range", "column_percentage"]


def fill_table(table: QTableWidget, rows: list[tuple[str, ...]]) -> None:
    """Put the rows in the table."""
    table.setRowCount(len(rows))
    for index, row in enumerate(rows):
        for column, value in enumerate(row):
            table.setItem(index, column, QTableWidgetItem(value))
    fit_columns(table)


class GradeItemsDialog(QDialog):
    """The grade report of one course."""

    def __init__(self, course_name: str, items: list, parent: QWidget | None = None) -> None:
        """Create the table of graded items and a close button."""
        super().__init__(parent)
        self.setWindowTitle(text("grade_items_title", course=course_name))
        self.resize(DETAIL_WIDTH, DETAIL_HEIGHT)
        table = read_only_table([text(key) for key in ITEM_COLUMN_KEYS])
        fill_table(table, item_rows(items))
        close = QPushButton(text("close_button"))
        close.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addWidget(table)
        layout.addWidget(close)


class GradesPage(Page):
    """Table of courses with their current grade."""

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        """Create the table, the detail button and the note."""
        super().__init__(text("nav_grades"), parent)
        self._session = session
        self._grades: list[CourseGrade] = []
        self._loaded = False
        self.detail_button = QPushButton(text("grades_detail"))
        self.detail_button.clicked.connect(self._open_selected)
        self.actions.addWidget(self.detail_button)
        self.table = read_only_table([text("column_course"), text("column_grade")])
        self.table.cellDoubleClicked.connect(self._open_row)
        self.note = note_label(text("loading"))
        self.body.addWidget(self.note)
        self.body.addWidget(self.table, stretch=1)
        self.body.addWidget(note_label(text("grades_footnote")))
        session.sync_finished.connect(self._invalidate)
        session.courses_changed.connect(self._invalidate)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt method name
        """Fetch the grades the first time the page is shown."""
        super().showEvent(event)
        if not self._loaded:
            self.load()

    def _invalidate(self, _value: object) -> None:
        """The courses changed: fetch again now if visible, else later."""
        self._loaded = False
        if self.isVisible():
            self.load()

    def load(self) -> None:
        """Fetch the current grade of every course."""
        self._loaded = True
        self.note.setText(text("loading"))
        self.note.setVisible(True)
        task = functools.partial(self._session.app.course_grades, self._session.choices)
        self._session.run(task, self._grades_loaded)

    def _grades_loaded(self, grades: object) -> None:
        """Main thread: show only the selected courses."""
        chosen = set(self._session.app.settings.selected_courses)
        self._grades = [grade for grade in grades if grade.course_id in chosen]
        fill_table(self.table, [(grade.course_name, grade.grade) for grade in self._grades])
        self.note.setText(text("no_rows"))
        self.note.setVisible(not self._grades)

    def _open_selected(self) -> None:
        """Open the detail of the selected course."""
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self._open_row(rows[0].row(), 0)
        else:
            self.status_message.emit(text("grades_pick_one"))

    def _open_row(self, row: int, _column: int) -> None:
        """Fetch the grade report of the course in that row."""
        grade = self._grades[row]
        task = functools.partial(self._session.app.grade_items, grade.course_id)
        done = functools.partial(self._items_loaded, grade.course_name)
        self._session.run(task, done)

    def _items_loaded(self, course_name: str, items: object) -> None:
        """Main thread: show the grade report in a dialog."""
        GradeItemsDialog(course_name, list(items), self).exec()
