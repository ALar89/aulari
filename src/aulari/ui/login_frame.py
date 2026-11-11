"""Login screen: browser flow with launch.php, received automatically (RF2, D1).

'Open browser' registers this app for moodlemobile:// (url_handler), opens a
local socket (login_handoff) and opens launch.php. When the browser asks to
open Aulari, the callback process sends the URL here, and the window
checks it in the background. Registration and socket are removed when the
login ends, fails, times out or the screen closes.

A hidden manual paste field stays available as a fallback. The pasted URL
contains the token: the entry shows dots and is cleared right after reading.

On macOS the app bundle declares moodlemobile:// itself (mac_url_handler), so
there is no registration and no socket: macOS hands the redirect to the
running app, ui/main.py passes it to receive_url() and it is checked with
the passport of the current attempt. That needs the bundle and Aulari being
the default app for the scheme; otherwise (for example, run from source) the
manual fallback is shown from the start, with a button that copies the
launch.php URL (it holds no token) to paste into a browser tab whose
developer tools are already recording.

Sites that allow no browser login (typeoflogin 1, D9) get a username and
password form instead. The password entry is cleared as soon as it is read
and the password is only passed to the login request, never kept.
"""

import functools
import logging
import sys
import tkinter as tk
import webbrowser
from collections.abc import Callable
from tkinter import ttk

from aulari import auth
from aulari.app import CampusApp
from aulari.texts import text
from aulari.ui import mac_url_handler, url_handler
from aulari.ui.login_handoff import HandoffServer
from aulari.ui.messages import error_message
from aulari.ui.worker import Worker

PADDING = 12
WRAP_PIXELS = 480
SECRET_CHAR = "•"
POLL_MS = 300
WAIT_LIMIT_MS = 10 * 60 * 1000  # stop waiting for the browser after 10 minutes

logger = logging.getLogger(__name__)


def is_macos() -> bool:
    """Return True when running on macOS."""
    result = sys.platform == "darwin"
    return result


def system_text(key: str) -> str:
    """Return the text for key, or its '<key>_macos' variant on macOS.

    Raises: KeyError if the text is missing.
    """
    variant = f"{key}_macos" if is_macos() else key
    result = text(variant)
    return result


