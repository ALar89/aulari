"""Dialogs of the main window (design.md section 15.6, Phase 6.4).

The sync summary (RF10), the log out confirmation (RF2) and the warning
that the app must be moved before automatic sync (macOS). The first
connection dialog of D13 is OrganizeCoursesDialog, in organize_dialog.py.
"""

from dataclasses import dataclass, field

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from aulari.app import SiteSyncResult, SyncResult
from aulari.messages import error_message
from aulari.qt.pages.base import bold_label
from aulari.qt.primary_button import DangerButton
from aulari.scheduler import AppLocationError
from aulari.summary import summary_text, sync_all_text
from aulari.texts import text

DIALOG_WIDTH = 620
DIALOG_HEIGHT = 520
DETAILS_LINES = 7

# What the user asked for when closing the summary.
SHOW_NOTHING = ""
SHOW_FOLDER = "folder"
SHOW_NEWS = "news"


@dataclass
class SyncTotals:
    """Totals of one sync, or of every academic year of 'sync all'."""

    new: int = 0
    new_versions: int = 0
    errors: int = 0
    changes: list[str] = field(default_factory=list)  # one line per changed file


def add_result(totals: SyncTotals, result: SyncResult) -> None:
    """Add the counts and the changed files of one sync to totals."""
    summary = result.summary
    totals.new = totals.new + summary.new
    totals.new_versions = totals.new_versions + summary.new_versions
    totals.errors = totals.errors + len(summary.errors)
    for change in summary.changes:
        line = change.relative_path
        if change.is_new_version:
            line = f"{line} {text('change_new_version_tag')}"
        totals.changes.append(line)


def sync_totals(outcome: SyncResult | list[SiteSyncResult]) -> SyncTotals:
    """Return the totals of a sync or of 'sync all' (a failed year counts as one error)."""
    result = SyncTotals()
    if isinstance(outcome, SyncResult):
        add_result(result, outcome)
    else:
        for item in outcome:
            if item.result is not None:
                add_result(result, item.result)
            elif item.error is not None:
                result.errors = result.errors + 1
    return result


def details_text(outcome: SyncResult | list[SiteSyncResult]) -> str:
    """Return the full text of the summary (the same as the Tkinter window)."""
    if isinstance(outcome, SyncResult):
        result = summary_text(outcome)
    else:
        result = sync_all_text(outcome)
    return result


class SyncSummaryDialog(QDialog):
    """What a sync brought: counts, the list of new files and the details."""

    def __init__(
        self, outcome: SyncResult | list[SiteSyncResult], parent: QWidget | None = None
    ) -> None:
        """Create the counts, the lists and the three buttons."""
        super().__init__(parent)
        self.setWindowTitle(text("summary_title"))
        self.resize(DIALOG_WIDTH, DIALOG_HEIGHT)
        self.requested = SHOW_NOTHING
        totals = sync_totals(outcome)
        self.counts = bold_label(
            text(
                "summary_counts",
                new=totals.new,
                versions=totals.new_versions,
                errors=totals.errors,
            )
        )
        self.changes = QListWidget()
        self.changes.addItems(totals.changes)
        self.no_changes = QLabel(text("summary_no_changes"))
        self.changes.setVisible(bool(totals.changes))
        self.no_changes.setVisible(not totals.changes)
        self.details = QPlainTextEdit(details_text(outcome))
        self.details.setReadOnly(True)
        line_height = self.details.fontMetrics().lineSpacing()
        self.details.setMaximumHeight(line_height * DETAILS_LINES)
        buttons = QDialogButtonBox()
        self.folder_button = QPushButton(text("open_folder"))
        self.folder_button.clicked.connect(self._show_folder)
        self.news_button = QPushButton(text("summary_view_news"))
        self.news_button.clicked.connect(self._show_news)
        for button in (self.folder_button, self.news_button):
            button.setAutoDefault(False)  # Enter closes the dialog
        close = QPushButton(text("close_button"))
        close.setDefault(True)
        close.clicked.connect(self.reject)
        buttons.addButton(self.folder_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(self.news_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(close, QDialogButtonBox.ButtonRole.RejectRole)
        layout = QVBoxLayout(self)
        layout.addWidget(self.counts)
        layout.addWidget(QLabel(text("summary_changes")))
        layout.addWidget(self.changes, stretch=1)
        layout.addWidget(self.no_changes)
        layout.addWidget(QLabel(text("summary_details")))
        layout.addWidget(self.details)
        layout.addWidget(buttons)
        close.setFocus()

    def _show_folder(self) -> None:
        """Close, asking the window to open the destination folder."""
        self.requested = SHOW_FOLDER
        self.accept()

    def _show_news(self) -> None:
        """Close, asking the window to show the News page."""
        self.requested = SHOW_NEWS
        self.accept()


def logout_box(site: str, parent: QWidget | None = None) -> tuple[QMessageBox, QPushButton]:
    """Return the log out confirmation (RF2) and its 'Log out' button.

    'Cancel' is the default button; 'Log out' is drawn in the danger colour.
    """
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(text("app_title"))
    box.setText(text("logout_confirm", site=site))
    logout = DangerButton(text("logout_button"))
    box.addButton(logout, QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    cancel.setText(text("cancel_button"))
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    result = (box, logout)
    return result


def confirm_logout(site: str, parent: QWidget | None = None) -> bool:
    """Ask whether to log out of a campus; return True if the user confirms."""
    box, logout = logout_box(site, parent)
    box.exec()
    result = box.clickedButton() is logout
    return result


def warn_app_location(error: Exception, parent: QWidget | None = None) -> None:
    """macOS: say in a dialog that Aulari must be moved to Applications.

    A status line is easy to miss, and nothing works until the user moves
    the app. Other errors are left to the status line (pull request #10).
    """
    if isinstance(error, AppLocationError):
        QMessageBox.warning(parent, text("app_title"), error_message(error))
