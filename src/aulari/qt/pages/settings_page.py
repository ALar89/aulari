"""Settings page (design.md section 15.5).

Left: campuses and courses (RF19, D6) and folders and names (RF13, RF20,
RF21). Right: sync (D7; hidden on macOS, D14) and new version notices,
courses (recover deleted files, RF8), appearance and language, and About.
'Subjects and other spaces…' moves courses between the two groups (D13).

Actions that change the window (log out, switch or add a campus, change the
language) are signals: the main window carries them out.
"""

import functools
from pathlib import Path

import keyring.errors
from PySide6.QtCore import QEvent, QObject, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from aulari import PROJECT_URL, __version__, organizer
from aulari.app import AppError, CampusApp
from aulari.config import THEMES
from aulari.messages import error_message
from aulari.qt import theme
from aulari.qt.dialogs import warn_app_location
from aulari.qt.organize_dialog import OrganizeCoursesDialog
from aulari.qt.pages.base import Page, bold_label, card, note_label
from aulari.qt.primary_button import ChoiceButton
from aulari.qt.session import Session
from aulari.qt.sidebar import campus_name
from aulari.scheduler import ALLOWED_HOURS, SchedulerError, auto_sync_supported
from aulari.texts import LANGUAGES, current_language, text

# Theme setting -> text key of its name, in the order shown.
THEME_KEYS = {"": "theme_system", "light": "theme_light", "dark": "theme_dark"}
# Space styles (RF21) -> text key of their name.
SPACE_STYLE_KEYS = {"": "space_style_keep", "_": "space_style_underscore", "-": "space_style_dash"}
RIGHT_COLUMN_WIDTH = 360


