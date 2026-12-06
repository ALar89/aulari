"""Login screen in two steps (design.md section 15.4, RF1, RF2, D1, D9).

Step 1 asks for the campus address; the public config then decides the
method. Step 2 shows the campus with 'Change' and either the browser login
(launch.php, received through moodlemobile:// as in the Tkinter interface)
or the username and password form of D9.

Secrets: the pasted redirect and the password are read from fields that show
dots and are cleared at once; they only go to the login request and are
never kept, logged or shown.

On macOS (pull request #9 by wilantr0) the app bundle declares
moodlemobile:// itself, so there is no registration and no socket: macOS
hands the redirect to the running app, qt/url_receiver.py and the main
window pass it to receive_url(), and it is checked with the passport of the
current attempt. That needs the bundle and Aulari being the default app for
the scheme; otherwise (for example, run from source) the manual paste is
shown from the start, with a button that copies the launch.php address (it
holds no token).
"""

import functools
import logging
import sys
import webbrowser

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from aulari import auth, mac_url_handler, organizer, url_handler
from aulari.app import AppError, CampusApp
from aulari.config import default_site_url
from aulari.login_handoff import HandoffServer
from aulari.messages import error_message
from aulari.qt.login.tutorial_dialog import TutorialDialog
from aulari.qt.logo import LogoWidget
from aulari.qt.primary_button import PrimaryButton
from aulari.qt.worker import Worker
from aulari.texts import text

CARD_WIDTH = 400
CARD_MARGIN = 32
LOGO_SIZE = 56
TITLE_POINT_SIZE_STEP = 7
POLL_MS = 300
WAIT_LIMIT_MS = 10 * 60 * 1000  # stop waiting for the browser after 10 minutes
CARONTE_URL = "https://caronte.uab.cat"
SCHEME_SEPARATOR = "://"
DEFAULT_SCHEME = "https://"

logger = logging.getLogger(__name__)


def is_macos() -> bool:
    """Return True when running on macOS (its own way to receive the login, D14)."""
    result = sys.platform == "darwin"
    return result


def normalize_address(typed: str) -> str:
    """Return the typed campus address with 'https://' added if it has no scheme.

    The address bar of a browser often hides the scheme, so users copy
    'e-aules.uab.cat/2026-27'. An empty text stays empty.
    """
    result = typed.strip()
    if result and SCHEME_SEPARATOR not in result:
        result = DEFAULT_SCHEME + result
    return result


def display_address(site_url: str) -> str:
    """Return the site address without its scheme, as the browser shows it."""
    result = site_url
    if SCHEME_SEPARATOR in site_url:
        result = site_url.split(SCHEME_SEPARATOR, 1)[1]
    return result


def link_label(content: str) -> QLabel:
    """Return a label that shows content as a link and reports clicks."""
    result = QLabel(f'<a href="#">{content}</a>')
    result.setTextFormat(Qt.TextFormat.RichText)
    result.setTextInteractionFlags(
        Qt.TextInteractionFlag.LinksAccessibleByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
    )
    return result


def note_label(content: str) -> QLabel:
    """Return a wrapped label for a secondary note."""
    result = QLabel(content)
    result.setWordWrap(True)
    result.setEnabled(False)  # drawn in the style's dimmed text colour
    return result


def bold_label(content: str) -> QLabel:
    """Return a label in bold."""
    result = QLabel(content)
    font = QFont(result.font())
    font.setBold(True)
    result.setFont(font)
    return result


