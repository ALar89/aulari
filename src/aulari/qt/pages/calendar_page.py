"""Calendar page: a month of the selected courses' events (design.md 15.5, D3).

As in the design canvas: a grid of weeks that always starts on Monday,
with each event as a small label inside its day (submissions and VPL labs
on a tint of the accent, quizzes outlined in the accent, other events on grey), and on
the right the events of the chosen day in full (a click on a day or on one
of its labels chooses it; today at first), the kinds to show and 'Export
calendar'. A submission, quiz or VPL lab that is done is drawn in light green, and
one whose deadline passed without that in light red (app.event_state); the
'Show' card explains both. With several saved campuses, 'Campus' chooses which others are
shown next to the active one (their events come in the same grid). Events
are fetched the
first time the page is shown and after every sync, from 30 days ago to a
year ahead (the same window as calendari.ics).
"""

import functools
import math
from datetime import date, datetime, timedelta

from PySide6.QtCore import QDate, QLocale, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QMouseEvent, QPalette, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from aulari import calendar_export
from aulari.app import STATE_DONE, STATE_LATE, CalendarData, CalendarEntry
from aulari.organizer import to_local_time
from aulari.qt import theme
from aulari.qt.pages.base import Page, bold_label, card, note_label
from aulari.qt.primary_button import PrimaryButton
from aulari.qt.session import Session
from aulari.qt.sidebar import campus_name
from aulari.texts import current_language, text

FILTER_KEYS = {
    calendar_export.KIND_SUBMISSION: "calendar_filter_submission",
    calendar_export.KIND_QUIZ: "calendar_filter_quiz",
    calendar_export.KIND_OTHER: "calendar_filter_other",
}
KIND_KEYS = {
    calendar_export.KIND_SUBMISSION: "calendar_kind_submission",
    calendar_export.KIND_QUIZ: "calendar_kind_quiz",
    calendar_export.KIND_OTHER: "calendar_kind_other",
}
# Legend of the calendar states: state -> text key.
STATE_KEYS = {STATE_DONE: "calendar_legend_done", STATE_LATE: "calendar_legend_late"}
WEB_SCHEMES = ("http", "https")  # the only links 'Open on the campus' follows
DAYS_PER_WEEK = 7
MAX_CHIPS = 3  # labels shown inside a day; the rest is '+N'
RIGHT_COLUMN_WIDTH = 248
SWATCH_WIDTH = 22
SWATCH_HEIGHT = 12
NUMBER_SIZE = 22
TIME_FORMAT = "%H:%M"
TINT_ALPHA_LIGHT = 0.14  # opacity of the accent behind a submission
TINT_ALPHA_DARK = 0.24
NEUTRAL = "rgba(128, 128, 128, 0.18)"  # behind other events and days of other months
LINE = "rgba(128, 128, 128, 0.35)"  # lines between the days