class VerticalScrollArea(QScrollArea):
    """A scroll area that scrolls only up and down.

    It is never narrower than its content, so the window cannot be made
    narrower than the columns (their width depends on the fonts of each system).
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """Create a frameless area whose content follows its width."""
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        """Return the width of the content plus the vertical scroll bar, and a small height."""
        result = super().minimumSizeHint()
        content = self.widget()
        if content is not None:
            width = content.minimumSizeHint().width() + self.verticalScrollBar().sizeHint().width()
            result = QSize(width, result.height())
        return result

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt method name
        """Pass on a new size of the content: its width is only final once it is shown."""
        if watched is self.widget() and event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
        result = super().eventFilter(watched, event)
        return result


class SettingsPage(Page):
    """Settings of the application, saved on this computer."""

    logout_requested = Signal()
    login_requested = Signal()
    site_chosen = Signal(str)
    sites_changed = Signal()
    add_site_requested = Signal()
    restore_requested = Signal()
    language_changed = Signal()
    auto_sync_changed = Signal()
    destination_changed = Signal()

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        """Create every group; the campus list is filled when the page is shown."""
        super().__init__(text("nav_settings"), parent)
        self._session = session
        self._app: CampusApp = session.app
        self.set_summary(text("settings_subtitle"))

        left = QVBoxLayout()
        left.addWidget(self._build_campus_group())
        left.addWidget(self._build_folders_group())
        left.addStretch(1)
        right = QVBoxLayout()
        for group in (
            self._build_sync_group(),
            self._build_courses_group(),
            self._build_appearance_group(),
            self._build_about_group(),
        ):
            group.setFixedWidth(RIGHT_COLUMN_WIDTH)
            right.addWidget(group)
        right.addStretch(1)
        columns = QHBoxLayout()
        columns.addLayout(left, stretch=1)
        columns.addLayout(right)
        content = QWidget()
        content.setLayout(columns)
        scroll = VerticalScrollArea()
        scroll.setWidget(content)
        self.body.addWidget(scroll, stretch=1)
        session.worker.busy_changed.connect(self.set_busy)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt method name
        """Show the campuses and folders as they are now."""
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        """Fill the campus list and the folder values again."""
        self._fill_campuses()
        self._fill_folders()
        self.refresh_auto_sync()

    # --- campuses and courses (RF19) ------------------------------------

    def _build_campus_group(self) -> QWidget:
        """Return the campus list group with 'Add campus or course…'."""
        frame, layout = card(text("settings_campus"))
        self.campus_grid = QGridLayout()
        self.add_site_button = QPushButton(text("site_add"))
        self.add_site_button.clicked.connect(self.add_site_requested.emit)
        layout.addLayout(self.campus_grid)
        layout.addWidget(self.add_site_button)
        return frame

    def _fill_campuses(self) -> None:
        """Show one row per saved campus: name, state and its actions."""
        while self.campus_grid.count():
            item = self.campus_grid.takeAt(0)
            item.widget().deleteLater()
        for row, url in enumerate(self._app.sites()):
            active = url == self._app.settings.site_url
            connected = self._has_session(url)
            state = text("site_connected") if connected else text("site_no_session")
            self.campus_grid.addWidget(bold_label(campus_name(url)), row, 0)
            self.campus_grid.addWidget(note_label(state), row, 1)
            self.campus_grid.addWidget(self._campus_action(url, active, connected), row, 2)
            remove = QPushButton(text("site_remove"))
            remove.clicked.connect(functools.partial(self._remove_site, url))
            self.campus_grid.addWidget(remove, row, 3)
        self.campus_grid.setColumnStretch(0, 1)

    def _has_session(self, url: str) -> bool:
        """Return True if the campus has a stored session (a keyring error counts as no)."""
        result = False
        try:
            result = self._app.site_has_session(url)
        except keyring.errors.KeyringError as error:
            self.status_message.emit(error_message(error))
        return result

    def _campus_action(self, url: str, active: bool, connected: bool) -> QPushButton:
        """Return 'Log out' or 'Log in' for the active campus, 'Use this one' for others."""
        if active and connected:
            result = QPushButton(text("logout_button"))
            result.clicked.connect(self.logout_requested.emit)
        elif active:
            result = QPushButton(text("login_sign_in"))
            result.clicked.connect(self.login_requested.emit)
        else:
            result = QPushButton(text("site_switch"))
            result.clicked.connect(functools.partial(self.site_chosen.emit, url))
        return result

    def _remove_site(self, url: str) -> None:
        """Forget a campus and its session after confirming."""
        label = organizer.site_label(url)
        answer = QMessageBox.question(
            self, text("app_title"), text("remove_site_confirm", site=label)
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self._app.remove_site(url)
                self.sites_changed.emit()
            except (AppError, OSError, keyring.errors.KeyringError) as error:
                self.status_message.emit(error_message(error))

    # --- folders and names (RF13, RF20, RF21) ----------------------------

    def _build_folders_group(self) -> QWidget:
        """Return the folder rows: destination, year folder, campus subfolder, spaces."""
        frame, layout = card(text("settings_folders"))
        grid = QGridLayout()
        self.destination_value = QLabel()
        self.year_value = QLabel()
        self.subfolder_value = QLabel()
        self.destination_button = QPushButton(text("destination_change"))
        self.destination_button.clicked.connect(self._choose_destination)
        self.year_button = QPushButton(text("destination_change"))
        self.year_button.clicked.connect(self._ask_year_folder)
        self.subfolder_button = QPushButton(text("destination_change"))
        self.subfolder_button.clicked.connect(self._ask_subfolder)
        self.space_box = QComboBox()
        for style, key in SPACE_STYLE_KEYS.items():
            self.space_box.addItem(text(key), style)
        self.space_box.activated.connect(self._space_style_selected)
        rows = [
            ("folder_destination", self.destination_value, self.destination_button),
            ("folder_year", self.year_value, self.year_button),
            ("folder_subfolder", self.subfolder_value, self.subfolder_button),
        ]
        for index, (key, value, button) in enumerate(rows):
            grid.addWidget(QLabel(text(key)), index, 0)
            grid.addWidget(value, index, 1)
            grid.addWidget(button, index, 2)
        grid.addWidget(QLabel(text("space_style_label")), len(rows), 0)
        grid.addWidget(self.space_box, len(rows), 1, 1, 2)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        return frame

    def _fill_folders(self) -> None:
        """Show the current folder names and space style."""
        settings = self._app.settings
        self.destination_value.setText(settings.destination or text("folder_none"))
        self.year_value.setText(self._app.year_folder())
        self.subfolder_value.setText(settings.campus_subfolder or text("folder_none"))
        self.space_box.setCurrentIndex(self.space_box.findData(settings.space_style))

    def _choose_destination(self) -> None:
        """Ask for the destination folder and remember it."""
        folder = QFileDialog.getExistingDirectory(self, text("destination_label"))
        if folder:
            self._app.set_destination(Path(folder))
            self._fill_folders()
            self.destination_changed.emit()

    def _ask_year_folder(self) -> None:
        """Ask for the folder name of this academic year and rename it (RF20)."""
        year = organizer.site_label(self._app.settings.site_url)
        current = self._app.year_folder()
        new_name, accepted = QInputDialog.getText(
            self, text("app_title"), text("year_folder_prompt", year=year), text=current
        )
        if accepted and new_name.strip() != current:
            task = functools.partial(self._app.rename_year_folder, new_name)
            self._session.run(task, self._year_folder_done)

    def _year_folder_done(self, name: object) -> None:
        """Main thread: the academic year folder was renamed."""
        self._fill_folders()
        self.status_message.emit(text("year_folder_done", name=name))

    def _ask_subfolder(self) -> None:
        """Ask for the campus subfolder name and move the material (RF20)."""
        current = self._app.settings.campus_subfolder
        new_name, accepted = QInputDialog.getText(
            self, text("app_title"), text("subfolder_prompt"), text=current
        )
        if accepted and new_name.strip() != current:
            task = functools.partial(self._app.set_campus_subfolder, new_name)
            self._session.run(task, self._subfolder_done)

    def _subfolder_done(self, name: object) -> None:
        """Main thread: the campus material is now in its new place."""
        self._fill_folders()
        message = text("subfolder_done", name=name) if name else text("subfolder_off")
        self.status_message.emit(message)

    def _space_style_selected(self, index: int) -> None:
        """Ask for confirmation and rename the downloaded material (RF21)."""
        style = self.space_box.itemData(index)
        if style != self._app.settings.space_style:
            answer = QMessageBox.question(self, text("app_title"), text("space_style_confirm"))
            if answer == QMessageBox.StandardButton.Yes:
                task = functools.partial(self._app.set_space_style, style)
                self._session.run(task, self._space_style_done, self._space_style_failed)
            else:
                self._fill_folders()

    def _space_style_done(self, _result: object) -> None:
        """Main thread: the names were changed."""
        self.status_message.emit(text("space_style_done"))

    def _space_style_failed(self, error: Exception) -> None:
        """Main thread: nothing was renamed; show the style still in use."""
        self._fill_folders()
        self._session.fail(error)

    # --- sync (D7) ------------------------------------------------------

    def _build_sync_group(self) -> QWidget:
        """Return automatic sync (not on macOS) and the new version notices."""
        frame, layout = card(text("settings_sync"))
        self.auto_check = QCheckBox(text("auto_sync_label"))
        self.auto_check.toggled.connect(self._auto_changed)
        self.auto_interval = QComboBox()
        for hours in ALLOWED_HOURS:
            self.auto_interval.addItem(text(f"auto_every_{hours}"), hours)
        self.auto_interval.activated.connect(self._auto_changed)
        self.updates_check = QCheckBox(text("check_updates_label"))
        self.updates_check.setChecked(self._app.settings.check_updates)
        self.updates_check.toggled.connect(self._updates_changed)
        frequency = QHBoxLayout()
        frequency.addWidget(QLabel(text("sync_frequency")))
        frequency.addWidget(self.auto_interval, stretch=1)
        self.auto_widgets = QWidget()
        auto_layout = QVBoxLayout(self.auto_widgets)
        auto_layout.setContentsMargins(0, 0, 0, 0)
        auto_layout.addWidget(self.auto_check)
        auto_layout.addLayout(frequency)
        self.auto_widgets.setVisible(auto_sync_supported())
        layout.addWidget(self.auto_widgets)
        layout.addWidget(self.updates_check)
        return frame

    def refresh_auto_sync(self) -> None:
        """Show the automatic sync setting as it is now."""
        self.auto_check.blockSignals(True)
        self.auto_check.setChecked(self._app.settings.auto_sync_hours > 0)
        self.auto_check.blockSignals(False)
        current = self._app.settings.auto_sync_hours or ALLOWED_HOURS[0]
        self.auto_interval.setCurrentIndex(self.auto_interval.findData(current))

    def _auto_changed(self) -> None:
        """Create, change or delete the automatic sync task."""
        hours = self.auto_interval.currentData()
        wanted = hours if self.auto_check.isChecked() else 0
        try:
            self._app.set_auto_sync(wanted)
            key = "auto_sync_on" if wanted else "auto_sync_off"
            self.status_message.emit(text(key, label=self.auto_interval.currentText()))
        except (SchedulerError, ValueError, OSError) as error:
            self.refresh_auto_sync()
            self.status_message.emit(error_message(error))
            warn_app_location(error, self)
        self.auto_sync_changed.emit()

    def _updates_changed(self, enabled: bool) -> None:
        """Save whether to ask GitHub once a day for a newer version."""
        try:
            self._app.set_check_updates(enabled)
        except OSError as error:
            self.status_message.emit(error_message(error))

    # --- courses (RF8) ---------------------------------------------------

    def _build_courses_group(self) -> QWidget:
        """Return 'Subjects and other spaces…' (D13) and 'Recover deleted files…'."""
        frame, layout = card(text("settings_courses"))
        self.organize_button = QPushButton(text("organize_open"))
        self.organize_button.clicked.connect(self._organize)
        self.restore_button = QPushButton(text("restore_deleted"))
        self.restore_button.clicked.connect(self.restore_requested.emit)
        layout.addWidget(self.organize_button)
        layout.addWidget(self.restore_button)
        return frame

    def _organize(self) -> None:
        """Let the user say which courses are subjects and which are other spaces."""
        if self._session.choices:
            dialog = OrganizeCoursesDialog(self._session.choices, parent=self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._session.classify(dialog.other_spaces(), dialog.subjects())
        else:
            self.status_message.emit(text("organize_no_courses"))

    # --- appearance and language -----------------------------------------

    def _build_appearance_group(self) -> QWidget:
        """Return the theme buttons (System / Light / Dark) and the language selector."""
        frame, layout = card(text("settings_appearance"))
        self.theme_group = QButtonGroup(self)
        self.theme_buttons: dict[str, QPushButton] = {}
        buttons = QHBoxLayout()
        for value in THEMES:
            button = ChoiceButton(text(THEME_KEYS[value]))
            button.setChecked(value == self._app.settings.theme)
            button.clicked.connect(functools.partial(self._theme_selected, value))
            self.theme_group.addButton(button)
            self.theme_buttons[value] = button
            buttons.addWidget(button)
        self.language_box = QComboBox()
        for code, name in LANGUAGES.items():
            self.language_box.addItem(name, code)
        self.language_box.setCurrentIndex(self.language_box.findData(current_language()))
        self.language_box.activated.connect(self._language_selected)
        language = QHBoxLayout()
        language.addWidget(QLabel(text("language_label")))
        language.addWidget(self.language_box, stretch=1)
        layout.addWidget(QLabel(text("theme_label")))
        layout.addLayout(buttons)
        layout.addLayout(language)
        return frame

    def _theme_selected(self, value: str) -> None:
        """Apply the chosen theme at once and remember it."""
        theme.apply_theme(QApplication.instance(), value)
        try:
            self._app.set_theme(value)
        except OSError as error:
            self.status_message.emit(error_message(error))

    def _language_selected(self, index: int) -> None:
        """Remember the language and ask the window to show itself again in it."""
        code = self.language_box.itemData(index)
        if code != current_language():
            try:
                self._app.set_language_preference(code)
            except OSError as error:
                self.status_message.emit(error_message(error))
            self.language_changed.emit()

    # --- about -------------------------------------------------------------

    def _build_about_group(self) -> QWidget:
        """Return the version, the licence and the link to the project."""
        frame, layout = card(text("settings_about"))
        github = QPushButton(text("about_github"))
        github.setFlat(True)
        github.clicked.connect(functools.partial(QDesktopServices.openUrl, QUrl(PROJECT_URL)))
        layout.addWidget(note_label(text("about_line", version=__version__)))
        layout.addWidget(github)
        return frame

    def set_busy(self, busy: bool) -> None:
        """Lock what would change files or the campus while a task runs."""
        enabled = not busy
        for widget in (
            self.add_site_button,
            self.destination_button,
            self.year_button,
            self.subfolder_button,
            self.space_box,
            self.organize_button,
            self.restore_button,
            self.language_box,
            self.auto_check,
            self.auto_interval,
        ):
            widget.setEnabled(enabled)
        buttons = [
            self.campus_grid.itemAt(index).widget() for index in range(self.campus_grid.count())
        ]
        for button in buttons:
            if isinstance(button, QPushButton):
                button.setEnabled(enabled)
