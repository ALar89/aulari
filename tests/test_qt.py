"""Tests for the Qt interface skeleton (Phase 6.1): theme, worker and main window.

They run without a screen ('offscreen' platform) and are skipped if PySide6
is not installed.
"""

import dataclasses
import functools
import os
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from aulari import calendar_export, extras, scheduler, updates
from aulari.app import (
    AppError,
    CalendarData,
    CalendarEntry,
    CourseChoice,
    NewsItem,
    SiteSyncResult,
    SyncResult,
)
from aulari.config import Settings
from aulari.extras import AnnouncementRow, CourseGrade, GradeItem, SubmissionRow
from aulari.moodle_client import InvalidTokenError
from aulari.sync import ChangedFile, SyncSummary
from aulari.tasks import UnexpectedError
from aulari.texts import text

QT_AVAILABLE = True
try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPalette
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox

    from aulari.qt import dialogs, language, main_window, run, theme
    from aulari.qt.badge import GoldBadge
    from aulari.qt.dialogs import SyncSummaryDialog
    from aulari.qt.main_window import MIN_WIDTH, SECTION_KEYS, MainWindow
    from aulari.qt.notice import NoticeWindow
    from aulari.qt.organize_dialog import OrganizeCoursesDialog
    from aulari.qt.pages import calendar_page, grades_page, news_page, submissions_page
    from aulari.qt.primary_button import ChoiceButton, DangerButton, PrimaryButton
    from aulari.qt.session import Session, is_expired
    from aulari.qt.sidebar import SectionList, section_style
    from aulari.qt.worker import Worker
except ImportError:
    QT_AVAILABLE = False

TIMEOUT_SECONDS = 5.0
VALUES = (1, 2, 3)  # results of the queued worker tasks
MIN_CONTRAST = 4.5  # design.md section 15.1: text contrast of at least 4.5:1
LINEAR_LIMIT = 0.04045  # sRGB channels up to this value are linear (WCAG 2)


# The moodlemobile:// handler lives in the user's registry or desktop files:
# the tests replace it so they never change the system.
URL_HANDLER_PATCHES = [
    mock.patch("aulari.qt.main_window.url_handler"),
    mock.patch("aulari.qt.login.login_screen.url_handler"),
]


def setUpModule() -> None:
    """Create the single QApplication of the tests, drawn off screen; fake the URL handler."""
    if QT_AVAILABLE:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if QApplication.instance() is None:
            QApplication([])
        for patcher in URL_HANDLER_PATCHES:
            patcher.start()


def tearDownModule() -> None:
    """Put the real URL handler module back."""
    if QT_AVAILABLE:
        for patcher in URL_HANDLER_PATCHES:
            patcher.stop()


def make_window(app: object) -> MainWindow:
    """Return a main window (the URL handler is replaced in setUpModule)."""
    result = MainWindow(app)
    return result


def process_events_until(condition: object) -> bool:
    """Let Qt deliver queued signals until condition() is true; return whether it is."""
    deadline = time.monotonic() + TIMEOUT_SECONDS
    reached = condition()
    while not reached and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)
        reached = condition()
    return reached


def relative_luminance(color: str) -> float:
    """Return the WCAG relative luminance of a '#RRGGBB' colour."""
    total = 0.0
    weights = (0.2126, 0.7152, 0.0722)
    for index in range(3):
        channel = int(color[1 + 2 * index : 3 + 2 * index], 16) / 255
        if channel <= LINEAR_LIMIT:
            linear = channel / 12.92
        else:
            linear = ((channel + 0.055) / 1.055) ** 2.4
        total = total + weights[index] * linear
    return total


