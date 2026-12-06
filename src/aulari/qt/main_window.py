"""Main window: the login screen, or the sidebar with one page per section.

Layout from design.md sections 15.2 and 15.4. The window carries out what
changes the whole screen: log in and out, switch or add a campus, an expired
session and the end of a sync, with the dialogs of design.md 15.6: the
first connection (D13), the sync summary and the log out confirmation (RF2).
At start it also shows the personal-use notice once (RF12), points the
automatic sync task to this copy (D7) and looks for a new version.
"""

import functools
import logging
import sys
import time
from pathlib import Path

import keyring.errors
import requests
from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QStackedWidget,
    QWidget,
)

from aulari import __version__, auth, mac_url_handler, updates, url_handler
from aulari.app import AppError, CampusApp, CourseChoice, SyncResult
from aulari.config import default_site_url
from aulari.messages import error_message
from aulari.qt.dialogs import SHOW_FOLDER, SHOW_NEWS, SyncSummaryDialog, confirm_logout
from aulari.qt.login.login_screen import LoginScreen
from aulari.qt.organize_dialog import OrganizeCoursesDialog
from aulari.qt.pages.announcements_page import AnnouncementsPage
from aulari.qt.pages.base import Page
from aulari.qt.pages.calendar_page import CalendarPage
from aulari.qt.pages.courses_page import CoursesPage, open_folder
from aulari.qt.pages.grades_page import GradesPage
from aulari.qt.pages.news_page import NewsPage
from aulari.qt.pages.settings_page import SettingsPage
from aulari.qt.pages.submissions_page import SubmissionsPage
from aulari.qt.session import Session
from aulari.qt.sidebar import SECTION_KEYS, Sidebar, campus_name
from aulari.qt.worker import Worker
from aulari.scheduler import SchedulerError
from aulari.summary import progress_text
from aulari.sync import NotOwnerError, Progress
from aulari.texts import text

MIN_WIDTH = 1000
MIN_HEIGHT = 640
PROGRESS_WIDTH = 220

logger = logging.getLogger(__name__)


def newer_release_or_none() -> updates.Release | None:
    """Worker thread: return a newer release, or None (also when GitHub cannot be reached)."""
    result = None
    try:
        result = updates.newer_release()
    except (requests.RequestException, ValueError) as error:
        logger.info("Update check failed: %s", type(error).__name__)
    return result


def bring_to_front(window: QWidget) -> None:
    """macOS: show the window in front of the browser that just handed over a URL.

    The browser hands the URL over without activating the app, so the window
    would stay behind it; activate_app() does what a click on the Dock icon
    does (pull request #9).
    """
    if window.isMinimized():
        window.showNormal()
    window.raise_()
    window.activateWindow()
    if sys.platform == "darwin":
        try:
            mac_url_handler.activate_app()
        except OSError as error:
            logger.warning("Could not bring the app to the front: %s", error)


def first_connection(app: CampusApp, choices: list[CourseChoice]) -> bool:
    """Return True if the courses of this campus were never organized (D13)."""
    result = bool(choices) and not app.settings.classified_courses
    return result


