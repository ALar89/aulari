"""Dialog 'Subjects and other spaces' (D13, design.md section 15).

One row per course with two exclusive buttons, 'Subject' and 'Other space',
starting from the proposal of the core (or the user's earlier choice). It
only returns the choice; the caller stores it. Settings opens it, and the
main window the first time the courses of a campus arrive.
"""

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from aulari import organizer
from aulari.app import CourseChoice
from aulari.qt.pages.base import note_label
from aulari.qt.primary_button import ChoiceButton
from aulari.texts import text

DIALOG_WIDTH = 640
DIALOG_HEIGHT = 520


class OrganizeCoursesDialog(QDialog):
    """Lets the user say which courses are subjects and which are other spaces."""

    def __init__(
        self,
        choices: list[CourseChoice],
        accept_key: str = "organize_save",
        reject_key: str = "cancel_button",
        title_key: str = "organize_title",
        parent: QWidget | None = None,
    ) -> None:
        """Create one row per course and the two buttons of the dialog."""
        super().__init__(parent)
        self.setWindowTitle(text(title_key))
        self.resize(DIALOG_WIDTH, DIALOG_HEIGHT)
        self._choices = list(choices)
        self.other_buttons: dict[int, ChoiceButton] = {}
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setColumnStretch(0, 1)
        for row, choice in enumerate(self._choices):
            self._add_row(grid, row, choice)
        grid.setRowStretch(len(self._choices), 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(grid_widget)
        self.count = QLabel()
        buttons = QDialogButtonBox()
        self.save_button = QPushButton(text(accept_key))
        self.save_button.setDefault(True)
        buttons.addButton(self.save_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QPushButton(text(reject_key)), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(note_label(text("organize_intro")))
        layout.addWidget(scroll, stretch=1)
        layout.addWidget(self.count)
        layout.addWidget(buttons)
        self._update_count()

    def _add_row(self, grid: QGridLayout, row: int, choice: CourseChoice) -> None:
        """Add the name, the code and the two buttons of one course."""
        name = QLabel(organizer.name_without_code(choice.fullname))
        name.setWordWrap(True)
        code = QLabel(choice.code)
        code.setEnabled(False)  # secondary text colour
        subject = ChoiceButton(text("organize_subject"))
        other = ChoiceButton(text("organize_other"))
        group = QButtonGroup(self)
        group.addButton(subject)
        group.addButton(other)
        other.setChecked(choice.other_space)
        subject.setChecked(not choice.other_space)
        other.toggled.connect(self._update_count)
        self.other_buttons[choice.course_id] = other
        grid.addWidget(name, row, 0)
        grid.addWidget(code, row, 1)
        grid.addWidget(subject, row, 2)
        grid.addWidget(other, row, 3)

    def _update_count(self) -> None:
        """Show how many courses are in each group."""
        others = self.other_spaces()
        subjects = len(self._choices) - len(others)
        self.count.setText(text("organize_count", subjects=subjects, others=len(others)))

    def other_spaces(self) -> list[int]:
        """Return the ids of the courses marked as other spaces."""
        result = [
            course_id for course_id, button in self.other_buttons.items() if button.isChecked()
        ]
        return result

    def subjects(self) -> list[int]:
        """Return the ids of the courses marked as subjects."""
        result = [
            course_id for course_id, button in self.other_buttons.items() if not button.isChecked()
        ]
        return result
