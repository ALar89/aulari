"""Start the Qt interface: 'python -m aulari --qt' (Phase 6, decision D12)."""

import functools
import json
import sys
from importlib import resources

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from aulari.app import CampusApp
from aulari.log_filter import configure_logging
from aulari.paths import LOG_DIR_NAME, LOG_FILE_NAME, private_app_dir
from aulari.qt import theme
from aulari.qt.main_window import MainWindow
from aulari.qt.notice import NoticeWindow
from aulari.tasks import log_thread_exceptions
from aulari.texts import detect_language, set_language, text

ICON_NAME = "aulari.ico"


def app_icon() -> QIcon:
    """Return the Aulari icon (every size stored in the packaged .ico)."""
    path = resources.files("aulari") / "assets" / ICON_NAME
    result = QIcon(str(path))
    return result


def run_qt() -> None:
    """Start the application with the Qt interface."""
    app_dir = private_app_dir()
    configure_logging(log_file=app_dir / LOG_DIR_NAME / LOG_FILE_NAME)
    log_thread_exceptions()
    set_language(detect_language())
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName(text("app_title"))
    qt_app.setWindowIcon(app_icon())
    campus = None
    try:
        campus = CampusApp(app_dir)
    except json.JSONDecodeError:
        QMessageBox.critical(None, text("app_title"), text("error_config_corrupt"))
    if campus is not None:
        theme.follow_scheme_changes(qt_app)
        theme.apply_theme(qt_app, campus.settings.theme)
        windows = []
        open_window(campus, windows)
        windows[0].startup_checks()
        qt_app.exec()


def open_window(campus: CampusApp, windows: list[MainWindow]) -> None:
    """Show a new main window in the saved language and close the previous one.

    A language change builds the window again, because every text is set
    when a widget is created. windows keeps the open window alive.
    """
    set_language(campus.settings.language or detect_language())
    window = MainWindow(campus)
    window.restart_requested.connect(functools.partial(open_window, campus, windows))
    window.show()
    while windows:
        windows.pop().close()
    windows.append(window)


def run_notice(message: str, app_command: list[str], theme_setting: str) -> None:
    """Show the notice of a background sync with news (D7) until it closes."""
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName(text("app_title"))
    qt_app.setWindowIcon(app_icon())
    theme.apply_theme(qt_app, theme_setting)
    notice = NoticeWindow(message, app_command)
    notice.show_in_corner()
    qt_app.exec()
