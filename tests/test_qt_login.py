"""Tests for the Qt login in two steps and its tutorial (Phase 6.2).

They run without a screen ('offscreen' platform) and are skipped if PySide6
is not installed. The moodlemobile:// handler, the local socket and the
browser are replaced, so nothing on the system changes.
"""

import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import requests

from aulari.texts import text

QT_AVAILABLE = True
try:
    from PySide6.QtCore import QEvent, QUrl
    from PySide6.QtGui import QFileOpenEvent, QPalette
    from PySide6.QtWidgets import QApplication

    from aulari.qt import theme
    from aulari.qt.login import login_screen
    from aulari.qt.login.login_screen import LoginScreen, display_address, normalize_address
    from aulari.qt.login.tutorial_dialog import TutorialDialog, address_bar_html
    from aulari.qt.logo import logo_svg
    from aulari.qt.primary_button import PrimaryButton, primary_palette
    from aulari.qt.url_receiver import LoginUrlReceiver, login_url_of
    from aulari.qt.worker import Worker
except ImportError:
    QT_AVAILABLE = False

TIMEOUT_SECONDS = 5.0
REDIRECT = "moodlemobile://token=not-a-real-token"
URL_HANDLER_PATCH = None


def setUpModule() -> None:
    """Create the QApplication off screen and replace the URL handler module."""
    global URL_HANDLER_PATCH  # noqa: PLW0603 - one patch for the whole module
    if QT_AVAILABLE:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if QApplication.instance() is None:
            QApplication([])
        URL_HANDLER_PATCH = mock.patch.object(login_screen, "url_handler")
        URL_HANDLER_PATCH.start()


def tearDownModule() -> None:
    """Put the real URL handler module back."""
    if URL_HANDLER_PATCH is not None:
        URL_HANDLER_PATCH.stop()


def process_events_until(condition: object) -> bool:
    """Let Qt deliver queued signals until condition() is true; return whether it is."""
    deadline = time.monotonic() + TIMEOUT_SECONDS
    reached = condition()
    while not reached and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)
        reached = condition()
    return reached


