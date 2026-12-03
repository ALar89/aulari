"""Start the Qt interface: 'python -m aulari --qt' (Phase 6, decision D12)."""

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
    icon = app_icon()
    qt_app.setWindowIcon(icon)
    campus = None
    try:
        campus = CampusApp(app_dir)
    except json.JSONDecodeError:
        QMessageBox.critical(None, text("app_title"), text("error_config_corrupt"))
    if campus is not None:
        set_language(campus.settings.language or detect_language())
        theme.follow_scheme_changes(qt_app)
        theme.apply_theme(qt_app, campus.settings.theme)
        window = MainWindow(campus, icon)
        window.show()
        qt_app.exec()
