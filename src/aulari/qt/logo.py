"""The Aulari logo (a folder with a download arrow), drawn in the theme colours.

The shapes are the ones of the design (design.md section 15.3): blue
folder and white arrow in the light scheme, light blue folder and dark arrow
in the dark scheme. The logo is drawn again on every paint, so it follows a
theme change at once.
"""

from PySide6.QtCore import QByteArray, QSize
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

from aulari.qt import theme

# SVG paths on a 24 x 24 grid.
FOLDER_PATH = (
    "M3 5.5A2.5 2.5 0 0 1 5.5 3H10a2 2 0 0 1 2 2v1h6.5A2.5 2.5 0 0 1 21 8.5v10"
    "a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 18.5z"
)
ARROW_PATH = "M11 9h2v4h2.5L12 17l-3.5-4H11z"


def logo_svg(folder_color: str, arrow_color: str) -> str:
    """Return the SVG text of the logo in the given colours ('#RRGGBB')."""
    result = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<path fill="{folder_color}" d="{FOLDER_PATH}"/>'
        f'<path fill="{arrow_color}" d="{ARROW_PATH}"/>'
        "</svg>"
    )
    return result


class LogoWidget(QWidget):
    """A square logo of a fixed size, in the colours of the current scheme."""

    def __init__(self, side: int, parent: QWidget | None = None) -> None:
        """Create the widget, side pixels wide and high."""
        super().__init__(parent)
        self.setFixedSize(QSize(side, side))

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt method name
        """Draw the logo in the colours of the scheme in use right now."""
        colors = theme.colors_for(theme.is_dark(QApplication.instance()))
        svg = logo_svg(colors["logo"], colors["logo_arrow"])
        renderer = QSvgRenderer(QByteArray(svg.encode("ascii")))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, self.rect())
        painter.end()
