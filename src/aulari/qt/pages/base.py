"""A page with the common header: title, summary line and the page actions.

Pages not connected to the core yet are PendingPage (design.md section 13, Phase 6).
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from aulari.texts import text

MARGIN = 24
CELL_PADDING = 16  # pixels added to the measured width of a table column
TITLE_POINT_SIZE_STEP = 6  # the title is this many points larger than normal text


def bold_label(content: str) -> QLabel:
    """Return a label in bold."""
    result = QLabel(content)
    font = QFont(result.font())
    font.setBold(True)
    result.setFont(font)
    return result


def note_label(content: str = "") -> QLabel:
    """Return a wrapped label in the dimmed text colour, for secondary notes."""
    result = QLabel(content)
    result.setWordWrap(True)
    result.setEnabled(False)
    return result


def card(title: str) -> tuple[QFrame, QVBoxLayout]:
    """Return a framed panel with a bold title, and the layout to add its content to."""
    frame = QFrame()
    frame.setFrameShape(QFrame.Shape.StyledPanel)
    layout = QVBoxLayout(frame)
    if title:
        layout.addWidget(bold_label(title))
    result = (frame, layout)
    return result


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
        self.summary = note_label()
        self.summary.setVisible(False)  # shown once the page has a summary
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

    def set_summary(self, content: str) -> None:
        """Show the summary line under the title (hidden when empty)."""
        self.summary.setText(content)
        self.summary.setVisible(bool(content))


class PendingPage(Page):
    """A page whose content comes in a later subphase: only the header and a note."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        """Create the header and a centred 'under construction' note."""
        super().__init__(title, parent)
        note = QLabel(text("page_pending"))
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setEnabled(False)  # drawn in the style's dimmed text colour
        self.body.addWidget(note, stretch=1)


def read_only_table(headers: list[str]) -> QTableWidget:
    """Return an empty table that cannot be edited and selects whole rows."""
    result = QTableWidget(0, len(headers))
    result.setHorizontalHeaderLabels(headers)
    result.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    result.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    result.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    result.verticalHeader().setVisible(False)
    result.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
    return result


def fit_columns(table: QTableWidget) -> None:
    """Size the columns to their contents; the first one takes the free width.

    The measured width leaves no room for the cell padding of some styles
    (windows11), so CELL_PADDING is added to keep the text from being cut.
    """
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    for column in range(1, table.columnCount()):
        table.resizeColumnToContents(column)
        table.setColumnWidth(column, table.columnWidth(column) + CELL_PADDING)
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
