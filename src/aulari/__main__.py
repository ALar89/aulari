"""Entry point: 'python -m aulari'.

With '--login-callback <url>' (started by the browser for a moodlemobile://
link, through the handler registered by url_handler.py)
it only hands the URL to the window that is waiting, and exits. The URL is
never printed or logged.

Without arguments it starts the Qt interface (D12). With '--tk' it starts
the Tkinter one, which stays until Phase 6.7 removes it; '--qt' is still
accepted.

With '--background' (started by the Windows Task Scheduler or a systemd
user timer on Linux, decision D7) it
syncs every academic year without a window and shows a small notice only
if there is something new.
"""

import json
import logging
import os
import sys

from aulari import scheduler
from aulari.app import CampusApp
from aulari.background import run_background
from aulari.log_filter import configure_logging
from aulari.paths import LOG_DIR_NAME, LOG_FILE_NAME, default_app_dir, private_app_dir
from aulari.texts import detect_language, set_language
from aulari.ui.login_handoff import send_to_running_app
from aulari.ui.summary import notice_text
from aulari.ui.url_handler import CALLBACK_FLAG

CALLBACK_ARGS = 3  # program + flag + URL
BACKGROUND_ARGS = 2  # program + flag
FLAG_ARGS = 2  # program + flag
# Starts the Tkinter interface until Phase 6.7 removes it.
TK_FLAG = "--tk"


def handle_callback(url: str) -> None:
    """Send the URL to the waiting window, or tell the user to open the app."""
    sent = False
    try:
        sent = send_to_running_app(default_app_dir(), url)
    except OSError, json.JSONDecodeError, KeyError, ValueError:
        sent = False
    if not sent:
        set_language(detect_language())
        # Imported only here: the callback that finds the window never loads Qt.
        from aulari.qt.run import show_no_app_message  # noqa: PLC0415

        show_no_app_message()


def log_uncaught(
    exc_type: type[BaseException], exc_value: BaseException, traceback: object
) -> None:
    """Send an unexpected error of the windowless background run to the log file."""
    logging.getLogger("aulari.background").error(
        "Unexpected error in the background run", exc_info=(exc_type, exc_value, traceback)
    )


def run_background_mode() -> None:
    """Sync in the background and show a notice only if there is news (D7)."""
    app_dir = private_app_dir()
    configure_logging(log_file=app_dir / LOG_DIR_NAME / LOG_FILE_NAME)
    sys.excepthook = log_uncaught
    try:
        app = CampusApp(app_dir)
        set_language(app.settings.language or detect_language())
        outcome = run_background(app)
        if outcome.worth_notifying():
            # Imported only here: a background run without news never loads Qt.
            from aulari.qt.run import run_notice  # noqa: PLC0415

            run_notice(notice_text(outcome), scheduler.app_command(), app.settings.theme)
    except (OSError, json.JSONDecodeError) as error:
        logging.getLogger("aulari.background").error("Background sync failed: %s", error)


def restore_library_path() -> None:
    """Packaged Linux app: let the programs it starts use the system libraries.

    The PyInstaller bootloader points LD_LIBRARY_PATH to the bundled
    libraries and keeps the original in LD_LIBRARY_PATH_ORIG. The browser,
    xdg-mime or systemctl started with the bundled ones may fail. This
    process is not affected: its libraries were found when it started.
    """
    if getattr(sys, "frozen", False) and sys.platform == "linux":
        original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            os.environ.pop("LD_LIBRARY_PATH", None)
        else:
            os.environ["LD_LIBRARY_PATH"] = original


def main(argv: list[str]) -> None:
    """Run the callback mode, the background mode, the Tkinter interface or the Qt one."""
    restore_library_path()
    if len(argv) == CALLBACK_ARGS and argv[1] == CALLBACK_FLAG:
        handle_callback(argv[2])
    elif len(argv) == BACKGROUND_ARGS and argv[1] == scheduler.BACKGROUND_FLAG:
        run_background_mode()
    elif len(argv) == FLAG_ARGS and argv[1] == TK_FLAG:
        # Imported only here, so the Qt interface never loads Tkinter.
        from aulari.ui.main import run  # noqa: PLC0415

        run()
    else:
        from aulari.qt.run import run_qt  # noqa: PLC0415

        run_qt()


if __name__ == "__main__":
    main(sys.argv)
