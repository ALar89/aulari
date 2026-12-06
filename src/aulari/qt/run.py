"""Start the Qt interface (decision D12), the background notice and the callback message."""

import functools
import json
import sys
from importlib import resources

from PySide6.QtCore import QLibraryInfo, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from aulari.app import CampusApp
from aulari.log_filter import configure_logging
from aulari.paths import LOG_DIR_NAME, LOG_FILE_NAME, private_app_dir
from aulari.qt import theme
from aulari.qt.language import system_language
from aulari.qt.main_window import MainWindow
from aulari.qt.notice import NoticeWindow
from aulari.qt.url_receiver import LoginUrlReceiver
from aulari.tasks import log_thread_exceptions
from aulari.texts import current_language, set_language, text

ICON_NAME = "aulari.ico"
# Qt's own texts (standard buttons such as 'Yes' and 'No') come from qtbase_<code>.qm.
QT_TRANSLATION_PREFIX = "qtbase_"


def app_icon() -> QIcon:
    """Return the Aulari icon (every size stored in the packaged .ico)."""
    path = resources.files("aulari") / "assets" / ICON_NAME
    result = QIcon(str(path))
    return result


def install_qt_translation(qt_app: QApplication, translators: list[QTranslator]) -> None:
    """Translate Qt's own texts into the current language, replacing the previous one.

    translators remembers the installed translator, so the next call removes it.
    """
    while translators:
        qt_app.removeTranslator(translators.pop())
    translator = QTranslator(qt_app)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load(QT_TRANSLATION_PREFIX + current_language(), folder):
        qt_app.installTranslator(translator)
        translators.append(translator)


def run_qt() -> None:
    """Start the application with the Qt interface."""
    app_dir = private_app_dir()
    configure_logging(log_file=app_dir / LOG_DIR_NAME / LOG_FILE_NAME)
    log_thread_exceptions()
    set_language(system_language())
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
        translators = []
        # macOS hands the login redirect to the app itself (pull request #9).
        receiver = LoginUrlReceiver(qt_app)
        receiver.url_received.connect(functools.partial(route_login_url, windows))
        qt_app.installEventFilter(receiver)
        open_window(campus, windows, translators)
        windows[0].startup_checks()
        qt_app.exec()


def open_window(
    campus: CampusApp, windows: list[MainWindow], translators: list[QTranslator]
) -> None:
    """Show a new main window in the saved language and close the previous one.

    A language change builds the window again, because every text is set
    when a widget is created. windows keeps the open window alive.
    """
    set_language(campus.settings.language or system_language())
    install_qt_translation(QApplication.instance(), translators)
    window = MainWindow(campus)
    window.restart_requested.connect(functools.partial(open_window, campus, windows, translators))
    window.show()
    while windows:
        windows.pop().close()
    windows.append(window)


def route_login_url(windows: list[MainWindow], redirect_url: str) -> None:
    """macOS: give a moodlemobile:// redirect to the open window, if there is one."""
    if windows:
        windows[-1].receive_login_url(redirect_url)


def run_notice(message: str, app_command: list[str], theme_setting: str) -> None:
    """Show the notice of a background sync with news (D7) until it closes."""
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName(text("app_title"))
    qt_app.setWindowIcon(app_icon())
    install_qt_translation(qt_app, [])
    theme.apply_theme(qt_app, theme_setting)
    notice = NoticeWindow(message, app_command)
    notice.show_in_corner()
    qt_app.exec()


def show_no_app_message() -> None:
    """The browser came back but no Aulari window is waiting: tell the user to open it."""
    qt_app = QApplication(sys.argv)
    qt_app.setWindowIcon(app_icon())
    install_qt_translation(qt_app, [])
    QMessageBox.information(None, text("app_title"), text("callback_no_app"))
