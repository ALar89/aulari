"""A small rounded label in the gold colour, for what is new (design.md section 15.3).

Gold is only for 'New' and 'Due soon', never for actions. A style sheet is
fine here: a label has no native look to keep. The colours follow theme
changes.
"""

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from aulari.qt import theme


def badge_style(colors: dict[str, str]) -> str:
    """Return the style sheet of a gold badge."""
    result = (
        f"background-color: {colors['gold']}; color: {colors['on_gold']};"
        " border-radius: 8px; padding: 1px 7px; font-weight: 600;"
    )
    return result


class GoldBadge(QLabel):
    """A label drawn as a gold pill, which follows theme changes."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        """Create the badge in the colours of the current scheme."""
        super().__init__(label, parent)
        self._apply_colors()

    def _apply_colors(self) -> None:
        """Set the gold colours of the scheme in use now."""
        dark = theme.is_dark(QApplication.instance())
        self.setStyleSheet(badge_style(theme.colors_for(dark)))

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt method name
        """Take the new colours when the application palette changes."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            self._apply_colors()
