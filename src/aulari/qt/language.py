"""The language of the system, also on macOS, where the locale says nothing.

An app opened from Finder or started by launchd gets no LANG, so
locale.getlocale() finds nothing on macOS and every text was in English
(seen on a Mac on 2026-12-06). There Qt reads the languages chosen in System
Settings; Windows and Linux keep the locale, as before.
"""

import sys

from PySide6.QtCore import QLocale

from aulari.texts import detect_language


def system_language() -> str:
    """Return 'ca', 'es' or 'en' for the language of the system."""
    if sys.platform == "darwin":
        languages = QLocale.system().uiLanguages()
        result = detect_language(languages[0] if languages else "")
    else:
        result = detect_language()
    return result
