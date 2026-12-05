"""The main button of a screen, filled with the accent colour (design.md section 15.3).

The native styles draw a normal button in their own colours; this one only
changes the button colour and its text, so the shape stays native. The
disabled look is left to the style, so a busy screen still looks disabled.
There is one main button per screen at most.
"""

from PySide6.QtCore import QEvent
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from aulari.qt import theme

# Groups that get the accent; Disabled keeps the style's own colours.
ACCENT_GROUPS = (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive)


def primary_palette(base: QPalette, colors: dict[str, str]) -> QPalette:
    """Return base with the button and its text in the accent colours."""
    result = QPalette(base)
    for group in ACCENT_GROUPS:
        result.setColor(group, QPalette.ColorRole.Button, QColor(colors["accent"]))
        result.setColor(group, QPalette.ColorRole.ButtonText, QColor(colors["on_accent"]))
    return result


class PrimaryButton(QPushButton):
    """A push button in the accent colour, which follows theme changes."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        """Create the button in the colours of the current scheme."""
        super().__init__(label, parent)
        self._apply_colors()

    def _apply_colors(self) -> None:
        """Set the accent colours of the scheme in use now."""
        app = QApplication.instance()
        colors = theme.colors_for(theme.is_dark(app))
        self.setPalette(primary_palette(app.palette(), colors))

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt method name
        """Take the new accent colours when the application palette changes."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            self._apply_colors()


class ChoiceButton(QPushButton):
    """A checkable button of a group: the chosen one is filled like a PrimaryButton.

    Fusion draws a checked button only a little darker, hard to tell apart.
    """

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        """Create the button; its colours follow its checked state."""
        super().__init__(label, parent)
        self.setCheckable(True)
        self.toggled.connect(self._apply_colors)

    def _apply_colors(self) -> None:
        """Accent colours when checked; otherwise the application palette."""
        app = QApplication.instance()
        if self.isChecked():
            self.setPalette(primary_palette(app.palette(), theme.colors_for(theme.is_dark(app))))
        else:
            self.setPalette(QPalette())  # an empty palette: inherit again

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt method name
        """Take the new accent colours when the application palette changes."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            self._apply_colors()
