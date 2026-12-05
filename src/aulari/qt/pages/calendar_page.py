"""Calendar page: a month of the selected courses' events (design.md 15.5, D3).

The month grid is Qt's own calendar, with the days that have events in the
accent colour; the table lists the events of the month shown. Events are
fetched the first time the page is shown and after every sync, from 30 days
ago to a year ahead (the same window as calendari.ics). 'Export calendar'
writes calendari.ics again without a full sync.
"""

import functools
from datetime import datetime

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtGui import QColor, QShowEvent, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QCalendarWidget,
    QHBoxLayout,
    QPushButton,
    QTableWidgetItem,
    QWidget,
)

from aulari import calendar_export
from aulari.app import CalendarEntry
from aulari.organizer import to_local_time
from aulari.qt import theme
from aulari.qt.pages.base import Page, fit_columns, note_label, read_only_table
from aulari.qt.primary_button import ChoiceButton
from aulari.qt.session import Session
from aulari.texts import current_language, text

FILTER_KEYS = {
    calendar_export.KIND_SUBMISSION: "calendar_filter_submission",
    calendar_export.KIND_QUIZ: "calendar_filter_quiz",
    calendar_export.KIND_OTHER: "calendar_filter_other",
}
KIND_KEYS = {
    calendar_export.KIND_SUBMISSION: "kind_submission",
    calendar_export.KIND_QUIZ: "kind_quiz",
    calendar_export.KIND_OTHER: "kind_other",
}
COLUMN_KEYS = ["column_event", "column_course", "column_date", "column_kind"]
DATE_FORMAT = "%d/%m %H:%M"


def entry_date(entry: CalendarEntry) -> datetime:
    """Return the local start of an event."""
    result = to_local_time(entry.timestart)
    return result


def in_month(entry: CalendarEntry, year: int, month: int) -> bool:
    """Return True if the event starts in that month (local time)."""
    start = entry_date(entry)
    result = start.year == year and start.month == month
    return result


class CalendarPage(Page):
    """Month grid, kind filters and the events of the month."""

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        """Create the actions, the calendar and the empty table."""
        super().__init__(text("nav_calendar"), parent)
        self._session = session
        self._entries: list[CalendarEntry] = []
        self._shown: list[CalendarEntry] = []
        self._loaded = False
        self.filter_buttons: dict[str, ChoiceButton] = {}
        filters = QHBoxLayout()
        for kind, key in FILTER_KEYS.items():
            button = ChoiceButton(text(key))
            button.setChecked(True)
            button.clicked.connect(self._fill)
            self.filter_buttons[kind] = button
            filters.addWidget(button)
        filters.addStretch(1)
        self.today_button = QPushButton(text("calendar_today"))
        self.today_button.clicked.connect(self._go_today)
        self.export_button = QPushButton(text("calendar_export"))
        self.export_button.clicked.connect(self._export)
        self.actions.addWidget(self.today_button)
        self.actions.addWidget(self.export_button)

        self.calendar = QCalendarWidget()
        self.calendar.setLocale(QLocale(current_language()))  # month and day names
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setGridVisible(True)
        self.calendar.currentPageChanged.connect(self._page_changed)
        self.calendar.clicked.connect(self._day_clicked)
        self.table = read_only_table([text(key) for key in COLUMN_KEYS])
        columns = QHBoxLayout()
        columns.addWidget(self.calendar, stretch=1)
        columns.addWidget(self.table, stretch=1)
        self.note = note_label(text("loading"))
        self.body.addLayout(filters)
        self.body.addWidget(self.note)
        self.body.addLayout(columns, stretch=1)
        self.body.addWidget(note_label(text("calendar_footnote")))
        session.sync_finished.connect(self._invalidate)
        session.courses_changed.connect(self._invalidate)
        theme.on_scheme_change(self._scheme_changed)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt method name
        """Fetch the events the first time the page is shown."""
        super().showEvent(event)
        if not self._loaded:
            self.load()

    def _invalidate(self, _value: object) -> None:
        """The courses changed: fetch again now if visible, else later."""
        self._loaded = False
        if self.isVisible():
            self.load()

    def load(self) -> None:
        """Fetch the events of the selected courses."""
        self._loaded = True
        self.note.setText(text("loading"))
        self.note.setVisible(True)
        task = functools.partial(self._session.app.calendar_entries, self._session.choices)
        self._session.run(task, self._loaded_entries)

    def _loaded_entries(self, entries: object) -> None:
        """Main thread: keep the events and show the current month."""
        self._entries = list(entries)
        self.note.setVisible(False)
        self._fill()

    def _kinds_shown(self) -> set[str]:
        """Return the kinds whose filter button is checked."""
        result = {kind for kind, button in self.filter_buttons.items() if button.isChecked()}
        return result

    def _fill(self) -> None:
        """Mark the days with events and list the events of the month shown."""
        kinds = self._kinds_shown()
        year = self.calendar.yearShown()
        month = self.calendar.monthShown()
        visible = [entry for entry in self._entries if entry.kind in kinds]
        self._mark_days(visible)
        self._shown = [entry for entry in visible if in_month(entry, year, month)]
        self.table.setRowCount(len(self._shown))
        for index, entry in enumerate(self._shown):
            values = [
                entry.name,
                entry.course_alias,
                entry_date(entry).strftime(DATE_FORMAT),
                text(KIND_KEYS[entry.kind]),
            ]
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(value))
        fit_columns(self.table)

    def _mark_days(self, entries: list[CalendarEntry]) -> None:
        """Draw the days with events in bold, in the accent colour."""
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())  # clear every day
        day_format = QTextCharFormat()
        day_format.setFontWeight(700)
        dark = theme.is_dark(QApplication.instance())
        day_format.setForeground(QColor(theme.colors_for(dark)["accent"]))
        for entry in entries:
            start = entry_date(entry)
            self.calendar.setDateTextFormat(QDate(start.year, start.month, start.day), day_format)

    def _page_changed(self, _year: int, _month: int) -> None:
        """Another month is shown: list its events."""
        self._fill()

    def _scheme_changed(self, _scheme: Qt.ColorScheme) -> None:
        """Draw the marked days in the accent of the new scheme."""
        self._fill()

    def _go_today(self) -> None:
        """Show and select today."""
        self.calendar.setSelectedDate(QDate.currentDate())
        self.calendar.showToday()

    def _day_clicked(self, day: QDate) -> None:
        """Select the first event of the clicked day in the table, if it has one."""
        found = False
        index = 0
        while index < len(self._shown) and not found:
            start = entry_date(self._shown[index])
            if (start.year, start.month, start.day) == (day.year(), day.month(), day.day()):
                self.table.selectRow(index)
                found = True
            index = index + 1
        if not found:
            self.table.clearSelection()

    def _export(self) -> None:
        """Write calendari.ics again for the synced selected courses."""
        self._session.run(self._session.app.export_calendar_now, self._exported)

    def _exported(self, path: object) -> None:
        """Main thread: say where the file is."""
        self.status_message.emit(text("calendar_exported", path=path))
