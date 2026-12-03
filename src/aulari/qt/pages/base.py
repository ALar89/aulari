"""A page with the common header: title, summary line and the page actions.

Phase 6.1 only has empty pages; Phase 6.3 connects each one to the core.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from aulari.texts import text

MARGIN = 24
TITLE_POINT_SIZE_STEP = 6  # the title is this many points larger than normal text


class Page(QWidget):
    """A page of the main window. Subclasses add their content to self.body."""

    # Text for the status bar of the window (the page itself has none).
    status_message = Signal(str)

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        """Create the header (title, summary, actions) and an empty body."""
        super().__init__(parent)
        self.title = QLabel(title)
        font = QFont(self.title.font())
        font.setPointSize(font.pointSize() + TITLE_POINT_SIZE_STEP)
        font.setBold(True)
        self.title.setFont(font)
        self.summary = QLabel()
        self.summary.setVisible(False)  # shown when a page has a summary (Phase 6.3)
        self.actions = QHBoxLayout()
        self.body = QVBoxLayout()

        heading = QVBoxLayout()
        heading.addWidget(self.title)
        heading.addWidget(self.summary)
        header = QHBoxLayout()
        header.addLayout(heading, stretch=1)
        header.addLayout(self.actions)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.addLayout(header)
        layout.addLayout(self.body, stretch=1)


class PendingPage(Page):
    """A page whose content comes in a later subphase: only the header and a note."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        """Create the header and a centred 'under construction' note."""
        super().__init__(title, parent)
        note = QLabel(text("page_pending"))
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setEnabled(False)  # drawn in the style's dimmed text colour
        self.body.addWidget(note, stretch=1)
