"""Tutorial: where to find the campus address (design.md section 15.4).

Three steps and two drawn address bars, with the part to copy highlighted.
No screenshots of a real campus (personal data and the UAB brand).
"""

import html

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from aulari import organizer
from aulari.config import default_site_url
from aulari.qt import theme
from aulari.qt.primary_button import PrimaryButton
from aulari.texts import text

DIALOG_WIDTH = 580
NUMBER_WIDTH = 24
TITLE_POINT_SIZE_STEP = 4
EXAMPLE_HOST = "e-aules.uab.cat"
EXAMPLE_WITHOUT_YEAR = "caronte.uab.cat"
EXAMPLE_REST = "/my/"


def address_bar_html(part_to_copy: str, rest: str, colors: dict[str, str]) -> str:
    """Return rich text for an address: the part to copy highlighted, the rest plain."""
    result = (
        f'<span style="background-color: {colors["accent"]}; color: {colors["on_accent"]};'
        f' font-weight: 600;">&nbsp;{html.escape(part_to_copy)}&nbsp;</span>'
        f"{html.escape(rest)}"
    )
    return result


def wrapped_label(content: str) -> QLabel:
    """Return a label that wraps its text."""
    result = QLabel(content)
    result.setWordWrap(True)
    return result


class TutorialDialog(QDialog):
    """Modal dialog that explains which part of the browser address to copy."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Create the title, the three steps and the 'Got it' button."""
        super().__init__(parent)
        self.setWindowTitle(text("tutorial_title"))
        self.setFixedWidth(DIALOG_WIDTH)
        colors = theme.colors_for(theme.is_dark(QApplication.instance()))
        year = organizer.site_label(default_site_url())

        title = QLabel(text("tutorial_title"))
        font = QFont(title.font())
        font.setPointSize(font.pointSize() + TITLE_POINT_SIZE_STEP)
        font.setBold(True)
        title.setFont(font)

        examples = QVBoxLayout()
        examples.addWidget(self._address_bar(f"{EXAMPLE_HOST}/{year}", colors))
        examples.addWidget(wrapped_label(text("tutorial_with_year")))
        examples.addWidget(self._address_bar(EXAMPLE_WITHOUT_YEAR, colors))
        examples.addWidget(wrapped_label(text("tutorial_without_year")))
        step2 = QVBoxLayout()
        step2.addWidget(wrapped_label(text("tutorial_step2")))
        step2.addLayout(examples)

        steps = QGridLayout()
        steps.addWidget(self._number(1), 0, 0, Qt.AlignmentFlag.AlignTop)
        steps.addWidget(wrapped_label(text("tutorial_step1")), 0, 1)
        steps.addWidget(self._number(2), 1, 0, Qt.AlignmentFlag.AlignTop)
        steps.addLayout(step2, 1, 1)
        steps.addWidget(self._number(3), 2, 0, Qt.AlignmentFlag.AlignTop)
        steps.addWidget(wrapped_label(text("tutorial_step3")), 2, 1)
        steps.setColumnStretch(1, 1)

        self.ok_button = PrimaryButton(text("tutorial_ok"))
        self.ok_button.setDefault(True)
        self.ok_button.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.ok_button)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(wrapped_label(text("tutorial_intro")))
        layout.addLayout(steps)
        layout.addStretch(1)  # extra height goes below the steps, not between them
        layout.addLayout(buttons)

    def _number(self, value: int) -> QLabel:
        """Return the bold number of a step."""
        result = QLabel(str(value))
        result.setFixedWidth(NUMBER_WIDTH)
        result.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        font = QFont(result.font())
        font.setBold(True)
        result.setFont(font)
        return result

    def _address_bar(self, part_to_copy: str, colors: dict[str, str]) -> QFrame:
        """Return a drawn browser address bar with the part to copy highlighted."""
        result = QFrame()
        result.setFrameShape(QFrame.Shape.StyledPanel)
        label = QLabel(address_bar_html(part_to_copy, EXAMPLE_REST, colors))
        label.setTextFormat(Qt.TextFormat.RichText)
        layout = QVBoxLayout(result)
        layout.addWidget(label)
        return result
