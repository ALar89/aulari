"""The main button of a screen, filled with the accent colour (design.md section 15.3).

The native styles draw a normal button in their own colours; this one only
changes the button colour and its text, so the shape stays native. The
disabled look is left to the style, so a busy screen still looks disabled.
There is one main button per screen at most.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from aulari.qt import theme

# Groups that get the accent; Disabled keeps the style's own colours.
ACCENT_GROUPS = (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive)


def primary_palette(base: QPalette, colors: dict[str, str], fill: str = "accent") -> QPalette:
    """Return base with the button in colors[fill] and its text in colors['on_' + fill]."""
    result = QPalette(base)
    for group in ACCENT_GROUPS:
        result.setColor(group, QPalette.ColorRole.Button, QColor(colors[fill]))
        result.setColor(group, QPalette.ColorRole.ButtonText, QColor(colors["on_" + fill]))
    return result


class PrimaryButton(QPushButton):
    """A push button in the accent colour, which follows theme changes."""

    FILL = "accent"

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        """Create the button in the colours of the current scheme."""
        super().__init__(label, parent)
        self._apply_colors()
        theme.on_scheme_change(self._scheme_changed)

    def _apply_colors(self) -> None:
        """Set the colours of the scheme in use now."""
        app = QApplication.instance()
        colors = theme.colors_for(theme.is_dark(app))
        self.setPalette(primary_palette(app.palette(), colors, self.FILL))

    def _scheme_changed(self, _scheme: Qt.ColorScheme) -> None:
        """Take the accent colours of the new scheme."""
        self._apply_colors()


class DangerButton(PrimaryButton):
    """The button that confirms 'Log out', in the danger colour (design.md 15.3)."""

    FILL = "danger"


class ChoiceButton(QPushButton):
    """A checkable button of a group: the chosen one is filled like a PrimaryButton.

    Fusion draws a checked button only a little darker, hard to tell apart.
    """

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        """Create the button; its colours follow its checked state.

        It is never a dialog's default button: in a dialog the button with
        the focus would become it, and macOS paints the default button blue
        whether it is checked or not.
        """
        super().__init__(label, parent)
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.toggled.connect(self._apply_colors)
        theme.on_scheme_change(self._scheme_changed)

    def _apply_colors(self) -> None:
        """Accent colours when checked; otherwise the application palette."""
        app = QApplication.instance()
        if self.isChecked():
            self.setPalette(primary_palette(app.palette(), theme.colors_for(theme.is_dark(app))))
        else:
            self.setPalette(QPalette())  # an empty palette: inherit again

    def _scheme_changed(self, _scheme: Qt.ColorScheme) -> None:
        """Take the accent colours of the new scheme."""
        self._apply_colors()
