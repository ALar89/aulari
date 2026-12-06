"""Courses page: the course list, the sync, and the right column (design.md 15.5).

Left: one row per course with its checkbox (sync it or not), 'New' for
courses never seen, the folder alias (click to rename, RF4) and a button that
opens its folder. Right: upcoming deadlines (RF15), destination folder (RF13)
and automatic sync (D7; hidden on macOS, D14). The header has 'Sync every
year' and the main button 'Sync', which turns into 'Cancel' while syncing.

The 'Other spaces' group of D13 and the course code come in Phase 6.3c/6.3b.
"""

import functools
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from aulari import organizer
from aulari.app import CourseChoice
from aulari.messages import error_message
from aulari.qt.badge import GoldBadge
from aulari.qt.dialogs import warn_app_location
from aulari.qt.pages.base import Page, bold_label, card, note_label
from aulari.qt.primary_button import PrimaryButton
from aulari.qt.session import Session
from aulari.scheduler import ALLOWED_HOURS, SchedulerError, auto_sync_supported
from aulari.summary import deadline_line
from aulari.sync import Progress
from aulari.texts import text

RIGHT_COLUMN_WIDTH = 288
FOLDER_ICON_SIZE = 16


def open_folder(folder: Path) -> None:
    """Show a folder in the system file manager (never a downloaded file)."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


def courses_summary(site_url: str, choices: list[CourseChoice], selected: int) -> str:
    """Return the line under the title: 'Curso 2026-27 · 4 de 11 seleccionadas'."""
    result = text(
        "courses_subtitle",
        year=organizer.site_label(site_url),
        selected=selected,
        total=len(choices),
    )
    return result


class CourseRow(QWidget):
    """One course of the list."""

    def __init__(self, choice: CourseChoice, parent: QWidget | None = None) -> None:
        """Create the checkbox, the badges and, once synced, the folder buttons."""
        super().__init__(parent)
        self.choice = choice
        self.check = QCheckBox(organizer.name_without_code(choice.fullname))
        self.check.setChecked(choice.selected)
        self.code = QLabel(choice.code)
        self.code.setEnabled(False)  # secondary text colour
        self.syncing = QLabel(text("syncing_course"))
        self.syncing.setVisible(False)
        self.alias_button = None
        self.open_button = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.addWidget(self.check)
        layout.addWidget(self.code)
        layout.addStretch(1)
        layout.addWidget(self.syncing)
        if choice.is_new:
            layout.addWidget(GoldBadge(text("badge_new")))
        if choice.alias:
            self.alias_button = QPushButton(choice.alias)
            self.alias_button.setToolTip(text("rename_alias_tip"))
            self.alias_button.setAccessibleName(text("rename_alias_tip"))
            self.open_button = QToolButton()
            self.open_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
            self.open_button.setIconSize(QSize(FOLDER_ICON_SIZE, FOLDER_ICON_SIZE))
            self.open_button.setAutoRaise(True)
            named = text("open_course_folder_named", course=choice.fullname)
            self.open_button.setToolTip(named)
            self.open_button.setAccessibleName(named)
            layout.addWidget(self.alias_button)
            layout.addWidget(self.open_button)

    def set_enabled_controls(self, enabled: bool) -> None:
        """Enable or disable the checkbox and the folder buttons."""
        self.check.setEnabled(enabled)
        if self.alias_button is not None:
            self.alias_button.setEnabled(enabled)


class CoursesPage(Page):
    """The first page of the window."""

    auto_sync_changed = Signal()

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        """Create the header buttons, the list and the right column."""
        super().__init__(text("nav_courses"), parent)
        self._session = session
        self._app = session.app
        self._rows: list[CourseRow] = []
        self._list_widgets: list[QWidget] = []  # rows and group headings

        self.sync_all_button = QPushButton(text("sync_all_button"))
        self.sync_all_button.clicked.connect(session.start_sync_all)
        self.sync_button = PrimaryButton(text("sync_button"))
        self.sync_button.clicked.connect(self._sync)
        self.cancel_button = QPushButton(text("cancel_button"))
        self.cancel_button.clicked.connect(self._cancel)
        self.cancel_button.setVisible(False)
        self.actions.addWidget(self.sync_all_button)
        self.actions.addWidget(self.sync_button)
        self.actions.addWidget(self.cancel_button)

        columns = QHBoxLayout()
        columns.addWidget(self._build_list(), stretch=1)
        columns.addLayout(self._build_right_column())
        self.body.addLayout(columns, stretch=1)

        session.courses_changed.connect(self.show_courses)
        session.sync_started.connect(self._sync_started)
        session.sync_progress.connect(self._sync_progress)
        session.sync_ended.connect(self._sync_ended)
        session.worker.busy_changed.connect(self.set_busy)

    # --- widgets -------------------------------------------------------

    def _build_list(self) -> QWidget:
        """Return the course list panel, with 'Select all'."""
        frame, layout = card("")
        heading = QHBoxLayout()
        title = QLabel(text("courses_card_title"))
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        self.select_all_button = QPushButton(text("select_all"))
        self.select_all_button.setFlat(True)
        self.select_all_button.clicked.connect(self._select_all)
        heading.addWidget(title, stretch=1)
        heading.addWidget(self.select_all_button)
        self.rows_widget = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_widget)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(self.rows_widget)
        self.empty_note = note_label(text("courses_loading"))
        layout.addLayout(heading)
        layout.addWidget(self.empty_note)
        layout.addWidget(scroll, stretch=1)
        return frame

    def _build_right_column(self) -> QVBoxLayout:
        """Return the deadlines, destination and automatic sync panels."""
        result = QVBoxLayout()
        deadlines, deadlines_layout = card(text("deadlines_title"))
        self.deadlines = note_label(text("deadlines_loading"))
        self.deadlines.setEnabled(True)
        deadlines_layout.addWidget(self.deadlines)

        destination, destination_layout = card(text("destination_label"))
        self.destination = note_label(self._app.settings.destination or text("folder_none"))
        self.destination.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.open_destination_button = QPushButton(text("open_course_folder"))
        self.open_destination_button.clicked.connect(self._open_destination)
        self.choose_button = QPushButton(text("destination_change"))
        self.choose_button.clicked.connect(self._choose_destination)
        buttons = QHBoxLayout()
        buttons.addWidget(self.open_destination_button)
        buttons.addWidget(self.choose_button)
        buttons.addStretch(1)
        destination_layout.addWidget(self.destination)
        destination_layout.addLayout(buttons)

        self.auto_card, auto_layout = card(text("auto_sync_title"))
        self.auto_check = QCheckBox(text("auto_sync_label"))
        self.auto_check.setChecked(self._app.settings.auto_sync_hours > 0)
        self.auto_check.toggled.connect(self._auto_changed)
        self.auto_interval = QComboBox()
        for hours in ALLOWED_HOURS:
            self.auto_interval.addItem(text(f"auto_every_{hours}"), hours)
        current = self._app.settings.auto_sync_hours or ALLOWED_HOURS[0]
        self.auto_interval.setCurrentIndex(self.auto_interval.findData(current))
        self.auto_interval.activated.connect(self._auto_changed)
        auto_layout.addWidget(self.auto_check)
        auto_layout.addWidget(self.auto_interval)
        self.auto_card.setVisible(auto_sync_supported())

        for panel in (deadlines, destination, self.auto_card):
            panel.setFixedWidth(RIGHT_COLUMN_WIDTH)
            result.addWidget(panel)
        result.addStretch(1)
        return result

    # --- courses -------------------------------------------------------

    def show_courses(self, choices: object) -> None:
        """Show one row per course, subjects first and other spaces apart (D13)."""
        self._clear_rows()
        subjects = [choice for choice in choices if not choice.other_space]
        others = [choice for choice in choices if choice.other_space]
        for choice in subjects:
            self._add_row(choice)
        if others:
            self._add_to_list(bold_label(text("courses_other_spaces")))
            for choice in others:
                self._add_row(choice)
        self.empty_note.setText(text("courses_none"))
        self.empty_note.setVisible(not self._rows)
        new_courses = [choice for choice in choices if choice.is_new]
        if new_courses:
            self.status_message.emit(text("courses_new"))
        self._update_summary()
        self._load_deadlines()

    def _clear_rows(self) -> None:
        """Remove every row and group heading of the list."""
        while self._list_widgets:
            widget = self._list_widgets.pop()
            self.rows_layout.removeWidget(widget)
            widget.deleteLater()
        self._rows = []

    def _add_to_list(self, widget: QWidget) -> None:
        """Add a row or a heading at the end of the list (before its stretch)."""
        self.rows_layout.insertWidget(self.rows_layout.count() - 1, widget)
        self._list_widgets.append(widget)

    def _add_row(self, choice: CourseChoice) -> None:
        """Add the row of one course, with its checkbox as saved and its context menu."""
        row = CourseRow(choice)
        row.check.setChecked(choice.course_id in self._app.settings.selected_courses)
        row.check.toggled.connect(self._selection_changed)
        if row.alias_button is not None:
            row.alias_button.clicked.connect(functools.partial(self._ask_alias, choice))
            row.open_button.clicked.connect(functools.partial(self._open_course, choice))
        row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        row.customContextMenuRequested.connect(functools.partial(self._row_menu, row))
        self._add_to_list(row)
        self._rows.append(row)

    def _row_menu(self, row: CourseRow, position: QPoint) -> None:
        """Offer to move a course to the other group (D13)."""
        other = not row.choice.other_space
        key = "course_move_to_other" if other else "course_mark_subject"
        menu = QMenu(self)
        action = menu.addAction(text(key))
        if menu.exec(row.mapToGlobal(position)) is action:
            self.classify(row.choice, other)

    def classify(self, choice: CourseChoice, other: bool) -> None:
        """Make a course an other space (True) or a subject (False)."""
        if other:
            self._session.classify([choice.course_id], [])
        else:
            self._session.classify([], [choice.course_id])

    def _update_summary(self) -> None:
        """Show how many courses are selected under the title."""
        chosen = [row for row in self._rows if row.check.isChecked()]
        summary = courses_summary(self._app.settings.site_url, self._session.choices, len(chosen))
        self.set_summary(summary)

    def _selection_changed(self) -> None:
        """Save the selection every time a checkbox changes."""
        selected = [row.choice.course_id for row in self._rows if row.check.isChecked()]
        self._app.set_selection(selected)
        self._update_summary()

    def _select_all(self) -> None:
        """Tick every course and save the selection once."""
        for row in self._rows:
            row.check.blockSignals(True)
            row.check.setChecked(True)
            row.check.blockSignals(False)
        self._selection_changed()

    def _ask_alias(self, choice: CourseChoice) -> None:
        """Ask for a new folder alias and rename the course folder (RF4)."""
        new_alias, accepted = QInputDialog.getText(
            self, text("app_title"), text("alias_prompt", course=choice.fullname), text=choice.alias
        )
        if accepted and new_alias.strip() and new_alias.strip() != choice.alias:
            task = functools.partial(self._app.rename_course, choice.course_id, new_alias)
            self._session.run(task, self._alias_done)

    def _alias_done(self, alias: object) -> None:
        """Main thread: the folder was renamed; reload the list to show it."""
        self.status_message.emit(text("alias_done", alias=alias))
        self._session.load_courses()

    def _open_course(self, choice: CourseChoice) -> None:
        """Open the folder of one course."""
        folder = self._app.course_folder(choice)
        if folder is not None:
            open_folder(folder)
        else:
            self.status_message.emit(text("course_folder_missing"))

    # --- upcoming deadlines (RF15) -------------------------------------

    def _load_deadlines(self) -> None:
        """Fetch the upcoming deadlines of the selected courses."""
        self.deadlines.setText(text("deadlines_loading"))
        task = functools.partial(self._app.upcoming_deadlines, self._session.choices)
        self._session.run(task, self._deadlines_loaded, self._deadlines_failed)

    def _deadlines_loaded(self, deadlines: object) -> None:
        """Main thread: one line per deadline."""
        lines = [deadline_line(deadline) for deadline in deadlines]
        self.deadlines.setText("\n".join(lines) if lines else text("deadlines_none"))

    def _deadlines_failed(self, error: Exception) -> None:
        """Main thread: deadlines are optional; show a short note."""
        self.deadlines.setText(text("deadlines_unavailable"))
        self._session.fail(error)

    # --- destination (RF13) --------------------------------------------

    def _open_destination(self) -> None:
        """Open the destination folder."""
        destination = self._app.settings.destination
        if destination and Path(destination).is_dir():
            open_folder(Path(destination))
        else:
            self.status_message.emit(text("error_no_destination"))

    def _choose_destination(self) -> None:
        """Ask for the destination folder and remember it."""
        folder = QFileDialog.getExistingDirectory(self, text("destination_label"))
        if folder:
            self._app.set_destination(Path(folder))
            self.destination.setText(self._app.settings.destination)

    def refresh_destination(self) -> None:
        """Show the destination again (it may have changed in Settings)."""
        self.destination.setText(self._app.settings.destination or text("folder_none"))

    # --- automatic sync (D7) -------------------------------------------

    def _auto_changed(self) -> None:
        """Create, change or delete the automatic sync task."""
        hours = self.auto_interval.currentData()
        wanted = hours if self.auto_check.isChecked() else 0
        try:
            self._app.set_auto_sync(wanted)
            key = "auto_sync_on" if wanted else "auto_sync_off"
            self.status_message.emit(text(key, label=self.auto_interval.currentText()))
        except (SchedulerError, ValueError, OSError) as error:
            self.auto_check.blockSignals(True)
            self.auto_check.setChecked(self._app.settings.auto_sync_hours > 0)
            self.auto_check.blockSignals(False)
            self.status_message.emit(error_message(error))
            warn_app_location(error, self)
        self.auto_sync_changed.emit()

    def refresh_auto_sync(self) -> None:
        """Show the automatic sync setting again (it may have changed in Settings)."""
        self.auto_check.blockSignals(True)
        self.auto_check.setChecked(self._app.settings.auto_sync_hours > 0)
        self.auto_check.blockSignals(False)
        current = self._app.settings.auto_sync_hours or ALLOWED_HOURS[0]
        self.auto_interval.setCurrentIndex(self.auto_interval.findData(current))

    # --- sync ----------------------------------------------------------

    def _sync(self) -> None:
        """Sync the selected courses."""
        self._session.start_sync()

    def _cancel(self) -> None:
        """Ask the sync to stop after the current file."""
        self._session.cancel_sync()
        self.cancel_button.setEnabled(False)
        self.status_message.emit(text("sync_cancelling"))

    def _sync_started(self) -> None:
        """Show 'Cancel' instead of 'Sync'."""
        self.sync_button.setVisible(False)
        self.cancel_button.setVisible(True)
        self.cancel_button.setEnabled(True)
        self.status_message.emit(text("sync_starting"))

    def _sync_progress(self, report: object) -> None:
        """Mark the course being synced now."""
        if isinstance(report, Progress):
            alias = report.course_folder.rsplit("/", 1)[-1]
            for row in self._rows:
                row.syncing.setVisible(row.choice.alias == alias)

    def _sync_ended(self) -> None:
        """Show 'Sync' again and clear the marks."""
        self.cancel_button.setVisible(False)
        self.sync_button.setVisible(True)
        for row in self._rows:
            row.syncing.setVisible(False)

    def set_busy(self, busy: bool) -> None:
        """Lock what would start another task while one runs (not 'Cancel')."""
        enabled = not busy
        self.sync_button.setEnabled(enabled)
        self.sync_all_button.setEnabled(enabled)
        self.select_all_button.setEnabled(enabled)
        self.choose_button.setEnabled(enabled)
        self.auto_check.setEnabled(enabled)
        self.auto_interval.setEnabled(enabled)
        for row in self._rows:
            row.set_enabled_controls(enabled)