def month_days(year: int, month: int) -> list[date]:
    """Return the days of the weeks that hold the month, from a Monday to a Sunday."""
    first = date(year, month, 1)
    next_first = date(year + month // 12, month % 12 + 1, 1)
    start = first - timedelta(days=first.weekday())
    weeks = math.ceil((first.weekday() + (next_first - first).days) / DAYS_PER_WEEK)
    result = [start + timedelta(days=offset) for offset in range(weeks * DAYS_PER_WEEK)]
    return result


def shifted_month(year: int, month: int, step: int) -> tuple[int, int]:
    """Return (year, month) moved by step months (-1 or 1)."""
    index = year * 12 + (month - 1) + step
    result = (index // 12, index % 12 + 1)
    return result


def capitalized(word: str) -> str:
    """Return the word with its first letter in upper case ('diciembre' -> 'Diciembre')."""
    result = word[:1].upper() + word[1:]
    return result


def month_title(year: int, month: int) -> str:
    """Return 'Diciembre de 2026' in the language of the app."""
    name = QLocale(current_language()).standaloneMonthName(month)
    result = text("calendar_month", month=capitalized(name), year=year)
    return result


def weekday_names() -> list[str]:
    """Return the short names of the days, from Monday to Sunday."""
    locale = QLocale(current_language())
    result = [
        capitalized(locale.dayName(day, QLocale.FormatType.ShortFormat))
        for day in range(1, DAYS_PER_WEEK + 1)
    ]
    return result


def entry_date(entry: CalendarEntry) -> datetime:
    """Return the local start of an event."""
    result = to_local_time(entry.timestart)
    return result


def day_title(day: date) -> str:
    """Return 'Domingo, 6 de diciembre de 2026' in the language of the app."""
    long_date = QLocale(current_language()).toString(
        QDate(day.year, day.month, day.day), QLocale.FormatType.LongFormat
    )
    result = capitalized(long_date)
    return result


def campus_link(entry: CalendarEntry) -> QUrl | None:
    """Return the web address of an event's activity, or None if it has no web link."""
    result = None
    url = QUrl(entry.url)
    if entry.url and url.scheme() in WEB_SCHEMES:
        result = url
    return result


def chip_colors(colors: dict[str, str], dark: bool, text_color: str) -> dict[str, str]:
    """Return the style sheet of each kind of event label (design canvas)."""
    accent = QColor(colors["accent"])
    alpha = TINT_ALPHA_DARK if dark else TINT_ALPHA_LIGHT
    tint = f"rgba({accent.red()}, {accent.green()}, {accent.blue()}, {alpha})"
    shape = "border-radius: 4px; padding: 2px 6px; font-weight: 600;"
    result = {
        calendar_export.KIND_SUBMISSION: (
            f"{shape} background: {tint}; color: {colors['accent']}; border: 1px solid transparent;"
        ),
        calendar_export.KIND_QUIZ: (
            f"{shape} background: transparent; color: {colors['accent']};"
            f" border: 1px solid {colors['accent']};"
        ),
        calendar_export.KIND_OTHER: (
            f"{shape} background: {NEUTRAL}; color: {text_color}; border: 1px solid transparent;"
        ),
    }
    for state in STATE_KEYS:
        fill = f"{shape} background: {colors[state]}; color: {colors['on_' + state]};"
        result[style_key(calendar_export.KIND_SUBMISSION, state)] = (
            f"{fill} border: 1px solid transparent;"
        )
        # A quiz keeps its outline, in the colour of its text.
        result[style_key(calendar_export.KIND_QUIZ, state)] = (
            f"{fill} border: 1px solid {colors['on_' + state]};"
        )
        result[state] = f"{fill} border: 1px solid transparent;"
    return result


def style_key(kind: str, state: str) -> str:
    """Return the key of the style of a kind of event in a state ('quiz:late')."""
    result = f"{kind}:{state}"
    return result


def entry_style(styles: dict[str, str], entry: CalendarEntry) -> str:
    """Return the style of an event: its kind's, or its kind's in its state."""
    result = styles.get(style_key(entry.kind, entry.state), styles[entry.kind])
    return result


def chip_label(entry: CalendarEntry) -> str:
    """Return 'AL · Lliurament 3', or only the name without a course."""
    result = f"{entry.course_alias} · {entry.name}" if entry.course_alias else entry.name
    return result


class ChipLabel(QLabel):
    """An event label that ends in '…' when its text does not fit."""

    def __init__(self, full_text: str, parent: QWidget | None = None) -> None:
        """Keep the full text; the label may be narrower than it."""
        super().__init__(full_text, parent)
        self.full_text = full_text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt method name
        """Shorten the text to the new width."""
        super().resizeEvent(event)
        room = self.contentsRect().width()
        self.setText(
            self.fontMetrics().elidedText(self.full_text, Qt.TextElideMode.ElideRight, room)
        )


class DayCell(QFrame):
    """One day of the grid; a click on it, or on one of its labels, chooses the day."""

    clicked = Signal(object)  # the date

    def __init__(self, day: date, parent: QWidget | None = None) -> None:
        """Remember the day of the cell."""
        super().__init__(parent)
        self.day = day
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt method name
        """Tell the page which day was chosen."""
        super().mousePressEvent(event)
        self.clicked.emit(self.day)


class CalendarPage(Page):
    """Month grid, the kinds to show and the export."""

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        """Create the month buttons, the empty grid and the right column."""
        super().__init__(text("nav_calendar"), parent)
        self._session = session
        self._entries: list[CalendarEntry] = []
        self._loaded = False
        today = date.today()
        self._year = today.year
        self._month = today.month
        self.selected_day = today
        self.chips: list[ChipLabel] = []
        self._day_widgets: list[QWidget] = []
        self.site_boxes: dict[str, QCheckBox] = {}  # other campuses that can be shown
        self._cells: list[QWidget] = []
        self.set_summary(text("calendar_subtitle"))

        self.previous_button = self._arrow(Qt.ArrowType.LeftArrow, "calendar_previous", -1)
        self.next_button = self._arrow(Qt.ArrowType.RightArrow, "calendar_next", 1)
        self.today_button = QToolButton()
        self.today_button.setText(text("calendar_today"))
        self.today_button.clicked.connect(self._go_today)
        for button in (self.previous_button, self.next_button, self.today_button):
            self.actions.addWidget(button)

        grid_card = QFrame()
        grid_card.setFrameShape(QFrame.Shape.StyledPanel)
        self.grid = QGridLayout(grid_card)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(0)
        columns = QHBoxLayout()
        columns.addWidget(grid_card, stretch=1)
        columns.addLayout(self._build_right_column())
        self.note = note_label(text("loading"))
        self.body.addWidget(self.note)
        self.body.addLayout(columns, stretch=1)
        session.sync_finished.connect(self._invalidate)
        session.courses_changed.connect(self._invalidate)
        session.marks_changed.connect(self._invalidate)
        theme.on_scheme_change(self._scheme_changed)
        session.worker.busy_changed.connect(self._set_busy)
        self._fill()

    # --- widgets -------------------------------------------------------

    def _arrow(self, arrow: Qt.ArrowType, key: str, step: int) -> QToolButton:
        """Return a button that moves the month shown by step."""
        result = QToolButton()
        result.setArrowType(arrow)
        result.setToolTip(text(key))
        result.setAccessibleName(text(key))
        result.clicked.connect(functools.partial(self._move, step))
        return result

    def _build_day_card(self) -> QFrame:
        """Return the card with the events of the chosen day, which scrolls if they are many."""
        result, layout = card("")
        self.day_title = bold_label("")
        self.day_title.setWordWrap(True)
        layout.addWidget(self.day_title)
        layout.addWidget(note_label(text("calendar_day_hint")))
        entries = QWidget()
        self.day_layout = QVBoxLayout(entries)
        self.day_layout.setContentsMargins(0, 0, 0, 0)
        self.day_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(entries)
        # The list lies on the card: no background of its own.
        scroll.viewport().setAutoFillBackground(False)
        entries.setAutoFillBackground(False)
        layout.addWidget(scroll, stretch=1)
        return result

    def _build_right_column(self) -> QVBoxLayout:
        """Return the cards 'Day' (the chosen day in full), 'Show' and 'Export'."""
        result = QVBoxLayout()
        day_card = self._build_day_card()
        day_card.setFixedWidth(RIGHT_COLUMN_WIDTH)
        result.addWidget(day_card, stretch=1)
        show_card, show_layout = card(text("calendar_show"))
        self.filter_boxes: dict[str, QCheckBox] = {}
        self.swatches: dict[str, QLabel] = {}
        for kind, key in FILTER_KEYS.items():
            box = QCheckBox(text(key))
            box.setChecked(True)
            box.toggled.connect(self._filter_changed)
            swatch = QLabel()
            swatch.setFixedSize(SWATCH_WIDTH, SWATCH_HEIGHT)
            row = QHBoxLayout()
            row.addWidget(box, stretch=1)
            row.addWidget(swatch)
            show_layout.addLayout(row)
            self.filter_boxes[kind] = box
            self.swatches[kind] = swatch
        self.state_swatches: dict[str, QLabel] = {}
        for state, key in STATE_KEYS.items():
            swatch = QLabel()
            swatch.setFixedSize(SWATCH_WIDTH, SWATCH_HEIGHT)
            row = QHBoxLayout()
            row.addWidget(QLabel(text(key)), stretch=1)
            row.addWidget(swatch)
            show_layout.addLayout(row)
            self.state_swatches[state] = swatch
        export_card, export_layout = card(text("calendar_export_title"))
        export_layout.addWidget(note_label(text("calendar_export_hint")))
        self.export_button = PrimaryButton(text("calendar_export"))
        self.export_button.clicked.connect(self._export)
        export_layout.addWidget(self.export_button)
        self.sites_card, self.sites_layout = card(text("calendar_sites"))
        self.sites_card.setVisible(False)
        for panel in (self.sites_card, show_card, export_card):
            panel.setFixedWidth(RIGHT_COLUMN_WIDTH)
            result.addWidget(panel)
        footnote = note_label(text("calendar_footnote"))
        footnote.setFixedWidth(RIGHT_COLUMN_WIDTH)
        result.addWidget(footnote)
        return result

    # --- data ----------------------------------------------------------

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
        self._fill_sites()
        task = functools.partial(self._session.app.calendar_of_sites, self._session.choices)
        self._session.run(task, self._loaded_entries)

    def _loaded_entries(self, data: object) -> None:
        """Main thread: keep the events, draw the month and name the campuses left out."""
        if isinstance(data, CalendarData):
            self._entries = list(data.entries)
            if data.failed_sites:
                names = ", ".join([campus_name(url) for url in data.failed_sites])
                self.status_message.emit(text("calendar_sites_failed", sites=names))
        self.note.setVisible(False)
        self._fill()

    # --- campuses ------------------------------------------------------

    def _fill_sites(self) -> None:
        """Show one box per saved campus: the active one always, the others as chosen."""
        app = self._session.app
        while self.sites_layout.count() > 1:  # keep the title
            item = self.sites_layout.takeAt(1)
            item.widget().hide()
            item.widget().deleteLater()
        self.site_boxes = {}
        shown = set(app.calendar_sites())
        for url in app.sites():
            box = QCheckBox(campus_name(url))
            if url == app.settings.site_url:
                box.setChecked(True)
                box.setEnabled(False)  # the active campus is always shown
            else:
                box.setChecked(url in shown)
                box.toggled.connect(self._sites_changed)
                self.site_boxes[url] = box
            self.sites_layout.addWidget(box)
        self.sites_card.setVisible(bool(self.site_boxes))

    def _sites_changed(self, _checked: bool) -> None:
        """Remember the campuses shown and fetch the events again."""
        chosen = [url for url, box in self.site_boxes.items() if box.isChecked()]
        try:
            self._session.app.set_calendar_sites(chosen)
        except OSError as error:
            self.status_message.emit(str(error))
        self.load()

    def _set_busy(self, busy: bool) -> None:
        """A task may switch campuses for a while: no campus change until it ends."""
        for box in self.site_boxes.values():
            box.setEnabled(not busy)

    # --- drawing -------------------------------------------------------

    def _fill(self) -> None:
        """Draw the month shown with the events of the kinds that are ticked."""
        app = QApplication.instance()
        dark = theme.is_dark(app)
        text_color = app.palette().color(QPalette.ColorRole.WindowText).name()
        styles = chip_colors(theme.colors_for(dark), dark, text_color)
        for kind, swatch in self.swatches.items():
            swatch.setStyleSheet(styles[kind] + " padding: 0;")
        for state, swatch in self.state_swatches.items():
            swatch.setStyleSheet(styles[state] + " padding: 0;")
        self.title.setText(month_title(self._year, self._month))
        kinds = {kind for kind, box in self.filter_boxes.items() if box.isChecked()}
        by_day: dict[date, list[CalendarEntry]] = {}
        for entry in self._entries:
            if entry.kind in kinds:
                by_day.setdefault(entry_date(entry).date(), []).append(entry)
        self._clear_grid()
        for column, name in enumerate(weekday_names()):
            header = QLabel(name)
            header.setEnabled(False)  # secondary text colour
            header.setContentsMargins(8, 6, 8, 6)
            self._add_cell(header, 0, column)
        for index, day in enumerate(month_days(self._year, self._month)):
            cell = self._day_cell(day, by_day.get(day, []), styles)
            self._add_cell(cell, 1 + index // DAYS_PER_WEEK, index % DAYS_PER_WEEK)
            self.grid.setRowStretch(1 + index // DAYS_PER_WEEK, 1)
        for column in range(DAYS_PER_WEEK):
            self.grid.setColumnStretch(column, 1)
        self._fill_day(by_day.get(self.selected_day, []), styles)

    def _fill_day(self, entries: list[CalendarEntry], styles: dict[str, str]) -> None:
        """Show the events of the chosen day with their full name, time and kind."""
        while self._day_widgets:
            widget = self._day_widgets.pop()
            self.day_layout.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
        self.day_title.setText(day_title(self.selected_day))
        widgets = [self._day_entry(entry, entry_style(styles, entry)) for entry in entries]
        if not widgets:
            widgets = [note_label(text("calendar_day_none"))]
        for widget in widgets:
            self.day_layout.insertWidget(self.day_layout.count() - 1, widget)
            self._day_widgets.append(widget)

    def _day_entry(self, entry: CalendarEntry, style: str) -> QWidget:
        """Return one event of the chosen day: kind and time, full name, link."""
        result = QWidget()
        layout = QVBoxLayout(result)
        layout.setContentsMargins(0, 6, 0, 6)
        kind = QLabel(f"{text(KIND_KEYS[entry.kind])} · {entry_date(entry).strftime(TIME_FORMAT)}")
        kind.setStyleSheet(style)
        name = QLabel(chip_label(entry))
        name.setWordWrap(True)
        name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(kind, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(name)
        if self.site_boxes and entry.site_url:
            layout.addWidget(note_label(campus_name(entry.site_url)))
        link = campus_link(entry)
        if link is not None:
            button = QPushButton(text("calendar_open"))
            button.clicked.connect(functools.partial(QDesktopServices.openUrl, link))
            layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignLeft)
        return result

    def _clear_grid(self) -> None:
        """Remove every cell of the grid."""
        while self._cells:
            cell = self._cells.pop()
            self.grid.removeWidget(cell)
            cell.hide()  # deleted later; hidden now so it is not drawn under the new one
            cell.deleteLater()
        self.chips = []
        index = 0
        while index < self.grid.rowCount():
            self.grid.setRowStretch(index, 0)
            index = index + 1

    def _add_cell(self, widget: QWidget, row: int, column: int) -> None:
        """Put a widget in the grid and remember it to remove it later."""
        self.grid.addWidget(widget, row, column)
        self._cells.append(widget)

    def _day_cell(self, day: date, entries: list[CalendarEntry], styles: dict[str, str]) -> QFrame:
        """Return one day: its number and a label for each of its events.

        The chosen day has an accent frame.
        """
        in_month = day.month == self._month
        background = "transparent" if in_month else NEUTRAL
        border = f"border-top: 1px solid {LINE}; border-right: 1px solid {LINE};"
        if day == self.selected_day:
            accent = theme.colors_for(theme.is_dark(QApplication.instance()))["accent"]
            border = f"border: 2px solid {accent};"
        result = DayCell(day)
        result.setObjectName("calendarDay")
        result.setStyleSheet(
            f"QFrame#calendarDay {{ background: {background}; border: none; {border} }}"
        )
        result.clicked.connect(self._choose_day)
        layout = QVBoxLayout(result)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)
        layout.addWidget(self._day_number(day, in_month), alignment=Qt.AlignmentFlag.AlignLeft)
        for entry in entries[:MAX_CHIPS]:
            layout.addWidget(self._chip(entry, entry_style(styles, entry)))
        if len(entries) > MAX_CHIPS:
            more = QLabel(text("calendar_more", count=len(entries) - MAX_CHIPS))
            more.setEnabled(False)
            layout.addWidget(more)
        layout.addStretch(1)
        return result

    def _day_number(self, day: date, in_month: bool) -> QLabel:
        """Return the number of a day: today in an accent circle, other months dimmed."""
        result = QLabel(str(day.day))
        result.setAlignment(Qt.AlignmentFlag.AlignCenter)
        result.setMinimumSize(NUMBER_SIZE, NUMBER_SIZE)
        if day == date.today():
            colors = theme.colors_for(theme.is_dark(QApplication.instance()))
            result.setStyleSheet(
                f"background: {colors['accent']}; color: {colors['on_accent']};"
                f" border-radius: {NUMBER_SIZE // 2}px; padding: 0 6px; font-weight: 600;"
            )
        elif not in_month:
            result.setEnabled(False)  # secondary text colour
        return result

    def _chip(self, entry: CalendarEntry, style: str) -> ChipLabel:
        """Return the label of one event; the tooltip has its time and full name."""
        result = ChipLabel(chip_label(entry))
        result.setStyleSheet(style)
        tip = f"{entry_date(entry).strftime(TIME_FORMAT)}  {chip_label(entry)}"
        result.setToolTip(tip)
        result.setAccessibleName(tip)
        self.chips.append(result)
        return result

    # --- actions -------------------------------------------------------

    def _choose_day(self, day: object) -> None:
        """Show the events of a day; a day of another month also shows that month."""
        self.selected_day = day
        self._year = day.year
        self._month = day.month
        self._fill()

    def _move(self, step: int) -> None:
        """Show the previous (-1) or the next (1) month."""
        self._year, self._month = shifted_month(self._year, self._month, step)
        self._fill()

    def _go_today(self) -> None:
        """Show the current month."""
        today = date.today()
        self.selected_day = today
        self._year = today.year
        self._month = today.month
        self._fill()

    def _filter_changed(self, _checked: bool) -> None:
        """A kind was ticked or unticked: draw the month again."""
        self._fill()

    def _scheme_changed(self, _scheme: Qt.ColorScheme) -> None:
        """Draw the month again in the colours of the new scheme."""
        self._fill()

    def _export(self) -> None:
        """Write calendari.ics again for the synced selected courses."""
        self._session.run(self._session.app.export_calendar_now, self._exported)

    def _exported(self, path: object) -> None:
        """Main thread: say where the file is."""
        self.status_message.emit(text("calendar_exported", path=path))
