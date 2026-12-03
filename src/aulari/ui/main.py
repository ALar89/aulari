"""Main window: shows the login screen or the main screen (phase 4).

Start with:  python -m aulari
"""

import json
import logging
import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

import keyring.errors
import requests

from aulari import __version__, auth, updates, xdg
from aulari.app import CampusApp
from aulari.log_filter import configure_logging
from aulari.scheduler import SchedulerError
from aulari.texts import LANGUAGES, current_language, detect_language, set_language, text
from aulari.ui import mac_url_handler, url_handler
from aulari.ui.home_frame import HomeFrame
from aulari.ui.icon import set_window_icon
from aulari.ui.login_frame import LoginFrame
from aulari.ui.messages import error_message
from aulari.ui.worker import Worker, log_thread_exceptions

PADDING = 12
APP_DIR_NAME = "aulari"
LOG_DIR_NAME = "logs"
LOG_FILE_NAME = "aulari.log"
MIN_WIDTH = 620
MIN_HEIGHT = 560
UPDATE_POLL_MS = 500
WINDOW_CLASS = "Aulari"
# Tcl command Tk on macOS calls with each URL the system sends to the app.
MAC_LAUNCH_URL_COMMAND = "::tk::mac::LaunchURL"

logger = logging.getLogger(__name__)


def route_login_url(frame: ttk.Frame | None, redirect_url: str) -> None:
    """Give a moodlemobile:// URL to the login screen, or ignore it on any other screen."""
    if isinstance(frame, LoginFrame):
        frame.receive_url(redirect_url)
    else:
        logger.info(
            "Login URL ignored outside the login screen: %s", auth.redirect_shape(redirect_url)
        )


def bring_to_front(root: tk.Tk) -> None:
    """macOS: show the window in front of the browser that just handed over a URL."""
    root.deiconify()
    root.lift()
    try:
        mac_url_handler.activate_app()
    except OSError as error:
        logger.warning("Could not bring the app to the front: %s", error)
    root.focus_force()


def default_app_dir() -> Path:
    """Return the app data folder.

    macOS: ~/Library/Application Support/aulari. Windows: %LOCALAPPDATA%\\aulari.
    Linux: $XDG_DATA_HOME/aulari, usually ~/.local/share/aulari.
    Elsewhere, or without LOCALAPPDATA: ~/.aulari.
    """
    base = os.environ.get("LOCALAPPDATA")
    if sys.platform == "darwin":
        result = Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    elif sys.platform == "linux":
        result = xdg.data_home() / APP_DIR_NAME
    elif base:
        result = Path(base) / APP_DIR_NAME
    else:
        result = Path.home() / f".{APP_DIR_NAME}"
    return result


def private_app_dir() -> Path:
    """Return the app data folder, creating it readable only by this user if it is new.

    On Linux and macOS other users of the computer cannot list it or read
    the login hand-off file (login_handoff.py). Windows ignores the mode:
    %LOCALAPPDATA% is already private.

    Raises: OSError if it cannot be created.
    """
    result = default_app_dir()
    result.mkdir(mode=0o700, parents=True, exist_ok=True)
    return result


