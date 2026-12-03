"""Blue and gold palette and the System / Light / Dark theme (design.md section 15.3).

Qt draws every widget with the native style of the system; Aulari only
changes the accent colours. The light or dark scheme comes from the system
unless the user picks one in Settings, and 'System' follows changes live.
"""

import functools

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette

# Colours of each scheme. 'on_x' is the text drawn on top of colour 'x'.
LIGHT_COLORS = {
    "accent": "#1F3A8A",
    "on_accent": "#FFFFFF",
    "gold": "#C9A227",
    "on_gold": "#3A2C00",
    "danger": "#B42318",
    "on_danger": "#FFFFFF",
    "logo": "#1F3A8A",
}
DARK_COLORS = {
    "accent": "#8AB4F8",
    "on_accent": "#0B1A33",
    "gold": "#E2C25A",
    "on_gold": "#3A2C00",
    "danger": "#F97066",
    "on_danger": "#2B0A07",
    "logo": "#8AB4F8",
}
# Setting value (config.THEMES) -> colour scheme asked from Qt; Unknown = follow the system.
SCHEMES = {
    "": Qt.ColorScheme.Unknown,
    "light": Qt.ColorScheme.Light,
    "dark": Qt.ColorScheme.Dark,
}


def colors_for(dark: bool) -> dict[str, str]:
    """Return the colours of the dark or the light scheme."""
    result = DARK_COLORS if dark else LIGHT_COLORS
    return result


def scheme_for(theme: str) -> Qt.ColorScheme:
    """Return the Qt colour scheme for a theme setting; unknown values follow the system."""
    result = SCHEMES.get(theme, Qt.ColorScheme.Unknown)
    return result


def accent_palette(colors: dict[str, str]) -> QPalette:
    """Return a palette that sets only the accent roles; the style keeps the rest.

    A new QPalette has no role set, so the application palette takes these
    roles from it and every other one from the system.
    """
    result = QPalette()
    accent = QColor(colors["accent"])
    on_accent = QColor(colors["on_accent"])
    result.setColor(QPalette.ColorRole.Accent, accent)
    result.setColor(QPalette.ColorRole.Highlight, accent)
    result.setColor(QPalette.ColorRole.HighlightedText, on_accent)
    result.setColor(QPalette.ColorRole.Link, accent)
    return result


def is_dark(app: QGuiApplication) -> bool:
    """Return True if the application is drawn in the dark scheme right now."""
    result = app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    return result


def apply_accent(app: QGuiApplication) -> None:
    """Give the application the accent colours of its current scheme."""
    app.setPalette(accent_palette(colors_for(is_dark(app))))


def _scheme_changed(app: QGuiApplication, _scheme: Qt.ColorScheme) -> None:
    """The scheme changed (system switch or user choice): update the accent colours."""
    apply_accent(app)


def follow_scheme_changes(app: QGuiApplication) -> None:
    """Update the accent colours every time the colour scheme changes. Call it once."""
    app.styleHints().colorSchemeChanged.connect(functools.partial(_scheme_changed, app))


def apply_theme(app: QGuiApplication, theme: str) -> None:
    """Ask Qt for the scheme of a theme setting and set the matching accent colours."""
    app.styleHints().setColorScheme(scheme_for(theme))
    apply_accent(app)