def contrast(first: str, second: str) -> float:
    """Return the WCAG contrast ratio of two colours (1 to 21)."""
    lighter = max(relative_luminance(first), relative_luminance(second))
    darker = min(relative_luminance(first), relative_luminance(second))
    result = (lighter + 0.05) / (darker + 0.05)
    return result


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class ThemeTests(unittest.TestCase):
    """Colours, theme settings and the accent palette (design.md section 15.3)."""

    def tearDown(self) -> None:
        """Follow the system scheme again for the other tests."""
        theme.apply_theme(QApplication.instance(), "")

    def test_colours_of_each_scheme(self) -> None:
        """The light and dark accents are the ones of the design."""
        self.assertEqual(theme.colors_for(dark=False)["accent"], "#1F3A8A")
        self.assertEqual(theme.colors_for(dark=True)["accent"], "#8AB4F8")
        self.assertEqual(theme.colors_for(dark=False)["gold"], "#C9A227")
        self.assertEqual(theme.colors_for(dark=True)["on_accent"], "#0B1A33")

    def test_text_contrast(self) -> None:
        """Every text colour has at least 4.5:1 contrast on its background."""
        for dark in (False, True):
            colors = theme.colors_for(dark)
            for name in ("accent", "gold", "danger", "done", "late"):
                ratio = contrast(colors[name], colors[f"on_{name}"])
                self.assertGreaterEqual(ratio, MIN_CONTRAST, f"{name} dark={dark}")

    def test_scheme_for_setting(self) -> None:
        """'' follows the system; unknown values do too."""
        self.assertEqual(theme.scheme_for(""), Qt.ColorScheme.Unknown)
        self.assertEqual(theme.scheme_for("light"), Qt.ColorScheme.Light)
        self.assertEqual(theme.scheme_for("dark"), Qt.ColorScheme.Dark)
        self.assertEqual(theme.scheme_for("purple"), Qt.ColorScheme.Unknown)

    def test_accent_palette_sets_only_accent_roles(self) -> None:
        """Highlight and accent get the colour; the window colour is left to the style."""
        palette = theme.accent_palette(theme.colors_for(dark=False))
        self.assertEqual(palette.color(QPalette.ColorRole.Highlight).name().upper(), "#1F3A8A")
        self.assertEqual(palette.color(QPalette.ColorRole.Accent).name().upper(), "#1F3A8A")
        self.assertEqual(
            palette.color(QPalette.ColorRole.HighlightedText).name().upper(), "#FFFFFF"
        )
        self.assertFalse(palette.isBrushSet(QPalette.ColorGroup.Active, QPalette.ColorRole.Window))

    def test_apply_theme_sets_the_accent_of_the_scheme(self) -> None:
        """After applying a theme the application highlight matches its scheme."""
        app = QApplication.instance()
        theme.apply_theme(app, "dark")
        expected = theme.colors_for(theme.is_dark(app))["accent"]
        self.assertEqual(app.palette().color(QPalette.ColorRole.Highlight).name().upper(), expected)

    def test_section_style_uses_the_accent(self) -> None:
        """The selected section gets the accent text on a see-through accent background."""
        style = section_style(theme.colors_for(dark=False), dark=False, text_color="#000000")
        self.assertIn("color: #1F3A8A", style)
        self.assertIn("rgba(31, 58, 138, 0.12)", style)
        self.assertIn("color: #000000", style)

    def test_widgets_follow_a_theme_change(self) -> None:
        """Badge, buttons and the section lists (Fusion) take the colours of the new scheme.

        The offscreen platform does not change its scheme, so the change is
        simulated: the scheme reads as dark and its signal is sent.
        """
        app = QApplication.instance()
        with mock.patch("aulari.qt.sidebar.needs_section_style", return_value=True):
            badge = GoldBadge("x")
            button = PrimaryButton("y")
            sections = SectionList(["a", "b"])
            with mock.patch.object(theme, "is_dark", return_value=True):
                app.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
        dark = theme.colors_for(dark=True)
        self.assertIn(dark["gold"], badge.styleSheet())
        self.assertIn(dark["accent"], sections.styleSheet())
        role = QPalette.ColorRole.Button
        self.assertEqual(button.palette().color(role).name().upper(), dark["accent"])

    def test_choice_button_is_filled_when_checked(self) -> None:
        """A checked choice button takes the accent; unchecked, the normal colours again."""
        button = ChoiceButton("x")
        role = QPalette.ColorRole.Button
        accent = theme.colors_for(theme.is_dark(QApplication.instance()))["accent"]
        button.setChecked(True)
        self.assertEqual(button.palette().color(role).name().upper(), accent)
        button.setChecked(False)
        self.assertEqual(
            button.palette().color(role), QApplication.instance().palette().color(role)
        )


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class TitleBarTests(unittest.TestCase):
    """On Windows the title bars follow the scheme, after Qt handles the change."""

    def setUp(self) -> None:
        """Show a window (off screen) and record the title bar calls instead of making them."""
        self.window = make_window(FakeApp())
        self.window.show()
        QApplication.processEvents()  # run title bar timers left by earlier tests
        self.calls = []
        patcher = mock.patch.object(theme, "set_dwm_dark_mode", side_effect=self.record)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        """Close the window and follow the system scheme again."""
        self.window.close()
        self.window.deleteLater()
        theme.apply_theme(QApplication.instance(), "")
        QApplication.processEvents()

    def record(self, window_id: int, dark: bool) -> int:
        """Remember the call and report success (S_OK)."""
        self.calls.append((window_id, dark))
        return theme.S_OK

    def test_windows_sets_the_title_bar_after_the_change(self) -> None:
        """Nothing is set at once; after the queued events the window gets the dark title bar."""
        app = QApplication.instance()
        with mock.patch.object(theme.sys, "platform", "win32"):
            theme.apply_theme(app, "dark")
            immediate = list(self.calls)
            self.assertTrue(process_events_until(lambda: self.calls))
        window_id = int(self.window.windowHandle().winId())
        self.assertEqual(immediate, [])
        self.assertIn((window_id, theme.is_dark(app)), self.calls)

    def test_other_systems_leave_the_title_bar_alone(self) -> None:
        """On Linux and macOS the title bar is never touched."""
        for platform in ("linux", "darwin"):
            with mock.patch.object(theme.sys, "platform", platform):
                theme.apply_theme(QApplication.instance(), "dark")
                QApplication.processEvents()
        self.assertEqual(self.calls, [])


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class WorkerTests(unittest.TestCase):
    """The Qt worker hands results, errors and progress to the main thread."""

    def setUp(self) -> None:
        """Create a worker and lists that record what the callbacks receive."""
        self.worker = Worker()
        self.done = []
        self.errors = []
        self.progress = []
        self.threads = []

    def start(self, task: object) -> None:
        """Start a task with callbacks that record the value and the thread."""

        def on_done(value: object) -> None:
            """Record the result and the thread it arrived in."""
            self.done.append(value)
            self.threads.append(threading.current_thread())

        self.worker.start(task, on_done, self.errors.append, self.progress.append)

    def test_result_and_progress_reach_the_main_thread(self) -> None:
        """Progress and the result arrive in order, in the main thread."""

        def task() -> int:
            """Report two steps and return a value."""
            self.worker.report(1)
            self.worker.report(2)
            return 42

        self.start(task)
        self.assertTrue(self.worker.is_busy())
        self.assertTrue(process_events_until(lambda: self.done))
        self.assertEqual(self.done, [42])
        self.assertEqual(self.progress, [1, 2])
        self.assertIs(self.threads[0], threading.main_thread())
        self.assertFalse(self.worker.is_busy())

    def test_expected_error(self) -> None:
        """An expected error reaches on_error as it is."""
        failure = OSError("disk full")

        def task() -> None:
            """Fail with an expected error."""
            raise failure

        self.start(task)
        self.assertTrue(process_events_until(lambda: self.errors))
        self.assertIs(self.errors[0], failure)
        self.assertEqual(self.done, [])

    def test_unexpected_error(self) -> None:
        """A bug in the task gives UnexpectedError; the exception goes to the thread hook."""

        def task() -> None:
            """Fail with an error no task should raise."""
            raise ZeroDivisionError

        with mock.patch("threading.excepthook") as hook:
            self.start(task)
            self.assertTrue(process_events_until(lambda: self.errors))
        self.assertIsInstance(self.errors[0], UnexpectedError)
        self.assertTrue(hook.called)

    def test_one_task_at_a_time(self) -> None:
        """Starting a second task before the first one ends raises RuntimeError."""
        release = threading.Event()
        self.start(release.wait)
        with self.assertRaises(RuntimeError):
            self.start(lambda: None)
        release.set()
        self.assertTrue(process_events_until(lambda: self.done))

    def test_queue_runs_tasks_in_order(self) -> None:
        """Queued tasks run one after another; busy_changed is sent once each way."""
        busy = []
        self.worker.busy_changed.connect(busy.append)
        for value in VALUES:
            self.worker.enqueue(functools.partial(int, value), self.done.append, self.errors.append)
        self.assertTrue(process_events_until(lambda: len(self.done) == len(VALUES)))
        self.assertEqual(self.done, list(VALUES))
        self.assertEqual(busy, [True, False])
        self.assertFalse(self.worker.is_busy())


