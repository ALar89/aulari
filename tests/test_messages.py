"""Tests for error_message() (messages.py) and the app data folder (paths.py)."""

import os
import unittest
from pathlib import Path
from unittest import mock

import keyring.errors
import requests

from aulari.app import AppError
from aulari.messages import error_message
from aulari.moodle_client import InvalidTokenError, MoodleError
from aulari.paths import default_app_dir
from aulari.sync import NotOwnerError, SyncLockedError
from aulari.texts import text

TOKEN = "0123456789abcdef0123456789abcdef"


class ErrorMessageTests(unittest.TestCase):
    """Tests for error_message()."""

    def test_known_errors(self) -> None:
        """Each kind of error gets its own text."""
        cases = [
            (AppError("error_no_destination"), text("error_no_destination")),
            (InvalidTokenError("invalidtoken", "x"), text("error_invalid_token")),
            (NotOwnerError("PC-CASA"), text("error_not_owner", host="PC-CASA")),
            (SyncLockedError("locked"), text("error_locked_short")),
            (keyring.errors.KeyringError("x"), text("error_keyring")),
            (ValueError("Signature mismatch"), text("login_invalid_redirect")),
            (MoodleError("invalidlogin", "Invalid login"), text("login_password_wrong")),
            (RuntimeError("bug"), text("error_unexpected")),
        ]
        for error, expected in cases:
            self.assertEqual(error_message(error), expected, type(error).__name__)

    def test_network_error_shows_only_its_type(self) -> None:
        """Network errors show the error type, never the URL inside the message."""
        error = requests.ConnectionError(f"https://x.test/a?token={TOKEN}")
        message = error_message(error)
        self.assertIn("ConnectionError", message)
        self.assertNotIn(TOKEN, message)

    def test_moodle_error_is_redacted(self) -> None:
        """A Moodle error text goes through the redaction filter."""
        message = error_message(MoodleError("x", f"bad wstoken={TOKEN}"))
        self.assertNotIn(TOKEN, message)


class AppDirTests(unittest.TestCase):
    """Tests for default_app_dir() on each system (sys.platform is faked)."""

    def test_macos_uses_application_support(self) -> None:
        """macOS keeps the data in ~/Library/Application Support, even with LOCALAPPDATA."""
        expected = Path.home() / "Library" / "Application Support" / "aulari"
        with (
            mock.patch("sys.platform", "darwin"),
            mock.patch.dict(os.environ, {"LOCALAPPDATA": "/elsewhere"}),
        ):
            self.assertEqual(default_app_dir(), expected)

    def test_windows_uses_localappdata(self) -> None:
        """Windows keeps the data in %LOCALAPPDATA%\\aulari, as before."""
        base = Path("C:/Users/student/AppData/Local")
        with (
            mock.patch("sys.platform", "win32"),
            mock.patch.dict(os.environ, {"LOCALAPPDATA": str(base)}),
        ):
            self.assertEqual(default_app_dir(), base / "aulari")

    def test_other_systems_use_hidden_home_folder(self) -> None:
        """Without LOCALAPPDATA (FreeBSD, for example) the data goes to ~/.aulari.

        Linux uses ~/.local/share/aulari (test_linux.py).
        """
        with mock.patch("sys.platform", "freebsd14"), mock.patch.dict(os.environ, clear=False):
            os.environ.pop("LOCALAPPDATA", None)
            self.assertEqual(default_app_dir(), Path.home() / ".aulari")


if __name__ == "__main__":
    unittest.main()
