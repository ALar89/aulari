"""Small notice shown after a background sync with news (decision D7), in Qt.

It appears in the bottom-right corner of the screen, stays on top, offers
to open Aulari and closes by itself after a while. It is only shown when
there are new files or announcements, or a session has expired.
"""

import subprocess
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from aulari.qt.primary_button import PrimaryButton
from aulari.texts import text

WIDTH = 360
MARGIN = 20
CLOSE_AFTER_MS = 30_000


def open_app(command: list[str]) -> None:
    """Start the full Aulari window as a separate process."""
    subprocess.Popen(command)  # noqa: S603 - our own program, fixed arguments


class NoticeWindow(QWidget):
    """A small always-on-top window with a message and two buttons."""

    def __init__(
        self,
        message: str,
        app_command: list[str],
        launcher: Callable[[list[str]], None] = open_app,
    ) -> None:
        """Create the message and the buttons, and schedule the automatic close."""
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(text("app_title"))
        self.setFixedWidth(WIDTH)
        self._app_command = app_command
        self._launcher = launcher
        self.label = QLabel(message)
        self.label.setWordWrap(True)
        self.open_button = PrimaryButton(text("notice_open_app"))
        self.open_button.clicked.connect(self._open)
        close = QPushButton(text("close_button"))
        close.clicked.connect(self.close)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.open_button)
        buttons.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addLayout(buttons)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.close)
        self.timer.start(CLOSE_AFTER_MS)

    def show_in_corner(self) -> None:
        """Show the notice in the bottom-right corner of the available screen area."""
        self.adjustSize()
        area = QApplication.primaryScreen().availableGeometry()
        x = area.right() - self.width() - MARGIN
        y = area.bottom() - self.height() - MARGIN
        self.move(x, y)
        self.show()

    def _open(self) -> None:
        """Open the full app and close the notice."""
        self._launcher(self._app_command)
        self.close()