class MainWindow(QMainWindow):
    """The only window of the application; dialogs open on top of it."""

    # The language changed: the caller builds a new window in the new language.
    restart_requested = Signal()

    def __init__(self, app: CampusApp) -> None:
        """Create the login screen and the main area; show the one the session needs."""
        super().__init__()
        self._app = app
        self.worker = Worker(self)
        self.session = Session(app, self.worker, self)
        self._organizing = False  # the first connection dialog is open
        self.setWindowTitle(text("app_title"))
        self.login = LoginScreen(app, self.worker)
        # The floor of the window size goes on a screen, not on the window: a
        # minimum set on the window would hide a wider one asked by the pages.
        self.login.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        self.login.logged_in.connect(self.show_main)
        self.login.back_requested.connect(self._back_to_previous)
        self.main_area = self._build_main_area()
        self.screens = QStackedWidget()
        self.screens.addWidget(self.login)
        self.screens.addWidget(self.main_area)
        self.setCentralWidget(self.screens)
        self._build_status_bar()
        self._connect_session()
        self._remove_leftover_handler()
        self.show_start()

    # --- building ------------------------------------------------------

    def _build_main_area(self) -> QWidget:
        """Return the sidebar with the pages and select the first section."""
        self.sidebar = Sidebar(self._app)
        self.courses_page = CoursesPage(self.session)
        self.submissions_page = SubmissionsPage(self.session)
        self.grades_page = GradesPage(self.session)
        self.news_page = NewsPage(self.session)
        self.announcements_page = AnnouncementsPage(self.session)
        self.calendar_page = CalendarPage(self.session)
        self.settings_page = SettingsPage(self.session)
        pages_by_key = {
            "nav_courses": self.courses_page,
            "nav_news": self.news_page,
            "nav_submissions": self.submissions_page,
            "nav_grades": self.grades_page,
            "nav_announcements": self.announcements_page,
            "nav_calendar": self.calendar_page,
        }
        self.pages = QStackedWidget()
        for key in SECTION_KEYS:
            self._add_page(pages_by_key[key])
        self._add_page(self.settings_page)

        self.sidebar.sections.currentRowChanged.connect(self._section_selected)
        self.sidebar.bottom.currentRowChanged.connect(self._bottom_selected)
        self.sidebar.site_chosen.connect(self._switch_site)
        self.sidebar.logout_requested.connect(self._logout)
        self.submissions_page.pending_count_changed.connect(self.sidebar.set_submissions_count)
        self.announcements_page.unread_count_changed.connect(self.sidebar.set_announcements_count)
        self.news_page.unseen_changed.connect(self.sidebar.set_news_new)
        self.courses_page.auto_sync_changed.connect(self._auto_sync_changed)
        settings = self.settings_page
        settings.logout_requested.connect(self._logout)
        settings.login_requested.connect(self.show_login)
        settings.site_chosen.connect(self._switch_site)
        settings.sites_changed.connect(self.show_start)
        settings.add_site_requested.connect(self._add_site)
        settings.restore_requested.connect(self._restore)
        settings.language_changed.connect(self.restart_requested.emit)
        settings.auto_sync_changed.connect(self._auto_sync_changed)
        settings.destination_changed.connect(self.courses_page.refresh_destination)

        result = QWidget()
        layout = QHBoxLayout(result)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.sidebar)
        layout.addWidget(self.pages, stretch=1)
        self.sidebar.sections.setCurrentRow(0)
        return result

    def _add_page(self, page: Page) -> None:
        """Add a page to the stack and send its messages to the status bar."""
        self.pages.addWidget(page)
        page.status_message.connect(self.statusBar().showMessage)

    def _build_status_bar(self) -> None:
        """Add the sync progress bar and the automatic sync state to the status bar."""
        self.progress = QProgressBar()
        self.progress.setFixedWidth(PROGRESS_WIDTH)
        self.progress.setVisible(False)
        self.auto_state = QLabel()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().addPermanentWidget(self.auto_state)
        self._auto_sync_changed()

    def _connect_session(self) -> None:
        """Follow the session: messages, expiry, progress and the end of a sync."""
        self.session.message.connect(self.statusBar().showMessage)
        self.session.expired.connect(self._session_expired)
        self.session.sync_started.connect(self._sync_started)
        self.session.sync_progress.connect(self._sync_progress)
        self.session.sync_finished.connect(self._sync_finished)
        self.session.sync_failed.connect(self._sync_failed)
        self.session.courses_changed.connect(self._courses_changed)
        self.worker.busy_changed.connect(self.sidebar.set_busy)

    def _remove_leftover_handler(self) -> None:
        """Remove a moodlemobile:// registration left by a closed or crashed login."""
        try:
            url_handler.unregister(self._app.app_dir)
        except OSError:
            # Not Windows or Linux, or the registry is not writable: nothing to clean.
            logger.debug("No URL handler cleanup possible")

    # --- start ---------------------------------------------------------

    def startup_checks(self) -> None:
        """Once per start: the personal-use notice, the sync task and new versions."""
        self._first_run_notice()
        self._refresh_auto_sync()
        self._check_updates()

    def _first_run_notice(self) -> None:
        """Show once that the material is for personal use only (RF12)."""
        if not self._app.settings.first_run_notice_seen:
            QMessageBox.information(self, text("app_title"), text("first_run_notice"))
            try:
                self._app.accept_first_run_notice()
            except OSError as error:
                logger.warning("Could not save settings: %s", error)

    def _refresh_auto_sync(self) -> None:
        """Point the automatic sync task to this copy of Aulari if it moved (D7)."""
        try:
            if self._app.refresh_auto_sync():
                logger.info("Automatic sync task now runs this program")
        except (SchedulerError, OSError) as error:
            logger.warning("Could not update the sync task: %s", error)

    def _check_updates(self) -> None:
        """Ask GitHub for a newer version, at most once a day (updates.py)."""
        now = time.time()
        if self._app.update_check_due(now):
            try:
                self._app.record_update_check(now)
            except OSError as error:
                logger.warning("Could not save settings: %s", error)
            self.session.run(newer_release_or_none, self._update_checked)

    def _update_checked(self, release: object) -> None:
        """Main thread: offer to open the download page of a newer version."""
        if isinstance(release, updates.Release):
            question = text("update_available", version=release.version, current=__version__)
            answer = QMessageBox.question(self, text("app_title"), question)
            if answer == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl(release.page_url))

    # --- screens -------------------------------------------------------

    def show_start(self) -> None:
        """Show the main area when the active campus has a session, otherwise the login."""
        logged_in = False
        try:
            logged_in = self._app.is_logged_in()
        except keyring.errors.KeyringError as error:
            QMessageBox.critical(self, text("app_title"), error_message(error))
        if logged_in:
            self.show_main()
        else:
            self.show_login()

    def receive_login_url(self, redirect_url: str) -> None:
        """macOS: come to the front and give the redirect to the login screen.

        On any other screen there is no login attempt, so it is ignored;
        only its shape is logged, never the token.
        """
        bring_to_front(self)
        if self.screens.currentWidget() is self.login:
            self.login.receive_url(redirect_url)
        else:
            logger.info(
                "Login URL ignored outside the login screen: %s", auth.redirect_shape(redirect_url)
            )

    def show_login(self) -> None:
        """Show the login screen for the active campus; the status bar is hidden."""
        self.login.show_step1(self._login_address())
        self.screens.setCurrentWidget(self.login)
        self.statusBar().setVisible(False)

    def _login_address(self) -> str:
        """Return the address to fill in at the login: the active campus once one is in use.

        On the very first start the field stays empty, with the suggestions.
        """
        settings = self._app.settings
        used = settings.known_courses or settings.other_sites
        result = settings.site_url if used or settings.site_url != default_site_url() else ""
        return result

    def show_main(self) -> None:
        """Show the sidebar and the pages, and load the courses of the active campus."""
        self.sidebar.refresh_campus()
        self.sidebar.set_submissions_count(0)
        self.sidebar.set_announcements_count(0)
        self.sidebar.set_news_new(False)
        self.screens.setCurrentWidget(self.main_area)
        self.statusBar().setVisible(True)
        self.session.load_courses()

    def _section_selected(self, row: int) -> None:
        """Show the page of a main section; Settings is no longer selected."""
        if row >= 0:
            self.sidebar.bottom.setCurrentRow(-1)
            self.pages.setCurrentIndex(row)

    def _bottom_selected(self, row: int) -> None:
        """Show the Settings page; no main section stays selected."""
        if row >= 0:
            self.sidebar.sections.setCurrentRow(-1)
            self.pages.setCurrentIndex(len(SECTION_KEYS) + row)

    def show_courses_page(self) -> None:
        """Select the Courses section."""
        self.sidebar.sections.setCurrentRow(0)

    # --- campus and session ----------------------------------------------

    def _switch_site(self, url: str) -> None:
        """Make another saved campus active and show its screen."""
        try:
            self._app.switch_site(url)
        except (AppError, OSError) as error:
            self.statusBar().showMessage(error_message(error))
        self.show_start()

    def _back_to_previous(self) -> None:
        """From the login, go back to the campus that was active before."""
        previous = self._app.previous_site()
        if previous is not None:
            self._switch_site(previous)

    def _add_site(self) -> None:
        """Ask for the address of another campus or academic year and log in to it."""
        url, accepted = QInputDialog.getText(
            self, text("app_title"), text("add_site_prompt"), text=self._app.suggested_site_url()
        )
        if accepted and url.strip():
            try:
                self._app.add_site(url)
                self.show_login()
            except (AppError, OSError) as error:
                self.statusBar().showMessage(error_message(error))

    def _logout(self) -> None:
        """Delete the stored session after confirming (RF2), then show the login."""
        if confirm_logout(campus_name(self._app.settings.site_url), self):
            try:
                self._app.logout()
                self.show_login()
            except keyring.errors.KeyringError as error:
                QMessageBox.critical(self, text("app_title"), error_message(error))

    def _session_expired(self) -> None:
        """Tell the user to log in again and show the login."""
        if self.screens.currentWidget() is self.main_area:
            QMessageBox.information(self, text("app_title"), text("error_invalid_token"))
            self.show_login()

    def _courses_changed(self, choices: object) -> None:
        """The first time the courses of a campus arrive, offer to organize them (D13)."""
        if not self._organizing and first_connection(self._app, list(choices)):
            self._organizing = True
            dialog = OrganizeCoursesDialog(
                list(choices),
                accept_key="organize_continue",
                reject_key="organize_later",
                title_key="organize_first_title",
                parent=self,
            )
            dialog.finished.connect(functools.partial(self._organized, dialog))
            dialog.open()

    def _organized(self, dialog: OrganizeCoursesDialog, _code: int) -> None:
        """Store the choice; 'Decide later' keeps the proposal, which Settings can change."""
        self._organizing = False
        self.session.classify(dialog.other_spaces(), dialog.subjects())
        dialog.deleteLater()

    def _auto_sync_changed(self) -> None:
        """Show the automatic sync state in the status bar and in both pages."""
        key = "status_auto_on" if self._app.settings.auto_sync_hours > 0 else "status_auto_off"
        self.auto_state.setText(text(key))
        self.courses_page.refresh_auto_sync()
        self.settings_page.refresh_auto_sync()

    # --- sync ----------------------------------------------------------

    def _restore(self) -> None:
        """Download again the files deleted from the folder (RF8)."""
        self.show_courses_page()
        self.session.start_sync(restore_missing=True)

    def _sync_started(self) -> None:
        """Show the progress bar."""
        self.progress.setRange(0, 0)  # busy until the first report
        self.progress.setVisible(True)

    def _sync_progress(self, report: object) -> None:
        """Update the progress bar and the line in the status bar."""
        if isinstance(report, Progress):
            self.progress.setRange(0, max(report.total, 1))
            self.progress.setValue(report.done + 1)
            self.statusBar().showMessage(progress_text(report))

    def _sync_finished(self, result: object) -> None:
        """Show the summary; an expired session asks for the login again."""
        self.progress.setVisible(False)
        self.statusBar().clearMessage()
        if isinstance(result, SyncResult) and result.summary.invalid_token:
            self._session_expired()
        else:
            self.show_summary(result)

    def show_summary(self, result: object) -> None:
        """Show the summary of a sync and do what the user asks when closing it."""
        dialog = SyncSummaryDialog(result, self)
        dialog.exec()
        if dialog.requested == SHOW_FOLDER:
            destination = self._app.settings.destination
            if destination and Path(destination).is_dir():
                open_folder(Path(destination))
            else:
                self.statusBar().showMessage(text("error_no_destination"))
        elif dialog.requested == SHOW_NEWS:
            self.sidebar.sections.setCurrentRow(SECTION_KEYS.index("nav_news"))

    def _sync_failed(self, error: Exception) -> None:
        """Offer to take over a folder owned by another computer (D2), or show the error."""
        self.progress.setVisible(False)
        if isinstance(error, NotOwnerError):
            answer = QMessageBox.question(self, text("app_title"), error_message(error))
            if answer == QMessageBox.StandardButton.Yes:
                self._take_over_and_sync()
        else:
            self.session.fail(error)

    def _take_over_and_sync(self) -> None:
        """Make this computer the owner of the folder and sync again."""
        try:
            self._app.take_over()
            self.session.start_sync()
        except (AppError, OSError) as error:
            self.statusBar().showMessage(error_message(error))

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt method name
        """Stop waiting for the browser before closing (socket and URL handler)."""
        self.login.stop_waiting()
        self.session.cancel_sync()
        super().closeEvent(event)
