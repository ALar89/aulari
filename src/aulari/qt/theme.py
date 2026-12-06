"""Blue and gold palette and the System / Light / Dark theme (design.md section 15.3).

Qt draws every widget with the native style of the system; Aulari only
changes the accent colours. The light or dark scheme comes from the system
unless the user picks one in Settings, and 'System' follows changes live.

On Windows the title bar is drawn by the system, not by Qt. Qt 6.12.1 makes
it light when the scheme turns light but never dark again: its ThemeChange
event, handled after the change, clears the dark title bar (checked on
2026-12-03 with DwmGetWindowAttribute). So Aulari sets it itself, after
Qt has handled the change.
"""

import ctypes
import functools
import logging
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPalette

# Colours of each scheme. 'on_x' is the text drawn on top of colour 'x'.
LIGHT_COLORS = {
    "accent": "#1F3A8A",
    "on_accent": "#FFFFFF",
    "gold": "#C9A227",
    "on_gold": "#3A2C00",
    "danger": "#B42318",
    "on_danger": "#FFFFFF",
    # Calendar: a submission or quiz done (light green) or missed (light red).
    "done": "#D1FADF",
    "on_done": "#05603A",
    "late": "#FEE4E2",
    "on_late": "#912018",
    "logo": "#1F3A8A",
    "logo_arrow": "#FFFFFF",
}
DARK_COLORS = {
    "accent": "#8AB4F8",
    "on_accent": "#0B1A33",
    "gold": "#E2C25A",
    "on_gold": "#3A2C00",
    "danger": "#F97066",
    "on_danger": "#2B0A07",
    "done": "#1D4D36",
    "on_done": "#D1FADF",
    "late": "#5C1D16",
    "on_late": "#FEE4E2",
    "logo": "#8AB4F8",
    "logo_arrow": "#0B1A33",
}
# DwmSetWindowAttribute attribute for a dark title bar (Windows 10 20H1 and later).
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
S_OK = 0

logger = logging.getLogger(__name__)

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


def set_dwm_dark_mode(window_id: int, dark: bool) -> int:
    """Windows only: ask the system for a dark or light title bar; return the HRESULT."""
    value = ctypes.c_int(1 if dark else 0)
    result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(window_id),
        DWMWA_USE_IMMERSIVE_DARK_MODE,
        ctypes.byref(value),
        ctypes.sizeof(value),
    )
    return result


def set_title_bars(app: QGuiApplication, dark: bool) -> None:
    """Windows: draw the title bar of every visible window dark or light now."""
    windows = [window for window in app.topLevelWindows() if window.isVisible()]
    for window in windows:
        error = set_dwm_dark_mode(int(window.winId()), dark)
        if error != S_OK:
            logger.warning("Could not change the title bar colour (HRESULT %s)", error)


def update_title_bars(app: QGuiApplication, dark: bool) -> None:
    """Windows: set the title bars once Qt has handled the pending scheme change.

    A zero timer runs after the events already queued, so it runs after the
    ThemeChange event that would clear the dark title bar.
    """
    if sys.platform == "win32":
        QTimer.singleShot(0, functools.partial(set_title_bars, app, dark))


def apply_accent(app: QGuiApplication) -> None:
    """Give the application the accent colours (and title bars) of its current scheme."""
    dark = is_dark(app)
    app.setPalette(accent_palette(colors_for(dark)))
    update_title_bars(app, dark)


def _scheme_changed(app: QGuiApplication, _scheme: Qt.ColorScheme) -> None:
    """The scheme changed (system switch or user choice): update the accent colours."""
    apply_accent(app)


def follow_scheme_changes(app: QGuiApplication) -> None:
    """Update the accent colours every time the colour scheme changes. Call it once."""
    app.styleHints().colorSchemeChanged.connect(functools.partial(_scheme_changed, app))


def on_scheme_change(slot: object) -> None:
    """Call slot(scheme) after every colour scheme change, once the accent is updated.

    Widgets that set their own colours use this instead of a palette event:
    Qt 6 sends them PaletteChange, and nothing to one with a style sheet.
    follow_scheme_changes() is connected first, so the application palette
    is already the new one when slot runs.
    """
    QGuiApplication.instance().styleHints().colorSchemeChanged.connect(slot)


def apply_theme(app: QGuiApplication, theme: str) -> None:
    """Ask Qt for the scheme of a theme setting and set the matching accent colours."""
    app.styleHints().setColorScheme(scheme_for(theme))
    apply_accent(app)