class LoginScreen(QWidget):
    """The two login steps in a centred card, with the footer below it."""

    logged_in = Signal()
    back_requested = Signal()  # go back to the campus that was active before

    def __init__(self, app: CampusApp, worker: Worker, parent: QWidget | None = None) -> None:
        """Create both steps and show step 1."""
        super().__init__(parent)
        self._app = app
        self._worker = worker
        self._passport = ""
        self._server = None
        self._waited_ms = 0
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll_browser)
        self._copy_button = None
        # macOS: the app bundle receives moodlemobile:// itself (no registry, no socket).
        self._mac_automatic = is_macos() and mac_url_handler.automatic_login_available()
        self._mac_timer = QTimer(self)
        self._mac_timer.setSingleShot(True)
        self._mac_timer.setInterval(WAIT_LIMIT_MS)
        self._mac_timer.timeout.connect(self._wait_timed_out)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.step1 = self._build_step1()
        self.step2 = self._build_step2()
        self.step2.setVisible(False)

        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setFixedWidth(CARD_WIDTH)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(CARD_MARGIN, CARD_MARGIN, CARD_MARGIN, CARD_MARGIN)
        card_layout.addLayout(self._build_heading())
        card_layout.addWidget(self.step1)
        card_layout.addWidget(self.step2)
        card_layout.addWidget(self.status)

        footer = note_label(text("login_footer"))
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Stretches centre the card; an alignment flag would size it without
        # its fixed width, and the wrapped notes would be cut.
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card)
        row.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(footer)
        layout.addStretch(1)

    # --- widgets -------------------------------------------------------

    def _build_heading(self) -> QVBoxLayout:
        """Return the logo, the welcome title and the intro, centred."""
        result = QVBoxLayout()
        title = QLabel(text("login_welcome"))
        font = QFont(title.font())
        font.setPointSize(font.pointSize() + TITLE_POINT_SIZE_STEP)
        font.setBold(True)
        title.setFont(font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        intro = note_label(text("login_intro"))
        intro.setAlignment(Qt.AlignmentFlag.AlignCenter)
        result.addWidget(LogoWidget(LOGO_SIZE), alignment=Qt.AlignmentFlag.AlignHCenter)
        result.addWidget(title)
        result.addWidget(intro)
        return result

    def _build_step1(self) -> QWidget:
        """Return step 1: campus address, suggestions, 'Continue' and the tutorial link."""
        result = QWidget()
        self.address = QLineEdit()
        self.address.setPlaceholderText(text("login_address_placeholder"))
        self.address.returnPressed.connect(self._continue)
        eaules_url = default_site_url()
        eaules_label = text("login_suggest_eaules", year=organizer.site_label(eaules_url))
        # One per row: side by side they do not fit with wider fonts (Ubuntu).
        suggestions = QVBoxLayout()
        suggestions.addWidget(
            self._suggestion(eaules_label, eaules_url), alignment=Qt.AlignmentFlag.AlignLeft
        )
        suggestions.addWidget(
            self._suggestion(text("login_suggest_caronte"), CARONTE_URL),
            alignment=Qt.AlignmentFlag.AlignLeft,
        )
        self.continue_button = PrimaryButton(text("login_continue"))
        self.continue_button.clicked.connect(self._continue)
        where = link_label(text("login_where"))
        where.linkActivated.connect(self._show_tutorial)
        self.back_link = link_label(text("login_back"))
        self.back_link.linkActivated.connect(self.back_requested.emit)

        layout = QVBoxLayout(result)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(bold_label(text("login_address_label")))
        layout.addWidget(self.address)
        layout.addWidget(note_label(text("login_suggestions")))
        layout.addLayout(suggestions)
        layout.addWidget(self.continue_button)
        layout.addWidget(where)
        layout.addWidget(self.back_link)
        return result

    def _suggestion(self, label: str, url: str) -> QPushButton:
        """Return a button that only fills the address field (no campus-specific code)."""
        result = QPushButton(label)
        result.clicked.connect(functools.partial(self.address.setText, url))
        return result

    def _build_step2(self) -> QWidget:
        """Return step 2: the detected campus, then the browser or the password login."""
        result = QWidget()
        self.campus_label = bold_label("")
        change = link_label(text("login_change"))
        change.linkActivated.connect(self._change)
        campus = QFrame()
        campus.setFrameShape(QFrame.Shape.StyledPanel)
        campus_layout = QHBoxLayout(campus)
        campus_layout.addWidget(self.campus_label, stretch=1)
        campus_layout.addWidget(change)

        self.browser_part = self._build_browser_part()
        self.password_part = self._build_password_part()
        layout = QVBoxLayout(result)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(campus)
        layout.addWidget(self.browser_part)
        layout.addWidget(self.password_part)
        return result

    def _build_browser_part(self) -> QWidget:
        """Return the browser login with its hidden manual fallback."""
        result = QWidget()
        self.browser_button = PrimaryButton(text("login_browser_button"))
        self.browser_button.clicked.connect(self._open_browser)
        manual_link = link_label(text("login_manual_link"))
        manual_link.linkActivated.connect(self._toggle_manual)
        self.manual_part = self._build_manual_part()

        layout = QVBoxLayout(result)
        layout.setContentsMargins(0, 0, 0, 0)
        browser_note = note_label(text("login_browser_note"))
        manual_note = note_label(text("login_steps_macos"))
        layout.addWidget(self.browser_button)
        layout.addWidget(browser_note)
        layout.addWidget(manual_note)
        layout.addWidget(manual_link)
        layout.addWidget(self.manual_part)
        if self.manual_only():
            self.browser_button.setVisible(False)
            browser_note.setVisible(False)
            manual_link.setVisible(False)
        else:
            manual_note.setVisible(False)
            self.manual_part.setVisible(False)
        return result

    def manual_only(self) -> bool:
        """Return True on a Mac where Aulari does not receive moodlemobile:// links."""
        result = is_macos() and not self._mac_automatic
        return result

    def _build_manual_part(self) -> QWidget:
        """Return the manual paste of the moodlemobile:// redirect."""
        result = QWidget()
        steps_key = "login_manual_steps_macos" if is_macos() else "login_manual_steps"
        steps = QLabel(text(steps_key))
        steps.setWordWrap(True)
        self.paste = QLineEdit()
        self.paste.setEchoMode(QLineEdit.EchoMode.Password)
        self.paste.returnPressed.connect(self._paste_login)
        self.paste_button = QPushButton(text("login_button"))
        self.paste_button.clicked.connect(self._paste_login)

        layout = QVBoxLayout(result)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(steps)
        if is_macos():
            self._copy_button = QPushButton(text("login_copy_launch"))
            self._copy_button.clicked.connect(self._copy_launch_url)
            layout.addWidget(self._copy_button)
        layout.addWidget(self.paste)
        layout.addWidget(self.paste_button)
        return result

    def _build_password_part(self) -> QWidget:
        """Return the username and password form (D9)."""
        result = QWidget()
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self._password_login)
        self.sign_in_button = PrimaryButton(text("login_sign_in"))
        self.sign_in_button.clicked.connect(self._password_login)

        layout = QVBoxLayout(result)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(bold_label(text("login_username")))
        layout.addWidget(self.username)
        layout.addWidget(bold_label(text("login_password")))
        layout.addWidget(self.password)
        layout.addWidget(self.sign_in_button)
        layout.addWidget(note_label(text("login_password_note")))
        return result

    def _set_busy(self, busy: bool) -> None:
        """Enable or disable the buttons while a check runs in the background."""
        enabled = not busy
        self.continue_button.setEnabled(enabled)
        self.browser_button.setEnabled(enabled)
        self.paste_button.setEnabled(enabled)
        self.sign_in_button.setEnabled(enabled)
        if self._copy_button is not None:
            self._copy_button.setEnabled(enabled)

    # --- steps ---------------------------------------------------------

    def show_step1(self, address: str = "") -> None:
        """Show the campus address step with address filled in, and 'Back' if useful."""
        self.stop_waiting()
        self.address.setText(address)
        self.back_link.setVisible(self._app.previous_site() is not None)
        self._passport = ""
        self.step2.setVisible(False)
        self.step1.setVisible(True)
        self.status.setText("")
        self.address.setFocus()

    def _show_step2(self, needs_password: bool) -> None:
        """Show the detected campus with the password form (D9) or the browser login."""
        self.campus_label.setText(display_address(self._app.settings.site_url))
        self.password_part.setVisible(needs_password)
        self.browser_part.setVisible(not needs_password)
        self.step1.setVisible(False)
        self.step2.setVisible(True)
        self.status.setText("")
        if needs_password:
            self.username.setFocus()

    def _show_tutorial(self) -> None:
        """Open the tutorial on where to find the campus address."""
        TutorialDialog(self).exec()

    def _change(self) -> None:
        """Go back to step 1 to type another address."""
        self.show_step1(self._app.settings.site_url)

    def _toggle_manual(self) -> None:
        """Show or hide the manual paste fallback."""
        self.manual_part.setVisible(not self.manual_part.isVisible())

    # --- step 1: detect the login method ---------------------------------

    def _continue(self) -> None:
        """Save the address and ask the site, in the background, which login it allows."""
        address = normalize_address(self.address.text())
        if not address:
            self.status.setText(text("login_address_missing"))
        else:
            saved = False
            try:
                self._app.set_site_url(address)
                saved = True
            except (AppError, OSError) as error:
                self.status.setText(error_message(error))
            if saved:
                self._set_busy(True)
                self.status.setText(text("login_working"))
                self._worker.start(
                    self._app.needs_password_login, self._method_known, self._method_unknown
                )

    def _method_known(self, needs_password: object) -> None:
        """Main thread: show step 2 for the method the site allows."""
        self._set_busy(False)
        self._show_step2(bool(needs_password))

    def _method_unknown(self, error: Exception) -> None:
        """Main thread: the public config could not be read; offer the browser, as before."""
        logger.warning("Public config not available: %s: %s", type(error).__name__, error)
        self._set_busy(False)
        self._show_step2(False)

    # --- step 2: browser login ------------------------------------------

    def _new_attempt(self) -> str:
        """Start a new login attempt and return its launch.php address."""
        self.stop_waiting()
        launch_url, self._passport = self._app.start_login()
        return launch_url

    def _open_browser(self) -> None:
        """Wait for the browser's moodlemobile:// answer and open launch.php."""
        launch_url = self._new_attempt()
        self._start_waiting()
        webbrowser.open(launch_url)

    def _copy_launch_url(self) -> None:
        """macOS: start a new attempt and copy its launch.php address (it holds no token)."""
        launch_url = self._new_attempt()
        QGuiApplication.clipboard().setText(launch_url)
        self.status.setText(text("login_copied"))

    def _start_waiting(self) -> None:
        """Wait for the browser: on macOS for receive_url(), elsewhere on a local socket.

        On Windows and Linux the URL handler is registered and the socket
        opened; if that fails, the manual way is offered instead.
        """
        if self._mac_automatic:
            self._mac_timer.start()
            self.status.setText(text("login_waiting"))
        else:
            try:
                url_handler.register(self._app.app_dir)
                self._server = HandoffServer(self._app.app_dir)
                self._waited_ms = 0
                self._timer.start()
                self.status.setText(text("login_waiting"))
            except OSError as error:
                logger.warning("Automatic login not available: %s", error)
                self.stop_waiting()
                self.status.setText(text("login_auto_unavailable"))
                self.manual_part.setVisible(True)

    def _wait_timed_out(self) -> None:
        """macOS: stop waiting for the browser after WAIT_LIMIT_MS."""
        self.status.setText(text("login_timeout"))

    def receive_url(self, redirect_url: str) -> None:
        """macOS: check a moodlemobile:// URL that the system handed to the app.

        It is only accepted while a login attempt exists (its passport) and no
        check is running; anything else is ignored, logging only its shape.
        """
        if self._passport and not self._worker.is_busy():
            self.stop_waiting()
            self._check(redirect_url)
        else:
            logger.info("Login URL ignored: %s", auth.redirect_shape(redirect_url))
            if not self._passport:
                self.status.setText(text("login_need_browser_first"))

    def stop_waiting(self) -> None:
        """Stop the timers, close the socket and remove the URL handler (safe to call twice)."""
        self._timer.stop()
        self._mac_timer.stop()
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
        url = None
        try:
            url = self._server.poll()
        except OSError as error:
            logger.warning("Login handoff failed: %s", error)
        self._waited_ms = self._waited_ms + POLL_MS
        if url is not None:
            self.stop_waiting()
            self._check(url)
        elif self._waited_ms >= WAIT_LIMIT_MS:
            self.stop_waiting()
            self.status.setText(text("login_timeout"))

    def _paste_login(self) -> None:
        """Manual fallback: read and clear the pasted redirect, then check it."""
        pasted = self.paste.text().strip()
        self.paste.clear()
        if not self._passport:
            self.status.setText(text("login_need_browser_first"))
        elif pasted:
            self.stop_waiting()
            self._check(pasted)

    def _check(self, redirect_url: str) -> None:
        """Check a moodlemobile:// redirect in the background."""
        logger.info("Login redirect received: %s", auth.redirect_shape(redirect_url))
        self._set_busy(True)
        self.status.setText(text("login_working"))
        task = functools.partial(self._app.finish_login, redirect_url, self._passport)
        self._worker.start(task, self._login_done, self._login_failed)

    # --- step 2: password login (D9) ------------------------------------

    def _password_login(self) -> None:
        """Read and clear the password at once, then log in in the background."""
        username = self.username.text().strip()
        password = self.password.text()
        self.password.clear()
        if username and password:
            self._set_busy(True)
            self.status.setText(text("login_working"))
            task = functools.partial(self._app.finish_password_login, username, password)
            self._worker.start(task, self._login_done, self._login_failed)
        else:
            self.status.setText(text("login_password_missing"))

    # --- outcome -------------------------------------------------------

    def _login_done(self, _user_id: object) -> None:
        """Main thread: the token is stored; tell the window."""
        self._passport = ""
        self._set_busy(False)
        self.status.setText("")
        self.logged_in.emit()

    def _login_failed(self, error: Exception) -> None:
        """Main thread: show what went wrong and let the user try again."""
        logger.warning("Login failed: %s: %s", type(error).__name__, error)
        self._set_busy(False)
        self.status.setText(error_message(error))