class FakeApp:
    """Stand-in for CampusApp with what the main window uses; it has a session."""

    def __init__(self, logged_in: bool = True) -> None:
        """Start with the default settings, two courses and no saved theme."""
        self.settings = Settings()
        self.app_dir = Path(tempfile.gettempdir()) / "aulari-tests-not-used"
        self.saved_themes = []
        self.logged_in = logged_in
        self.courses = [
            CourseChoice(1, "Algebra [MO11111]", is_new=False, selected=True, code="MO11111"),
            CourseChoice(2, "Physics", is_new=False, selected=False),
            CourseChoice(3, "VIU Espai", is_new=False, selected=False, other_space=True),
        ]
        self.classified = None
        self.settings.classified_courses = [1, 2, 3]  # no first connection dialog
        now = datetime.now().astimezone()
        self.news = [
            NewsItem("ALG", "01 - Tema 1", "notes.pdf", False, now, None, seen=False),
            NewsItem("ALG", "01 - Tema 1", "old.pdf", True, now - timedelta(days=10), None, True),
        ]
        self.seen_marks = 0
        self.single_marks = {}
        self.rows = [
            AnnouncementRow(7, "ALG", "Exam", int(now.timestamp()), "https://x.test/d?d=7"),
            AnnouncementRow(8, "ALG", "Welcome", int(now.timestamp()) - 99, "u", read=True),
        ]
        self.read_marks = []
        self.entries = [
            CalendarEntry(int(now.timestamp()), "ALG", "P1", calendar_export.KIND_SUBMISSION),
            CalendarEntry(int(now.timestamp()), "ALG", "Quiz 1", calendar_export.KIND_QUIZ),
        ]
        self.exports = 0
        self.tasks = [
            SubmissionRow("ALG", "P1", int(now.timestamp()) + 3600, "new", "—", False, 51),
            SubmissionRow("ALG", "P2", 0, "new", "—", False, 52),
            SubmissionRow("ALG", "P0", 0, "submitted", "8", False, 50),
        ]
        self.done_marks = set()
        self.quiz_marks = set()
        self.vpl_marks = set()
        self.settings.selected_courses = [1]

    def is_logged_in(self) -> bool:
        """Return whether there is a stored session."""
        return self.logged_in

    def site_has_session(self, _site_url: str) -> bool:
        """Return whether there is a stored session (only one site here)."""
        return self.logged_in

    def previous_site(self) -> str | None:
        """There is no other site to go back to."""
        return None

    def year_folder(self) -> str:
        """Return the folder of the academic year."""
        return "2026-27"

    def course_folder(self, _choice: object) -> Path | None:
        """No course has been synced."""
        return None

    def list_courses(self) -> list:
        """Return the two courses."""
        return list(self.courses)

    def upcoming_deadlines(self, _courses: list) -> list:
        """There are no deadlines."""
        return []

    def recent_news(self) -> list:
        """Return the news items; all are seen after mark_news_seen(), then single marks."""
        result = []
        for item in self.news:
            seen = self.single_marks.get(item.name, item.seen or self.seen_marks > 0)
            result.append(dataclasses.replace(item, seen=seen))
        return result

    def set_news_seen(self, items: list, seen: bool) -> None:
        """Remember single marks by file name."""
        for item in items:
            self.single_marks[item.name] = seen

    def mark_news_seen(self) -> None:
        """Count the marks."""
        self.seen_marks = self.seen_marks + 1

    def news_file(self) -> None:
        """There is no Novedades.txt."""
        return None

    def announcements(self, _courses: list) -> list:
        """Return the announcements with the read marks applied."""
        result = []
        for row in self.rows:
            result.append(
                dataclasses.replace(row, read=row.read or row.discussion_id in self.read_marks)
            )
        return result

    def mark_announcements_read(self, ids: list[int]) -> None:
        """Remember the ids."""
        self.read_marks.extend(ids)

    def submissions(self, _courses: list) -> list:
        """Return the assignments with the done marks applied."""
        result = []
        for row in self.tasks:
            result.append(dataclasses.replace(row, done=row.assignment_id in self.done_marks))
        return result

    def classify_courses(self, other_spaces: list[int], subjects: list[int]) -> None:
        """Remember the last classification."""
        self.classified = (list(other_spaces), list(subjects))

    def set_submissions_done(
        self,
        ids: list[int],
        done: bool,
        quiz_ids: list[int] | None = None,
        vpl_ids: list[int] | None = None,
    ) -> None:
        """Add or remove done marks; quiz and VPL marks are kept apart."""
        if done:
            self.done_marks.update(ids)
            self.quiz_marks.update(quiz_ids or [])
            self.vpl_marks.update(vpl_ids or [])
        else:
            self.done_marks.difference_update(ids)
            self.quiz_marks.difference_update(quiz_ids or [])
            self.vpl_marks.difference_update(vpl_ids or [])

    def calendar_of_sites(self, _courses: list) -> CalendarData:
        """Return the calendar entries; the other campuses chosen are listed as failed."""
        return CalendarData(list(self.entries), list(self.settings.calendar_sites))

    def sites(self) -> list[str]:
        """Return the saved campuses."""
        urls = [site["site_url"] for site in self.settings.other_sites]
        return sorted([self.settings.site_url, *urls])

    def calendar_sites(self) -> list[str]:
        """Return the other campuses shown in the calendar."""
        return list(self.settings.calendar_sites)

    def set_calendar_sites(self, site_urls: list[str]) -> None:
        """Remember the other campuses shown in the calendar."""
        self.settings.calendar_sites = sorted(site_urls)

    def course_grades(self, _courses: list) -> list:
        """Return the overall grade of the two courses."""
        return [CourseGrade(1, "Algebra", "7,50"), CourseGrade(2, "Physics", "-")]

    def grade_items(self, course_id: int) -> list:
        """Return one graded item."""
        return [GradeItem(f"P1 of {course_id}", "8,00", "0-10", "80 %")]

    def export_calendar_now(self) -> Path:
        """Count the exports and return a path."""
        self.exports = self.exports + 1
        return Path("calendari.ics")

    def set_selection(self, course_ids: list[int]) -> None:
        """Remember the selection as CampusApp would."""
        self.settings.selected_courses = sorted(course_ids)

    def set_theme(self, theme_value: str) -> None:
        """Remember the theme as CampusApp would."""
        self.settings.theme = theme_value
        self.saved_themes.append(theme_value)


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class MainWindowTests(unittest.TestCase):
    """The window has the sidebar sections, one page each, and the theme selector."""

    def setUp(self) -> None:
        """Create the window with a fake app."""
        self.app = FakeApp()
        self.window = make_window(self.app)

    def tearDown(self) -> None:
        """Close the window and follow the system scheme again."""
        self.window.close()
        self.window.deleteLater()
        theme.apply_theme(QApplication.instance(), "")

    def test_screen_follows_the_session(self) -> None:
        """With a session the main area shows; without one, the login; logging in switches."""
        self.assertIs(self.window.screens.currentWidget(), self.window.main_area)
        window = make_window(FakeApp(logged_in=False))
        self.assertIs(window.screens.currentWidget(), window.login)
        self.assertTrue(window.statusBar().isHidden())
        window.login.logged_in.emit()
        self.assertIs(window.screens.currentWidget(), window.main_area)
        self.assertFalse(window.statusBar().isHidden())
        window.deleteLater()

    def test_sections_and_pages(self) -> None:
        """Six sections plus Settings, each with its page; the first one is shown."""
        sidebar = self.window.sidebar
        self.assertEqual(sidebar.sections.count(), len(SECTION_KEYS))
        self.assertEqual(sidebar.sections.item(1).text(), text("nav_news"))
        self.assertEqual(sidebar.bottom.item(0).text(), text("nav_settings"))
        self.assertEqual(self.window.pages.count(), len(SECTION_KEYS) + 1)
        self.assertEqual(self.window.pages.currentIndex(), 0)
        self.assertEqual(self.window.pages.currentWidget().title.text(), text("nav_courses"))

    def test_only_one_section_is_selected(self) -> None:
        """Choosing Settings clears the main sections, and the other way round."""
        sidebar = self.window.sidebar
        sidebar.bottom.setCurrentRow(0)
        self.assertIs(self.window.pages.currentWidget(), self.window.settings_page)
        self.assertEqual(sidebar.sections.currentRow(), -1)
        sidebar.sections.setCurrentRow(5)
        self.assertIs(self.window.pages.currentWidget(), self.window.calendar_page)
        self.assertEqual(sidebar.bottom.currentRow(), -1)

    def test_theme_selector(self) -> None:
        """Picking a theme applies it and saves it; a save error goes to the status bar."""
        buttons = self.window.settings_page.theme_buttons
        self.assertTrue(buttons[""].isChecked())
        buttons["dark"].click()
        self.assertEqual(self.app.saved_themes, ["dark"])
        self.assertTrue(buttons["dark"].isChecked())
        with mock.patch.object(self.app, "set_theme", side_effect=OSError("read-only")):
            buttons["light"].click()
        self.assertNotEqual(self.window.statusBar().currentMessage(), "")

    def test_window_is_never_narrower_than_the_settings(self) -> None:
        """Shrinking the window stops where the Settings columns still fit."""
        self.window.show()
        self.window.sidebar.bottom.setCurrentRow(0)
        QApplication.processEvents()
        self.window.resize(300, 200)
        QApplication.processEvents()
        page = self.window.settings_page
        self.assertGreaterEqual(page.width(), page.minimumSizeHint().width())
        self.assertGreaterEqual(self.window.width(), MIN_WIDTH)

    def show_section(self, key: str) -> None:
        """Show the window and select a section; let its data arrive."""
        self.window.show()
        self.window.sidebar.sections.setCurrentRow(SECTION_KEYS.index(key))
        process_events_until(lambda: not self.window.worker.is_busy())
        QApplication.processEvents()

    def test_course_row_shows_the_code_apart(self) -> None:
        """The name is shown without its code, and the code next to it."""
        page = self.window.courses_page
        self.assertTrue(process_events_until(lambda: len(page._rows) == len(self.app.courses)))
        self.assertEqual(page._rows[0].check.text(), "Algebra")
        self.assertEqual(page._rows[0].code.text(), "MO11111")

    def test_other_spaces_go_last_under_a_heading(self) -> None:
        """Subjects come first, then the 'Other spaces' heading and the other spaces."""
        page = self.window.courses_page
        self.assertTrue(process_events_until(lambda: len(page._rows) == len(self.app.courses)))
        names = [row.choice.course_id for row in page._rows]
        self.assertEqual(names, [1, 2, 3])
        heading = page._list_widgets[2]
        self.assertEqual(heading.text(), text("courses_other_spaces"))

    def test_move_a_course_to_other_spaces(self) -> None:
        """Moving a course saves it and redraws the list with the course at the end."""
        page = self.window.courses_page
        self.assertTrue(process_events_until(lambda: len(page._rows) == len(self.app.courses)))
        page.classify(page._rows[0].choice, True)
        self.assertTrue(process_events_until(lambda: self.app.classified is not None))
        self.assertEqual(self.app.classified, ([1], []))
        self.assertTrue(process_events_until(lambda: page._rows[-2].choice.other_space))
        self.assertEqual([row.choice.course_id for row in page._rows], [2, 1, 3])

    def test_organize_dialog(self) -> None:
        """The dialog starts from the proposal and returns both lists."""
        dialog = OrganizeCoursesDialog(self.app.courses)
        self.assertEqual(dialog.other_spaces(), [3])
        self.assertEqual(dialog.subjects(), [1, 2])
        self.assertEqual(dialog.count.text(), text("organize_count", subjects=2, others=1))
        dialog.other_buttons[2].click()
        self.assertEqual(dialog.other_spaces(), [2, 3])
        self.assertEqual(dialog.subjects(), [1])
        self.assertEqual(dialog.count.text(), text("organize_count", subjects=1, others=2))
        dialog.deleteLater()

    def test_choice_buttons_never_become_the_default(self) -> None:
        """With the focus on a row's button, 'Save' stays the default (macOS paints it blue)."""
        dialog = OrganizeCoursesDialog(self.app.courses)
        dialog.show()
        dialog.other_buttons[1].setFocus()
        QApplication.processEvents()
        self.assertFalse(dialog.other_buttons[1].autoDefault())
        self.assertFalse(dialog.other_buttons[1].isDefault())
        self.assertTrue(dialog.save_button.isDefault())
        dialog.close()
        dialog.deleteLater()

    def test_first_connection_dialog(self) -> None:
        """Courses never organized: the dialog opens once and 'Decide later' keeps the proposal."""
        app = FakeApp()
        app.settings.classified_courses = []
        window = make_window(app)
        self.assertTrue(process_events_until(lambda: window._organizing))
        dialog = window.findChild(OrganizeCoursesDialog)
        self.assertEqual(dialog.windowTitle(), text("organize_first_title"))
        dialog.reject()
        self.assertTrue(process_events_until(lambda: app.classified is not None))
        self.assertEqual(app.classified, ([3], [1, 2]))
        self.assertFalse(window._organizing)
        window.deleteLater()

    def test_summary_dialog(self) -> None:
        """Counts and the list of what is new; 'Show news' opens the News page."""
        summary = SyncSummary(new=1, new_versions=1, errors=["x"])
        summary.changes = [ChangedFile("AL/a.pdf", False), ChangedFile("AL/b.pdf", True)]
        result = SyncResult(summary)
        dialog = SyncSummaryDialog(result)
        expected = text("summary_counts", new=1, versions=1, errors=1)
        self.assertEqual(dialog.counts.text(), expected)
        self.assertEqual(dialog.changes.count(), 2)
        self.assertIn(text("change_new_version_tag"), dialog.changes.item(1).text())
        dialog.news_button.click()
        self.assertEqual(dialog.requested, dialogs.SHOW_NEWS)
        # The user clicks 'Show news' as soon as the dialog opens.
        with mock.patch.object(SyncSummaryDialog, "exec", SyncSummaryDialog._show_news):
            self.window.show_summary(result)
        self.assertIs(self.window.pages.currentWidget(), self.window.news_page)

    def test_summary_of_every_year(self) -> None:
        """'Sync all' adds the years up; a failed year counts as one error."""
        first = SiteSyncResult("https://a", SyncResult(SyncSummary(new=2)))
        failed = SiteSyncResult("https://b", error=OSError("x"))
        totals = dialogs.sync_totals([first, failed])
        self.assertEqual((totals.new, totals.errors), (2, 1))

    def test_logout_box(self) -> None:
        """'Cancel' is the default; 'Log out' is the danger button."""
        box, logout = dialogs.logout_box("e-aules")
        self.assertIsInstance(logout, DangerButton)
        self.assertEqual(box.defaultButton().text(), text("cancel_button"))
        self.assertIn("e-aules", box.text())
        box.deleteLater()

    def test_update_notice(self) -> None:
        """A newer version asks before opening its page; a failed check is quiet."""
        release = updates.Release("9.9.9", "https://example.invalid/r")
        with (
            mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
            mock.patch.object(main_window.QDesktopServices, "openUrl") as opened,
        ):
            self.window._update_checked(release)
            self.window._update_checked(None)
        self.assertEqual(opened.call_count, 1)
        with mock.patch.object(updates, "newer_release", side_effect=ValueError):
            self.assertIsNone(main_window.newer_release_or_none())

    def test_background_notice(self) -> None:
        """The notice shows the message; 'Open Aulari' starts the app and closes it."""
        started = []
        notice = NoticeWindow("2 new files.", ["aulari"], started.append)
        notice.show_in_corner()
        self.assertTrue(notice.isVisible())
        self.assertEqual(notice.label.text(), "2 new files.")
        self.assertTrue(notice.timer.isActive())
        notice.open_button.click()
        self.assertEqual(started, [["aulari"]])
        self.assertFalse(notice.isVisible())
        notice.deleteLater()

    def test_qt_texts_follow_the_language(self) -> None:
        """Standard buttons such as 'Yes' are translated, and change with the language."""
        app = QApplication.instance()
        translators = []
        with mock.patch.object(run, "current_language", return_value="es"):
            run.install_qt_translation(app, translators)
        box = QMessageBox()
        box.setStandardButtons(QMessageBox.StandardButton.Yes)
        self.assertEqual(box.buttons()[0].text(), "&Sí")
        with mock.patch.object(run, "current_language", return_value="xx"):
            run.install_qt_translation(app, translators)
        self.assertEqual(translators, [])
        box.deleteLater()

    def test_news_page(self) -> None:
        """Groups by day, bold for unseen, the 'New' badge; marking as seen clears it."""
        self.show_section("nav_news")
        page = self.window.news_page
        self.assertEqual(page.tree.topLevelItemCount(), 2)
        self.assertEqual(page.tree.topLevelItem(0).text(0), text("news_today"))
        self.assertTrue(page.tree.topLevelItem(0).child(0).font(0).bold())
        self.assertFalse(self.window.sidebar.news_badge.isHidden())
        page.filter_buttons[news_page.FILTER_VERSIONS].click()
        self.assertEqual(page.tree.topLevelItemCount(), 1)
        page.mark_seen_button.click()
        self.assertTrue(process_events_until(self.window.sidebar.news_badge.isHidden))
        self.assertEqual(self.app.seen_marks, 1)

    def test_mark_one_news_item_not_seen(self) -> None:
        """An old file marked as not seen turns bold and lights 'New' again."""
        self.app.seen_marks = 1
        self.show_section("nav_news")
        page = self.window.news_page
        self.assertTrue(self.window.sidebar.news_badge.isHidden())
        page.mark_unseen_button.click()
        self.assertEqual(self.app.single_marks, {})
        page.tree.topLevelItem(1).child(0).setSelected(True)  # 'old.pdf', ten days ago
        page.mark_unseen_button.click()
        self.assertTrue(process_events_until(lambda: self.app.single_marks == {"old.pdf": False}))
        self.assertTrue(process_events_until(lambda: not self.window.sidebar.news_badge.isHidden()))
        self.assertTrue(page.tree.topLevelItem(1).child(0).font(0).bold())

    def test_grades_detail_button_in_each_row(self) -> None:
        """Each selected course has its button; it opens the report with a campus link."""
        self.show_section("nav_grades")
        page = self.window.grades_page
        self.assertTrue(process_events_until(lambda: page.table.rowCount() == 1))
        button = page.table.cellWidget(0, grades_page.BUTTON_COLUMN)
        self.assertEqual(button.text(), text("grades_detail"))
        shown = []

        def record(dialog: QDialog) -> None:
            """Keep the dialog instead of showing it."""
            shown.append(dialog)

        with mock.patch.object(grades_page.GradeItemsDialog, "exec", record):
            button.click()
            self.assertTrue(process_events_until(lambda: shown))
        dialog = shown[0]
        self.assertEqual(dialog.table.item(0, 0).text(), "P1 of 1")
        self.assertTrue(dialog.campus_url.endswith("/grade/report/user/index.php?id=1"))
        with mock.patch.object(grades_page.QDesktopServices, "openUrl") as opened:
            dialog.campus_button.click()
        self.assertEqual(opened.call_args[0][0].toString(), dialog.campus_url)

    def test_announcements_page(self) -> None:
        """Unread ones are counted in the sidebar; opening one marks it as read."""
        self.show_section("nav_announcements")
        page = self.window.announcements_page
        self.assertEqual(page.table.rowCount(), 2)
        self.assertTrue(page.table.item(0, 0).text().startswith("●"))
        row = SECTION_KEYS.index("nav_announcements")
        self.assertTrue(self.window.sidebar.sections.item(row).text().endswith("(1)"))
        with mock.patch("aulari.qt.pages.announcements_page.QDesktopServices") as desktop:
            page._open_row(0, 0)
        self.assertEqual(desktop.openUrl.call_args[0][0].toString(), "https://x.test/d?d=7")
        self.assertTrue(process_events_until(lambda: self.app.read_marks == [7]))
        self.assertEqual(self.window.sidebar.sections.item(row).text(), text("nav_announcements"))
        page.unread_button.click()
        self.assertEqual(page.table.rowCount(), 0)

    def test_mark_announcements_read_without_opening(self) -> None:
        """'Mark as read' needs a selection; 'Mark all as read' marks every unread one."""
        self.app.rows.append(dataclasses.replace(self.app.rows[0], discussion_id=9, subject="B"))
        self.show_section("nav_announcements")
        page = self.window.announcements_page
        page.mark_read_button.click()
        self.assertEqual(self.app.read_marks, [])
        page.table.selectRow(2)  # 'B'; row 1 is already read
        page.mark_read_button.click()
        self.assertTrue(process_events_until(lambda: self.app.read_marks == [9]))
        page.mark_all_read_button.click()
        self.assertTrue(process_events_until(lambda: self.app.read_marks == [9, 7]))
        row = SECTION_KEYS.index("nav_announcements")
        self.assertEqual(self.window.sidebar.sections.item(row).text(), text("nav_announcements"))

    def test_mark_submissions_done(self) -> None:
        """Marked rows leave 'Pending' and the sidebar count; unmarking brings them back."""
        self.show_section("nav_submissions")
        page = self.window.submissions_page
        row = SECTION_KEYS.index("nav_submissions")
        self.assertEqual(page.table.rowCount(), 2)
        self.assertTrue(self.window.sidebar.sections.item(row).text().endswith("(2)"))
        page.mark_done_button.click()
        self.assertEqual(self.app.done_marks, set())
        page.table.selectRow(0)
        page.mark_done_button.click()
        self.assertTrue(process_events_until(lambda: self.app.done_marks == {51}))
        self.assertEqual(page.table.rowCount(), 1)
        self.assertTrue(self.window.sidebar.sections.item(row).text().endswith("(1)"))
        page.all_button.click()
        labels = [page.table.item(index, 3).text() for index in range(page.table.rowCount())]
        self.assertIn(text("submission_done_local"), labels)
        page.table.selectRow(labels.index(text("submission_done_local")))
        page.unmark_button.click()
        self.assertTrue(process_events_until(lambda: self.app.done_marks == set()))

    def test_mark_a_quiz_done(self) -> None:
        """A quiz row is marked by its quiz id, never as an assignment; the calendar reloads."""
        self.app.tasks.append(
            SubmissionRow("ALG", "Quiz 1", 0, extras.STATUS_QUIZ, "—", False, quiz_id=51)
        )
        reloads = []
        self.window.session.marks_changed.connect(reloads.append)
        self.show_section("nav_submissions")
        page = self.window.submissions_page
        labels = [page.table.item(index, 3).text() for index in range(page.table.rowCount())]
        page.table.selectRow(labels.index(text("status_quiz")))
        page.mark_done_button.click()
        self.assertTrue(process_events_until(lambda: self.app.quiz_marks == {51}))
        self.assertEqual(self.app.done_marks, set())
        self.assertTrue(process_events_until(lambda: len(reloads) == 1))

    def test_mark_a_vpl_lab_done(self) -> None:
        """A VPL row is marked by its VPL id, never as an assignment or a quiz."""
        self.app.tasks.append(
            SubmissionRow("P3", "Arbres", 0, extras.STATUS_VPL, "—", False, vpl_id=51)
        )
        self.show_section("nav_submissions")
        page = self.window.submissions_page
        labels = [page.table.item(index, 3).text() for index in range(page.table.rowCount())]
        page.table.selectRow(labels.index(text("status_vpl")))
        page.mark_done_button.click()
        self.assertTrue(process_events_until(lambda: self.app.vpl_marks == {51}))
        self.assertEqual((self.app.done_marks, self.app.quiz_marks), (set(), set()))

    def test_calendar_states_are_coloured(self) -> None:
        """A done submission is green and a late quiz red; the legend shows both colours."""
        now = int(datetime.now().astimezone().timestamp())
        self.app.entries = [
            CalendarEntry(now, "ALG", "P1", calendar_export.KIND_SUBMISSION, state="done"),
            CalendarEntry(now, "ALG", "Quiz 1", calendar_export.KIND_QUIZ, state="late"),
        ]
        self.show_section("nav_calendar")
        page = self.window.calendar_page
        colors = theme.colors_for(theme.is_dark(QApplication.instance()))
        self.assertIn(colors["done"], page.chips[0].styleSheet())
        self.assertIn(colors["late"], page.chips[1].styleSheet())
        self.assertIn(colors["done"], page.state_swatches["done"].styleSheet())
        self.assertIn(colors["late"], page.state_swatches["late"].styleSheet())

    def test_calendar_page(self) -> None:
        """Today's events are labels in the grid; a kind can be hidden; other months are empty."""
        self.show_section("nav_calendar")
        page = self.window.calendar_page
        self.assertEqual(len(page.chips), 2)
        self.assertEqual(page.chips[0].full_text, "ALG · P1")
        page.filter_boxes[calendar_export.KIND_QUIZ].setChecked(False)
        self.assertEqual(len(page.chips), 1)
        title = page.title.text()
        page.next_button.click()
        self.assertEqual(page.chips, [])
        self.assertNotEqual(page.title.text(), title)
        page.today_button.click()
        self.assertEqual(page.title.text(), title)
        page.export_button.click()
        self.assertTrue(process_events_until(lambda: self.app.exports == 1))
        status = self.window.statusBar()
        self.assertTrue(process_events_until(lambda: status.currentMessage() != ""))

    def test_calendar_day_panel(self) -> None:
        """Today is chosen at first; a click on another day shows its events in full."""
        self.show_section("nav_calendar")
        page = self.window.calendar_page
        self.assertEqual(page.selected_day, date.today())
        self.assertEqual(len(page._day_widgets), 2)
        self.assertIn("P1", page._day_widgets[0].findChildren(QLabel)[1].text())
        other = date.today() + timedelta(days=1)
        cells = [cell for cell in page.findChildren(calendar_page.DayCell) if cell.day == other]
        QTest.mouseClick(cells[0], Qt.MouseButton.LeftButton)
        self.assertEqual(page.selected_day, other)
        self.assertEqual(page._day_widgets[0].text(), text("calendar_day_none"))

    def test_calendar_other_campuses(self) -> None:
        """With another saved campus, a box shows it too; one left out is named."""
        other = "https://caronte.test"
        self.app.settings.other_sites = [{"site_url": other}]
        self.show_section("nav_calendar")
        page = self.window.calendar_page
        page.load()
        self.assertTrue(process_events_until(lambda: other in page.site_boxes))
        self.assertFalse(page.sites_card.isHidden())
        page.site_boxes[other].setChecked(True)
        self.assertEqual(self.app.settings.calendar_sites, [other])
        status = self.window.statusBar()
        self.assertTrue(process_events_until(lambda: "caronte.test" in status.currentMessage()))

    def test_campus_link_only_for_web_addresses(self) -> None:
        """'Open on the campus' only follows http and https links."""
        entry = CalendarEntry(0, "AL", "P1", calendar_export.KIND_SUBMISSION, "https://x/mod")
        self.assertIsNotNone(calendar_page.campus_link(entry))
        unsafe = dataclasses.replace(entry, url="file:///C:/Windows")
        self.assertIsNone(calendar_page.campus_link(unsafe))
        self.assertIsNone(calendar_page.campus_link(dataclasses.replace(entry, url="")))

    def test_courses_page_saves_the_selection(self) -> None:
        """The course list shows the courses; ticking one saves the selection."""
        page = self.window.courses_page
        self.assertTrue(process_events_until(lambda: len(page._rows) == len(self.app.courses)))
        self.assertTrue(page._rows[0].check.isChecked())
        page._rows[1].check.setChecked(True)
        self.assertEqual(self.app.settings.selected_courses, [1, 2])
        page._rows[0].check.setChecked(False)
        self.assertEqual(self.app.settings.selected_courses, [2])

    def turn_auto_sync_on(self, page: object, error: Exception) -> mock.Mock:
        """Tick automatic sync on a page while enabling fails; return the mocked warning."""
        self.app.set_auto_sync = mock.Mock(side_effect=error)
        self.app.settings.auto_sync_hours = 0
        with mock.patch("aulari.qt.dialogs.QMessageBox.warning") as warning:
            page.auto_check.setChecked(True)
        self.assertFalse(page.auto_check.isChecked())
        return warning

    def test_app_location_error_opens_a_dialog(self) -> None:
        """macOS: 'move Aulari to Applications' is shown in a dialog on both pages."""
        for page in (self.window.courses_page, self.window.settings_page):
            warning = self.turn_auto_sync_on(page, scheduler.AppLocationError("temporary"))
            warning.assert_called_once()
            self.assertEqual(warning.call_args.args[2], text("error_app_location"))

    def test_other_scheduler_errors_stay_in_the_status_line(self) -> None:
        """Any other scheduler error is only written in the status line."""
        warning = self.turn_auto_sync_on(
            self.window.courses_page, scheduler.SchedulerError("refused")
        )
        warning.assert_not_called()

    def test_login_url_goes_only_to_the_login_screen(self) -> None:
        """macOS: a redirect on the main area is ignored without logging the token."""
        with (
            mock.patch.object(self.window.login, "receive_url") as receive,
            self.assertLogs("aulari.qt.main_window", level="INFO") as logs,
        ):
            self.window.receive_login_url("moodlemobile://token=c2lnbmF0dXJl")
            receive.assert_not_called()
            self.window.show_login()
            self.window.receive_login_url("moodlemobile://token=c2lnbmF0dXJl")
        receive.assert_called_once_with("moodlemobile://token=c2lnbmF0dXJl")
        self.assertNotIn("c2lnbmF0dXJl", " ".join(logs.output))

    def test_submissions_count_in_the_sidebar(self) -> None:
        """The pending count follows 'Submissions'; zero shows nothing."""
        sidebar = self.window.sidebar
        self.window.submissions_page.pending_count_changed.emit(3)
        self.assertEqual(sidebar.sections.item(2).text(), f"{text('nav_submissions')}  (3)")
        self.window.submissions_page.pending_count_changed.emit(0)
        self.assertEqual(sidebar.sections.item(2).text(), text("nav_submissions"))

    def test_busy_locks_the_sidebar(self) -> None:
        """While a task runs the campus selector and log out are disabled."""
        self.window.worker.busy_changed.emit(True)
        self.assertFalse(self.window.sidebar.logout_button.isEnabled())
        self.window.worker.busy_changed.emit(False)
        self.assertTrue(self.window.sidebar.logout_button.isEnabled())


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class SystemLanguageTests(unittest.TestCase):
    """qt/language.py: macOS asks Qt; other systems keep the locale."""

    def test_macos_uses_the_languages_of_system_settings(self) -> None:
        """A Mac in Spanish gives 'es' even without LANG; no language gives English."""
        cases = {("es-ES", "en-US"): "es", ("ca-ES",): "ca", (): "en"}
        for languages, expected in cases.items():
            with (
                mock.patch("aulari.qt.language.sys.platform", "darwin"),
                mock.patch("aulari.qt.language.QLocale") as qlocale,
            ):
                qlocale.system.return_value.uiLanguages.return_value = list(languages)
                self.assertEqual(language.system_language(), expected, languages)

    def test_other_systems_keep_the_locale(self) -> None:
        """On Windows and Linux Qt is not asked."""
        with (
            mock.patch("aulari.qt.language.sys.platform", "win32"),
            mock.patch("aulari.qt.language.QLocale") as qlocale,
            mock.patch("aulari.qt.language.detect_language", return_value="ca"),
        ):
            self.assertEqual(language.system_language(), "ca")
        qlocale.system.assert_not_called()


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class SessionTests(unittest.TestCase):
    """The session loads the courses and reports an expired login once per error."""

    def setUp(self) -> None:
        """Create a session with a fake app and record its signals."""
        self.app = FakeApp()
        self.session = Session(self.app, Worker())
        self.loaded = []
        self.expired = []
        self.messages = []
        self.session.courses_changed.connect(self.loaded.append)
        self.session.expired.connect(lambda: self.expired.append(True))
        self.session.message.connect(self.messages.append)

    def test_load_courses_and_selected(self) -> None:
        """The courses arrive as a signal; selected() keeps the ticked ones."""
        self.session.load_courses()
        self.assertTrue(process_events_until(lambda: self.loaded))
        self.assertEqual(len(self.loaded[0]), len(self.app.courses))
        self.assertEqual([choice.course_id for choice in self.session.selected()], [1])

    def test_expired_session(self) -> None:
        """An invalid token asks for the login; other errors only show a message."""
        self.assertTrue(is_expired(InvalidTokenError("invalidtoken", "Invalid token")))
        self.assertTrue(is_expired(AppError("error_invalid_token")))
        self.assertFalse(is_expired(OSError("disk full")))
        self.session.fail(OSError("disk full"))
        self.assertEqual(self.expired, [])
        self.session.fail(AppError("error_invalid_token"))
        self.assertEqual(self.expired, [True])
        self.assertEqual(len(self.messages), 2)


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class SubmissionStatusTests(unittest.TestCase):
    """'Due in N days' for pending assignments due within a week (design.md 15.5)."""

    NOW = 1_800_000_000.0
    DAY = submissions_page.SECONDS_PER_DAY

    def row(self, status: str, days: float) -> object:
        """Return a submission row due in that many days (0 days: no due date)."""
        duedate = int(self.NOW + days * self.DAY) if days else 0
        result = mock.Mock(status=status, duedate=duedate, done=False)
        return result

    def test_days_left(self) -> None:
        """Whole days until the due date; None without one or once it passed."""
        self.assertEqual(submissions_page.days_left(int(self.NOW + 2.5 * self.DAY), self.NOW), 2)
        self.assertIsNone(submissions_page.days_left(0, self.NOW))
        self.assertIsNone(submissions_page.days_left(int(self.NOW - 1), self.NOW))

    def test_status_text(self) -> None:
        """Only pending rows due within DUE_SOON_DAYS get the gold label."""
        status_text = submissions_page.status_text
        self.assertEqual(
            status_text(self.row("new", 3.5), "x", self.NOW), (text("due_in_days", count=3), True)
        )
        self.assertEqual(
            status_text(self.row("new", 0.5), "x", self.NOW), (text("due_today"), True)
        )
        self.assertEqual(
            status_text(self.row("new", 1.5), "x", self.NOW), (text("due_tomorrow"), True)
        )
        self.assertEqual(status_text(self.row("submitted", 1.5), "x", self.NOW), ("x", False))
        self.assertEqual(status_text(self.row("new", 30.5), "x", self.NOW), ("x", False))
        self.assertEqual(status_text(self.row("new", 0), "x", self.NOW), ("x", False))
        done = mock.Mock(status="new", duedate=int(self.NOW + self.DAY), done=True)
        self.assertEqual(status_text(done, "x", self.NOW), (text("submission_done_local"), False))
        self.assertFalse(submissions_page.is_pending(done))


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class NewsGroupTests(unittest.TestCase):
    """Day groups and filters of the News page."""

    def test_day_group(self) -> None:
        """Today, yesterday, this week and earlier."""
        today = date(2026, 12, 5)
        cases = {0: "news_today", 1: "news_yesterday", 6: "news_this_week", 7: "news_earlier"}
        for days, key in cases.items():
            moment = datetime(2026, 12, 5, 10, 0) - timedelta(days=days)
            self.assertEqual(news_page.day_group(moment, today), key)

    def test_filter(self) -> None:
        """'new' keeps new files, 'versions' new versions, 'all' both."""
        now = datetime.now()
        new_file = NewsItem("A", "", "a", False, now, None, False)
        version = NewsItem("A", "", "b", True, now, None, False)
        self.assertTrue(news_page.passes_filter(new_file, news_page.FILTER_NEW))
        self.assertFalse(news_page.passes_filter(version, news_page.FILTER_NEW))
        self.assertTrue(news_page.passes_filter(version, news_page.FILTER_VERSIONS))
        self.assertTrue(news_page.passes_filter(new_file, news_page.FILTER_ALL))


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class MonthGridTests(unittest.TestCase):
    """Weeks of the calendar page: always from Monday to Sunday."""

    def test_month_days(self) -> None:
        """December 2026 starts on Tuesday: the grid starts on Monday 30 November."""
        days = calendar_page.month_days(2026, 12)
        self.assertEqual(days[0], date(2026, 11, 30))
        self.assertEqual(days[-1], date(2027, 1, 3))
        self.assertEqual(len(days), 35)
        self.assertEqual(days[0].weekday(), 0)
        self.assertEqual(len(calendar_page.month_days(2026, 3)), 42)  # Sunday the 1st

    def test_shifted_month(self) -> None:
        """Moving across the end of a year changes the year."""
        self.assertEqual(calendar_page.shifted_month(2026, 12, 1), (2027, 1))
        self.assertEqual(calendar_page.shifted_month(2027, 1, -1), (2026, 12))

    def test_weekdays_start_on_monday(self) -> None:
        """The first header is Monday even in English, where Qt would start on Sunday."""
        with mock.patch.object(calendar_page, "current_language", return_value="en"):
            names = calendar_page.weekday_names()
        self.assertEqual((names[0], names[6]), ("Mon", "Sun"))


if __name__ == "__main__":
    unittest.main()