class LoginFrame(ttk.Frame):
    """Frame with the site URL, the login steps and the manual fallback."""

    def __init__(
        self,
        parent: tk.Misc,
        app: CampusApp,
        worker: Worker,
        on_logged_in: Callable[[], None],
        on_back: Callable[[], None] | None = None,
    ) -> None:
        """Build the widgets."""
        super().__init__(parent, padding=PADDING)
        self._app = app
        self._worker = worker
        self._on_logged_in = on_logged_in
        self._on_back = on_back
        self._passport = ""
        self._server = None
        self._waited_ms = 0
        self._site = tk.StringVar(value=app.settings.site_url)
        self._status = tk.StringVar()
        self._manual_visible = False
        self._copy_button = None
        self._password_visible = False
        self._timeout_id = None
        # macOS: the app bundle receives moodlemobile:// itself (no registry, no socket).
        self._mac_automatic = is_macos() and mac_url_handler.automatic_login_available()
        self._build()
        self.bind("<Destroy>", self._on_destroy)

    # --- widgets -------------------------------------------------------

    def _build(self) -> None:
        """Create and place the widgets in a single column."""
        ttk.Label(self, text=text("login_title"), font=("", 14, "bold")).pack(anchor="w")
        ttk.Label(self, text=text("login_site_label")).pack(anchor="w", pady=(PADDING, 0))
        ttk.Entry(self, textvariable=self._site, width=60).pack(fill="x")
        # With the macOS automatic login the steps are the same as on Windows.
        steps = text("login_steps") if self._mac_automatic else system_text("login_steps")
        ttk.Label(self, text=steps, wraplength=WRAP_PIXELS, justify="left").pack(
            anchor="w", pady=PADDING
        )
        self._browser_button = ttk.Button(
            self, text=text("login_open_browser"), command=self._open_browser
        )
        self._browser_button.pack(anchor="w")
        self._build_password_form()
        if self._on_back is not None and self._app.previous_site() is not None:
            ttk.Button(self, text=text("login_back"), command=self._back).pack(
                anchor="w", pady=(PADDING // 2, 0)
            )
        ttk.Label(
            self, textvariable=self._status, wraplength=WRAP_PIXELS, foreground="#1a5fb4"
        ).pack(anchor="w", pady=(PADDING, 0))
        self._manual_toggle = ttk.Button(
            self, text=text("login_manual_toggle"), command=self._toggle_manual
        )
        self._manual_toggle.pack(anchor="w", pady=(PADDING, 0))
        self._manual = ttk.Frame(self)
        ttk.Label(
            self._manual,
            text=system_text("login_manual_steps"),
            wraplength=WRAP_PIXELS,
            justify="left",
        ).pack(anchor="w")
        if is_macos():
            self._copy_button = ttk.Button(
                self._manual, text=text("login_copy_launch"), command=self._copy_launch_url
            )
            self._copy_button.pack(anchor="w", pady=(PADDING // 2, PADDING // 2))
        self._paste = ttk.Entry(self._manual, show=SECRET_CHAR, width=60)
        self._paste.pack(fill="x")
        self._paste.bind("<Return>", self._on_return)
        self._login_button = ttk.Button(
            self._manual, text=text("login_button"), command=self._login
        )
        self._login_button.pack(anchor="w", pady=(PADDING, 0))
        if is_macos() and not self._mac_automatic:
            self._toggle_manual()  # the only way to log in here

    def _build_password_form(self) -> None:
        """Create the username and password form, hidden until it is needed (D9)."""
        self._password_form = ttk.Frame(self)
        ttk.Label(
            self._password_form,
            text=text("login_password_steps"),
            wraplength=WRAP_PIXELS,
            justify="left",
        ).pack(anchor="w")
        ttk.Label(self._password_form, text=text("login_username")).pack(
            anchor="w", pady=(PADDING // 2, 0)
        )
        self._username = ttk.Entry(self._password_form, width=40)
        self._username.pack(anchor="w")
        ttk.Label(self._password_form, text=text("login_password")).pack(
            anchor="w", pady=(PADDING // 2, 0)
        )
        self._password = ttk.Entry(self._password_form, show=SECRET_CHAR, width=40)
        self._password.pack(anchor="w")
        self._password.bind("<Return>", self._on_password_return)
        self._password_button = ttk.Button(
            self._password_form, text=text("login_button"), command=self._password_login
        )
        self._password_button.pack(anchor="w", pady=(PADDING // 2, 0))

    def _show_password_form(self) -> None:
        """Show the username and password form below the browser button."""
        if not self._password_visible:
            self._password_visible = True
            self._password_form.pack(
                anchor="w", fill="x", pady=(PADDING, 0), after=self._browser_button
            )
        self._username.focus_set()

    def _toggle_manual(self) -> None:
        """Show or hide the manual paste fallback."""
        self._manual_visible = not self._manual_visible
        if self._manual_visible:
            self._manual.pack(anchor="w", fill="x", pady=(PADDING, 0))
        else:
            self._manual.pack_forget()

    def _set_busy(self, busy: bool) -> None:
        """Enable or disable the buttons while a check is running."""
        state = "disabled" if busy else "normal"
        self._browser_button.configure(state=state)
        self._login_button.configure(state=state)
        self._password_button.configure(state=state)
        if self._copy_button is not None:
            self._copy_button.configure(state=state)

    # --- waiting for the browser ----------------------------------------

    def _start_waiting(self) -> None:
        """Wait for the browser: on macOS for receive_url(), elsewhere on a local socket.

        On Windows and Linux the URL handler is registered and the socket
        opened; if that fails, the manual fallback is shown instead.
        """
        if self._mac_automatic:
            self._timeout_id = self.after(WAIT_LIMIT_MS, self._wait_timed_out)
            self._status.set(text("login_waiting"))
        else:
            try:
                url_handler.register(self._app.app_dir)
                self._server = HandoffServer(self._app.app_dir)
                self._waited_ms = 0
                self.after(POLL_MS, self._poll_browser)
                self._status.set(text("login_waiting"))
            except OSError as error:
                logger.warning("Automatic login not available: %s", error)
                self._stop_waiting()
                self._status.set(text("login_auto_unavailable"))
                if not self._manual_visible:
                    self._toggle_manual()

    def _wait_timed_out(self) -> None:
        """macOS: stop waiting for the browser after WAIT_LIMIT_MS."""
        self._timeout_id = None
        self._status.set(text("login_timeout"))

    def _stop_waiting(self) -> None:
        """Stop the timer, close the socket and remove the URL handler (safe to call twice)."""
        if self._timeout_id is not None:
            self.after_cancel(self._timeout_id)
            self._timeout_id = None
        if self._server is not None:
            self._server.close()
            self._server = None
        if sys.platform in ("win32", "linux"):  # the macOS bundle declares the scheme
            try:
                url_handler.unregister(self._app.app_dir)
            except OSError as error:
                logger.warning("Could not remove the moodlemobile:// handler: %s", error)

    def _poll_browser(self) -> None:
        """Main thread: check the socket; give up after WAIT_LIMIT_MS."""
        if self._server is not None:
            url = None
            try:
                url = self._server.poll()
            except OSError as error:
                logger.warning("Login handoff failed: %s", error)
            self._waited_ms = self._waited_ms + POLL_MS
            if url is not None:
                self._stop_waiting()
                self._check(url)
            elif self._waited_ms >= WAIT_LIMIT_MS:
                self._stop_waiting()
                self._status.set(text("login_timeout"))
            else:
                self.after(POLL_MS, self._poll_browser)

    def _on_destroy(self, event: tk.Event) -> None:
        """Clean up when this screen (not one of its children) is destroyed."""
        if event.widget is self:
            self._stop_waiting()

    # --- actions -------------------------------------------------------

    def _new_attempt(self) -> str:
        """Save the site URL and start a new login attempt; return its launch.php URL."""
        self._stop_waiting()
        self._app.set_site_url(self._site.get())
        self._site.set(self._app.settings.site_url)
        launch_url, self._passport = self._app.start_login()
        return launch_url

    def _open_browser(self) -> None:
        """Save the site URL and ask the site, in the background, which login it allows."""
        self._stop_waiting()
        self._app.set_site_url(self._site.get())
        self._site.set(self._app.settings.site_url)
        self._set_busy(True)
        self._status.set(text("login_working"))
        self._worker.start(
            self._app.needs_password_login, self._login_type_known, self._login_type_unknown
        )

    def _login_type_known(self, needs_password: object) -> None:
        """Main thread: show the password form (D9) or go on with the browser."""
        self._set_busy(False)
        if needs_password:
            self._status.set("")
            self._show_password_form()
        else:
            self._launch_browser()

    def _login_type_unknown(self, error: Exception) -> None:
        """Main thread: the public config could not be read; try the browser as before."""
        logger.warning("Public config not available: %s: %s", type(error).__name__, error)
        self._set_busy(False)
        self._launch_browser()

    def _launch_browser(self) -> None:
        """Start a new attempt, wait for the browser and open it."""
        launch_url = self._new_attempt()
        self._start_waiting()
        webbrowser.open(launch_url)

    def _copy_launch_url(self) -> None:
        """macOS: start a new attempt and copy its launch.php URL (it holds no token)."""
        launch_url = self._new_attempt()
        self.clipboard_clear()
        self.clipboard_append(launch_url)
        self._status.set(text("login_copied"))

    def _back(self) -> None:
        """Return to the academic year that was active before (RF19)."""
        previous = self._app.previous_site()
        if previous is not None and self._on_back is not None:
            self._stop_waiting()
            self._app.switch_site(previous)
            self._on_back()

    def receive_url(self, redirect_url: str) -> None:
        """macOS: check a moodlemobile:// URL that the system handed to the app.

        It is only accepted while a login attempt exists (its passport) and no
        check is running; anything else is ignored, logging only its shape.
        """
        if self._passport and not self._worker.is_busy():
            self._stop_waiting()
            self._check(redirect_url)
        else:
            logger.info("Login URL ignored: %s", auth.redirect_shape(redirect_url))
            if not self._passport:
                self._status.set(text("login_need_browser_first"))

    def _on_return(self, _event: tk.Event) -> None:
        """Pressing Enter in the paste field logs in."""
        self._login()

    def _login(self) -> None:
        """Manual fallback: read and clear the pasted URL, then check it."""
        pasted = self._paste.get().strip()
        self._paste.delete(0, tk.END)
        if not self._passport:
            self._status.set(text("login_need_browser_first"))
        elif pasted:
            self._stop_waiting()
            self._check(pasted)

    def _on_password_return(self, _event: tk.Event) -> None:
        """Pressing Enter in the password field logs in."""
        self._password_login()

    def _password_login(self) -> None:
        """Read and clear the password at once, then log in in the background (D9)."""
        username = self._username.get().strip()
        password = self._password.get()
        self._password.delete(0, tk.END)
        if username and password:
            self._set_busy(True)
            self._status.set(text("login_working"))
            task = functools.partial(self._app.finish_password_login, username, password)
            self._worker.start(task, self._login_done, self._login_failed)
        else:
            self._status.set(text("login_password_missing"))

    def _check(self, redirect_url: str) -> None:
        """Check a redirect URL in the background."""
        logger.info("Login redirect received: %s", auth.redirect_shape(redirect_url))
        self._set_busy(True)
        self._status.set(text("login_working"))
        task = functools.partial(self._app.finish_login, redirect_url, self._passport)
        self._worker.start(task, self._login_done, self._login_failed)

    def _login_done(self, _user_id: object) -> None:
        """Main thread: the token is stored; go to the main screen."""
        self._passport = ""
        self._set_busy(False)
        self._on_logged_in()

    def _login_failed(self, error: Exception) -> None:
        """Main thread: show what went wrong and let the user try again."""
        logger.warning("Login failed: %s: %s", type(error).__name__, error)
        self._set_busy(False)
        self._status.set(error_message(error))
