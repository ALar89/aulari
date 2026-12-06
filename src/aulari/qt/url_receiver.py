"""macOS: receive the moodlemobile:// login redirect that the system sends to the app.

Ported from pull request #9 by wilantr0 (there, Tk's ::tk::mac::LaunchURL).
macOS delivers the link as an Apple Event, and Qt turns it into a
QFileOpenEvent for the application. The redirect, moodlemobile://token=...,
is not a valid QUrl (its 'host' holds base64), so Qt passes it unchanged as
QFileOpenEvent.file(); url() is only a second chance. The text holds the
token: it is passed on and never logged here.
"""

from PySide6.QtCore import QEvent, QObject, Signal

from aulari.mac_url_handler import SCHEME

SCHEME_PREFIX = f"{SCHEME}:"


def login_url_of(event: QEvent) -> str:
    """Return the moodlemobile:// text of a file open event, or '' for any other event."""
    result = ""
    if event.type() == QEvent.Type.FileOpen:
        raw = event.file()
        if raw.casefold().startswith(SCHEME_PREFIX):
            result = raw
        elif event.url().scheme().casefold() == SCHEME:
            result = event.url().toString()
    return result


class LoginUrlReceiver(QObject):
    """Event filter of the QApplication that emits each login redirect it receives."""

    url_received = Signal(str)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt name
        """Emit url_received for a moodlemobile:// link; let every other event through."""
        url = login_url_of(event)
        handled = bool(url)
        if handled:
            self.url_received.emit(url)
        else:
            handled = super().eventFilter(watched, event)
        return handled