class FakeLoginApp:
    """The CampusApp members the login screen uses, with a chosen login method."""

    def __init__(self, app_dir: Path, needs_password: bool = False) -> None:
        """Start with no site typed and no attempts."""
        self.app_dir = app_dir
        self.settings = SimpleNamespace(site_url="")
        self.needs_password = needs_password
        self.config_error = None
        self.attempts = 0
        self.logins = []
        self.redirects = []

    def previous_site(self) -> str | None:
        """There is no other site to go back to."""
        return None

    def set_site_url(self, site_url: str) -> None:
        """Remember the site, without the trailing slash, as CampusApp does."""
        self.settings.site_url = site_url.strip().rstrip("/")

    def needs_password_login(self) -> bool:
        """Return the login method, or fail as an unreachable public config.

        Raises: the configured error, if any.
        """
        if self.config_error is not None:
            raise self.config_error
        return self.needs_password

    def start_login(self) -> tuple[str, str]:
        """Return a launch URL and a passport that change on every attempt."""
        self.attempts = self.attempts + 1
        passport = f"passport{self.attempts}"
        result = (f"{self.settings.site_url}/admin/tool/mobile/launch.php?p={passport}", passport)
        return result

    def finish_login(self, redirect_url: str, passport: str) -> int:
        """Record the redirect and its passport; return a user id."""
        self.redirects.append((redirect_url, passport))
        return 7

    def finish_password_login(self, username: str, password: str) -> int:
        """Record the login and return a user id."""
        self.logins.append((username, password))
        return 42


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class AddressTests(unittest.TestCase):
    """How a typed address is completed and shown."""

    def test_scheme_is_added_only_when_missing(self) -> None:
        """A copied 'host/path' gets https://; full addresses and empty text stay as they are."""
        self.assertEqual(
            normalize_address(" e-aules.uab.cat/2026-27 "), "https://e-aules.uab.cat/2026-27"
        )
        self.assertEqual(normalize_address("https://caronte.uab.cat"), "https://caronte.uab.cat")
        self.assertEqual(normalize_address("   "), "")

    def test_display_without_scheme(self) -> None:
        """Step 2 shows the address as the browser does, without https://."""
        self.assertEqual(display_address("https://caronte.uab.cat"), "caronte.uab.cat")
        self.assertEqual(display_address("caronte.uab.cat"), "caronte.uab.cat")


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class LoginScreenTests(unittest.TestCase):
    """Both steps, the browser login and the password login (D9)."""

    def setUp(self) -> None:
        """Create the screen with a fake app on Windows; nothing reaches the system."""
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        platform = mock.patch.object(login_screen.sys, "platform", "win32")
        platform.start()
        self.addCleanup(platform.stop)
        self.app = FakeLoginApp(Path(self.folder.name))
        self.screen = LoginScreen(self.app, Worker())
        self.logged_in = []
        self.screen.logged_in.connect(lambda: self.logged_in.append(True))

    def tearDown(self) -> None:
        """Stop waiting and delete the screen."""
        self.screen.stop_waiting()
        self.screen.deleteLater()

    def continue_with(self, address: str) -> None:
        """Type an address, press Continue and wait for step 2."""
        self.screen.address.setText(address)
        self.screen.continue_button.click()
        self.assertTrue(process_events_until(lambda: not self.screen.step2.isHidden()))

    def test_starts_at_step1_and_needs_an_address(self) -> None:
        """Step 1 shows first; Continue without an address asks for one."""
        self.assertFalse(self.screen.step1.isHidden())
        self.assertTrue(self.screen.step2.isHidden())
        self.screen.continue_button.click()
        self.assertEqual(self.screen.status.text(), text("login_address_missing"))

    def test_suggestion_only_fills_the_field(self) -> None:
        """A suggestion writes its address and does not log in."""
        caronte = self.screen.step1.findChildren(login_screen.QPushButton)[1]
        caronte.click()
        self.assertEqual(self.screen.address.text(), login_screen.CARONTE_URL)
        self.assertEqual(self.app.attempts, 0)

    def test_password_site_and_cleared_password(self) -> None:
        """A typeoflogin 1 site gets the form; the password field is emptied at once."""
        self.app.needs_password = True
        self.continue_with("caronte.uab.cat")
        self.assertEqual(self.app.settings.site_url, "https://caronte.uab.cat")
        self.assertEqual(self.screen.campus_label.text(), "caronte.uab.cat")
        self.assertFalse(self.screen.password_part.isHidden())
        self.assertTrue(self.screen.browser_part.isHidden())
        self.screen.username.setText(" alu ")
        self.screen.password.setText("s3cret")
        self.screen.sign_in_button.click()
        self.assertEqual(self.screen.password.text(), "")
        self.assertTrue(process_events_until(lambda: self.logged_in))
        self.assertEqual(self.app.logins, [("alu", "s3cret")])
        self.assertEqual(self.app.attempts, 0)  # no launch.php attempt

    def test_missing_username_or_password(self) -> None:
        """Without both fields nothing is sent."""
        self.app.needs_password = True
        self.continue_with("https://caronte.uab.cat")
        self.screen.password.setText("s3cret")
        self.screen.sign_in_button.click()
        self.assertEqual(self.screen.status.text(), text("login_password_missing"))
        self.assertEqual(self.app.logins, [])

    def test_browser_login_receives_the_redirect(self) -> None:
        """The browser opens launch.php; the socket's redirect is checked with its passport."""
        self.continue_with("https://moodle.example.test/2026-27")
        self.assertFalse(self.screen.browser_part.isHidden())
        server = mock.Mock()
        server.poll.return_value = REDIRECT
        with (
            mock.patch.object(login_screen, "HandoffServer", return_value=server),
            mock.patch.object(login_screen.webbrowser, "open") as browser,
        ):
            self.screen.browser_button.click()
        self.assertTrue(browser.call_args.args[0].endswith("launch.php?p=passport1"))
        self.assertTrue(process_events_until(lambda: self.logged_in))
        self.assertEqual(self.app.redirects, [(REDIRECT, "passport1")])
        server.close.assert_called_once()

    def test_unreadable_config_offers_the_browser(self) -> None:
        """If the public config cannot be read, step 2 offers the browser, as before."""
        self.app.config_error = requests.ConnectionError("offline")
        self.continue_with("https://moodle.example.test")
        self.assertFalse(self.screen.browser_part.isHidden())
        self.assertTrue(self.screen.password_part.isHidden())

    def test_manual_paste_needs_an_attempt_and_is_cleared(self) -> None:
        """Pasting before opening the browser asks for it first; the field is emptied."""
        self.continue_with("https://moodle.example.test/2026-27")
        self.screen.paste.setText(REDIRECT)
        self.screen.paste_button.click()
        self.assertEqual(self.screen.paste.text(), "")
        self.assertEqual(self.screen.status.text(), text("login_need_browser_first"))
        self.assertEqual(self.app.redirects, [])

    def test_change_goes_back_to_step1(self) -> None:
        """'Change' shows step 1 again with the address that was used."""
        self.continue_with("https://moodle.example.test/2026-27")
        self.screen._change()
        self.assertFalse(self.screen.step1.isHidden())
        self.assertTrue(self.screen.step2.isHidden())
        self.assertEqual(self.screen.address.text(), "https://moodle.example.test/2026-27")

    def test_waiting_unavailable_shows_the_manual_way(self) -> None:
        """If the socket cannot be opened, the manual paste appears."""
        self.continue_with("https://moodle.example.test/2026-27")
        with (
            mock.patch.object(login_screen, "HandoffServer", side_effect=OSError("busy")),
            mock.patch.object(login_screen.webbrowser, "open"),
        ):
            self.screen.browser_button.click()
        self.assertEqual(self.screen.status.text(), text("login_auto_unavailable"))
        self.assertFalse(self.screen.manual_part.isHidden())


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class MacLoginTests(unittest.TestCase):
    """On a Mac where Aulari does not open moodlemobile:// only the manual way exists."""

    def test_manual_way_and_copy_button(self) -> None:
        """No browser button; each copy starts a new attempt and copies its launch.php."""
        with tempfile.TemporaryDirectory() as folder:
            app = FakeLoginApp(Path(folder))
            app.set_site_url("https://moodle.example.test/2026-27")
            with mock.patch.object(login_screen.sys, "platform", "darwin"):
                screen = LoginScreen(app, Worker())
                screen._show_step2(False)
                self.assertTrue(screen.browser_button.isHidden())
                self.assertFalse(screen.manual_part.isHidden())
                screen._copy_button.click()
                screen._copy_button.click()
            copied = QApplication.clipboard().text()
            screen.deleteLater()
        self.assertEqual(app.attempts, 2)
        self.assertTrue(copied.endswith("launch.php?p=passport2"))
        self.assertEqual(screen.status.text(), text("login_copied"))


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class MacAutomaticLoginTests(unittest.TestCase):
    """macOS bundle that opens moodlemobile:// (faked): the URL arrives by itself (PR #9)."""

    def setUp(self) -> None:
        """Build the login screen as the macOS bundle; nothing reaches the system."""
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patches = [
            mock.patch.object(login_screen.sys, "platform", "darwin"),
            mock.patch.object(
                login_screen.mac_url_handler, "automatic_login_available", return_value=True
            ),
            mock.patch.object(login_screen.webbrowser, "open"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.app = FakeLoginApp(Path(self.folder.name))
        self.app.set_site_url("https://moodle.example.test/2026-27")
        self.screen = LoginScreen(self.app, Worker())
        self.screen._show_step2(False)

    def tearDown(self) -> None:
        """Stop waiting and delete the screen."""
        self.screen.stop_waiting()
        self.screen.deleteLater()

    def test_automatic_mode_shows_the_browser_button(self) -> None:
        """As on Windows, the browser button shows and the manual part starts hidden."""
        self.assertFalse(self.screen.browser_button.isHidden())
        self.assertTrue(self.screen.manual_part.isHidden())

    def test_url_after_open_browser_is_checked(self) -> None:
        """Opening the browser waits; the URL from macOS is checked and the timer stopped."""
        self.screen.browser_button.click()
        self.assertEqual(self.screen.status.text(), text("login_waiting"))
        self.assertTrue(self.screen._mac_timer.isActive())
        self.screen.receive_url(REDIRECT)
        self.assertFalse(self.screen._mac_timer.isActive())
        self.assertTrue(process_events_until(lambda: self.app.redirects))
        self.assertEqual(self.app.redirects, [(REDIRECT, "passport1")])

    def test_url_without_attempt_is_ignored(self) -> None:
        """A URL with no login attempt (stray link, app just started) is not checked."""
        self.screen.receive_url(REDIRECT)
        QApplication.processEvents()
        self.assertEqual(self.app.redirects, [])
        self.assertEqual(self.screen.status.text(), text("login_need_browser_first"))

    def test_waiting_times_out(self) -> None:
        """After the wait limit the screen says so."""
        self.screen.browser_button.click()
        self.screen._mac_timer.timeout.emit()
        self.assertEqual(self.screen.status.text(), text("login_timeout"))


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class LoginUrlReceiverTests(unittest.TestCase):
    """qt/url_receiver.py: only moodlemobile:// file open events are taken, unchanged."""

    def test_raw_redirect_is_kept_unchanged(self) -> None:
        """Qt passes an invalid QUrl as text; upper case and base64 signs survive."""
        raw = "moodlemobile://token=QWJj+/x=="
        self.assertEqual(login_url_of(QFileOpenEvent(raw)), raw)

    def test_other_events_are_left_alone(self) -> None:
        """A file, a web link or another event is not a login redirect."""
        self.assertEqual(login_url_of(QFileOpenEvent("/Users/student/notes.pdf")), "")
        self.assertEqual(login_url_of(QFileOpenEvent(QUrl("https://example.test"))), "")
        self.assertEqual(login_url_of(QEvent(QEvent.Type.Show)), "")

    def test_filter_emits_and_stops_the_event(self) -> None:
        """The redirect is emitted once and the event is marked as handled."""
        receiver = LoginUrlReceiver()
        received = []
        receiver.url_received.connect(received.append)
        handled = receiver.eventFilter(receiver, QFileOpenEvent(REDIRECT))
        other = receiver.eventFilter(receiver, QEvent(QEvent.Type.Show))
        self.assertTrue(handled)
        self.assertFalse(other)
        self.assertEqual(received, [REDIRECT])


@unittest.skipUnless(QT_AVAILABLE, "PySide6 is not installed")
class TutorialAndLogoTests(unittest.TestCase):
    """The tutorial dialog and the logo in the theme colours."""

    def test_address_bar_highlights_the_part_to_copy(self) -> None:
        """Only the part to copy gets the accent colour; text is escaped."""
        colors = theme.colors_for(dark=False)
        shown = address_bar_html("caronte.uab.cat", "/my/<x>", colors)
        self.assertIn("background-color: #1F3A8A;", shown)
        self.assertIn("&nbsp;caronte.uab.cat&nbsp;</span>", shown)
        self.assertTrue(shown.endswith("/my/&lt;x&gt;"))

    def test_dialog_has_the_steps_and_closes(self) -> None:
        """The dialog shows the three steps and 'Got it' accepts it."""
        dialog = TutorialDialog()
        shown = [label.text() for label in dialog.findChildren(login_screen.QLabel)]
        self.assertIn(text("tutorial_step1"), shown)
        self.assertIn(text("tutorial_step3"), shown)
        dialog.ok_button.click()
        self.assertEqual(dialog.result(), TutorialDialog.DialogCode.Accepted)
        dialog.deleteLater()

    def test_primary_button_colours(self) -> None:
        """The main button is filled with the accent; disabled keeps the style's colours."""
        colors = theme.colors_for(dark=False)
        base = QPalette()
        palette = primary_palette(base, colors)
        active = palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Button)
        disabled = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button)
        self.assertEqual(active.name().upper(), "#1F3A8A")
        self.assertEqual(
            disabled, base.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button)
        )

    def test_primary_button_follows_the_theme(self) -> None:
        """After a theme change the button takes the accent of the new scheme."""
        app = QApplication.instance()
        button = PrimaryButton("x")
        theme.apply_theme(app, "dark")
        QApplication.processEvents()
        expected = theme.colors_for(theme.is_dark(app))["accent"]
        shown = button.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Button)
        theme.apply_theme(app, "")
        QApplication.processEvents()
        button.deleteLater()
        self.assertEqual(shown.name().upper(), expected)

    def test_logo_colours(self) -> None:
        """The logo uses the folder and arrow colours of each scheme."""
        light = theme.colors_for(dark=False)
        dark = theme.colors_for(dark=True)
        self.assertIn('fill="#1F3A8A"', logo_svg(light["logo"], light["logo_arrow"]))
        self.assertIn('fill="#0B1A33"', logo_svg(dark["logo"], dark["logo_arrow"]))


if __name__ == "__main__":
    unittest.main()