class MainWindow:
    """Owns the root window and switches between screens."""

    def __init__(self, root: tk.Tk, app: CampusApp) -> None:
        """Show the login screen or the main screen depending on the stored token."""
        self._root = root
        self._app = app
        self._worker = Worker(root)
        self._update_queue: queue.Queue = queue.Queue(maxsize=1)
        self._frame = None
        self._language_bar = None
        if sys.platform == "darwin":
            # First of all: macOS may have started the app just to deliver a URL.
            root.createcommand(MAC_LAUNCH_URL_COMMAND, self._receive_login_url)
        self._build_language_bar()
        self._remove_leftover_handler()
        self._first_run_notice()
        logged_in = False
        try:
            logged_in = app.is_logged_in()
        except keyring.errors.KeyringError as error:
            messagebox.showerror(text("app_title"), error_message(error))
        self._show_for_session(logged_in)
        self._refresh_auto_sync()
        self._start_update_check()

    def _refresh_auto_sync(self) -> None:
        """Point the automatic sync task to this copy of Aulari if it moved (D7)."""
        try:
            if self._app.refresh_auto_sync():
                logging.getLogger(__name__).info("Automatic sync task now runs this program")
        except (SchedulerError, OSError) as error:
            logging.getLogger(__name__).warning("Could not update the sync task: %s", error)

    def _start_update_check(self) -> None:
        """Ask GitHub for a newer version in a thread, at most once a day (updates.py)."""
        now = time.time()
        if self._app.update_check_due(now):
            try:
                self._app.record_update_check(now)
            except OSError as error:
                logging.getLogger(__name__).warning("Could not save settings: %s", error)
            threading.Thread(target=self._check_updates, daemon=True).start()
            self._root.after(UPDATE_POLL_MS, self._poll_update)

    def _check_updates(self) -> None:
        """Worker thread: put the newer release, or None, in the queue (no widgets here)."""
        release = None
        try:
            release = updates.newer_release()
        except (requests.RequestException, ValueError) as error:
            logging.getLogger(__name__).info("Update check failed: %s", type(error).__name__)
        self._update_queue.put(release)

    def _poll_update(self) -> None:
        """Main thread: offer to open the download page when the check has finished."""
        try:
            release = self._update_queue.get_nowait()
            if release is not None and messagebox.askyesno(
                text("app_title"),
                text("update_available", version=release.version, current=__version__),
                parent=self._root,
            ):
                webbrowser.open(release.page_url)
        except queue.Empty:
            self._root.after(UPDATE_POLL_MS, self._poll_update)

    def _receive_login_url(self, redirect_url: str) -> None:
        """macOS: Tk calls this with a moodlemobile:// URL sent by the system."""
        bring_to_front(self._root)
        route_login_url(self._frame, redirect_url)

    def _first_run_notice(self) -> None:
        """Show once that the material is for personal use only (RF12)."""
        if not self._app.settings.first_run_notice_seen:
            messagebox.showinfo(text("app_title"), text("first_run_notice"), parent=self._root)
            try:
                self._app.accept_first_run_notice()
            except OSError as error:
                logging.getLogger(__name__).warning("Could not save settings: %s", error)

    def _remove_leftover_handler(self) -> None:
        """Remove a moodlemobile:// registration left by a closed or crashed login."""
        try:
            url_handler.unregister(self._app.app_dir)
        except OSError:
            # Not Windows, or the registry is not writable: nothing to clean.
            logging.getLogger(__name__).debug("No URL handler cleanup possible")

    def _build_language_bar(self) -> None:
        """Create (or recreate) the language selector at the bottom of the window."""
        if self._language_bar is not None:
            self._language_bar.destroy()
        self._language_bar = ttk.Frame(self._root, padding=(PADDING, 0, PADDING, PADDING // 2))
        self._language_bar.pack(side="bottom", fill="x")
        self._language = tk.StringVar(value=LANGUAGES[current_language()])
        box = ttk.Combobox(
            self._language_bar,
            textvariable=self._language,
            values=list(LANGUAGES.values()),
            state="readonly",
            width=10,
        )
        box.pack(side="right")
        box.bind("<<ComboboxSelected>>", self._language_selected)
        ttk.Label(self._language_bar, text=text("language_label")).pack(side="right", padx=4)

    def _language_selected(self, _event: tk.Event) -> None:
        """Switch the interface language and rebuild the screen (not during a task)."""
        codes = {name: code for code, name in LANGUAGES.items()}
        code = codes.get(self._language.get(), current_language())
        if self._worker.is_busy():
            self._language.set(LANGUAGES[current_language()])
        elif code != current_language():
            set_language(code)
            try:
                self._app.set_language_preference(code)
            except OSError as error:
                logging.getLogger(__name__).warning("Could not save settings: %s", error)
            self._root.title(text("app_title"))
            self._build_language_bar()
            self.show_start()

    def _show(self, frame: ttk.Frame) -> None:
        """Replace the current screen with frame."""
        if self._frame is not None:
            self._frame.destroy()
        self._frame = frame
        self._frame.pack(fill="both", expand=True)

    def _show_for_session(self, logged_in: bool) -> None:
        """Show the main screen when logged in, otherwise the login screen."""
        if logged_in:
            self.show_home()
        else:
            self.show_login()

    def show_start(self) -> None:
        """Show the right screen for the active site (after switching academic year)."""
        logged_in = False
        try:
            logged_in = self._app.is_logged_in()
        except keyring.errors.KeyringError as error:
            messagebox.showerror(text("app_title"), error_message(error))
        self._show_for_session(logged_in)

    def show_login(self) -> None:
        """Show the login screen."""
        self._show(LoginFrame(self._root, self._app, self._worker, self.show_home, self.show_start))

    def show_home(self) -> None:
        """Show the main screen."""
        self._show(HomeFrame(self._root, self._app, self._worker, self.show_login, self.show_start))


def run() -> None:
    """Start the application."""
    app_dir = private_app_dir()
    configure_logging(log_file=app_dir / LOG_DIR_NAME / LOG_FILE_NAME)
    log_thread_exceptions()
    set_language(detect_language())
    # The class names the window for the desktop: on Linux it matches
    # StartupWMClass of the menu entry, so the dock shows the Aulari icon.
    root = tk.Tk(className=WINDOW_CLASS)
    set_window_icon(root)
    root.title(text("app_title"))
    root.minsize(MIN_WIDTH, MIN_HEIGHT)
    try:
        app = CampusApp(app_dir)
        set_language(app.settings.language or detect_language())
        MainWindow(root, app)
        root.mainloop()
    except json.JSONDecodeError:
        messagebox.showerror(text("app_title"), text("error_config_corrupt"))
        root.destroy()
