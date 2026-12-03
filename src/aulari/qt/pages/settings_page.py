"""Settings page. Phase 6.1 only has the Appearance group with the theme selector.

The other groups of design.md section 15.5 (campus and courses, folders and
names, sync, courses, language, About) come in Phase 6.3.
"""

from PySide6.QtWidgets import QApplication, QComboBox, QFormLayout, QGroupBox, QWidget

from aulari.app import CampusApp
from aulari.config import THEMES
from aulari.qt import theme
from aulari.qt.pages.base import Page
from aulari.texts import text
from aulari.ui.messages import error_message

# Theme setting -> text key of its name in the selector, in the order shown.
THEME_KEYS = {"": "theme_system", "light": "theme_light", "dark": "theme_dark"}


class SettingsPage(Page):
    """Settings of the application."""

    def __init__(self, app: CampusApp, parent: QWidget | None = None) -> None:
        """Create the Appearance group with the current theme selected."""
        super().__init__(text("nav_settings"), parent)
        self._app = app
        self.theme_box = QComboBox()
        for value in THEMES:
            self.theme_box.addItem(text(THEME_KEYS[value]), value)
        self.theme_box.setCurrentIndex(self.theme_box.findData(app.settings.theme))
        self.theme_box.currentIndexChanged.connect(self._theme_selected)

        form = QFormLayout()
        form.addRow(text("theme_label"), self.theme_box)
        appearance = QGroupBox(text("settings_appearance"))
        appearance.setLayout(form)
        self.body.addWidget(appearance)
        self.body.addStretch(1)

    def _theme_selected(self, index: int) -> None:
        """Apply the chosen theme at once and remember it."""
        value = self.theme_box.itemData(index)
        theme.apply_theme(QApplication.instance(), value)
        try:
            self._app.set_theme(value)
        except OSError as error:
            self.status_message.emit(error_message(error))
