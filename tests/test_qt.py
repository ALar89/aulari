"""Tests for the Qt interface skeleton (Phase 6.1): theme, worker and main window.

They run without a screen ('offscreen' platform) and are skipped if PySide6
is not installed.
"""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from aulari.config import Settings
from aulari.tasks import UnexpectedError
from aulari.texts import text

QT_AVAILABLE = True
try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication

    from aulari.qt import theme
    from aulari.qt.main_window import SECTION_KEYS, MainWindow
    from aulari.qt.worker import Worker
except ImportError:
    QT_AVAILABLE = False

TIMEOUT_SECONDS = 5.0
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
            for name in ("accent", "gold", "danger"):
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


class FakeApp:
    """Stand-in for CampusApp with what the main window uses; it has a session."""

    def __init__(self, logged_in: bool = True) -> None:
        """Start with the default settings and no saved theme."""
        self.settings = Settings()
        self.app_dir = Path(tempfile.gettempdir()) / "aulari-tests-not-used"
        self.saved_themes = []
        self.logged_in = logged_in

    def is_logged_in(self) -> bool:
        """Return whether there is a stored session."""
        return self.logged_in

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
        self.assertEqual(self.window.sections.count(), len(SECTION_KEYS))
        self.assertEqual(self.window.sections.item(1).text(), text("nav_news"))
        self.assertEqual(self.window.bottom.item(0).text(), text("nav_settings"))
        self.assertEqual(self.window.pages.count(), len(SECTION_KEYS) + 1)
        self.assertEqual(self.window.pages.currentIndex(), 0)
        self.assertEqual(self.window.pages.currentWidget().title.text(), text("nav_courses"))

    def test_only_one_section_is_selected(self) -> None:
        """Choosing Settings clears the main sections, and the other way round."""
        self.window.bottom.setCurrentRow(0)
        self.assertIs(self.window.pages.currentWidget(), self.window.settings_page)
        self.assertEqual(self.window.sections.currentRow(), -1)
        self.window.sections.setCurrentRow(5)
        self.assertEqual(self.window.pages.currentWidget().title.text(), text("nav_calendar"))
        self.assertEqual(self.window.bottom.currentRow(), -1)

    def test_theme_selector(self) -> None:
        """Picking a theme applies it and saves it; a save error goes to the status bar."""
        box = self.window.settings_page.theme_box
        self.assertEqual(box.currentData(), "")
        box.setCurrentIndex(box.findData("dark"))
        self.assertEqual(self.app.saved_themes, ["dark"])
        with mock.patch.object(self.app, "set_theme", side_effect=OSError("read-only")):
            box.setCurrentIndex(box.findData("light"))
        self.assertNotEqual(self.window.statusBar().currentMessage(), "")


if __name__ == "__main__":
    unittest.main()
