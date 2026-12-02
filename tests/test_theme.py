"""Tests for aulari.ui.theme: the native theme is kept, only small adjustments."""

import tkinter as tk
import unittest
from tkinter import ttk

from aulari.ui import theme


class ApplyThemeTests(unittest.TestCase):
    """apply_theme() on a real Tk root."""

    def test_native_theme_is_kept(self) -> None:
        """The system theme stays; rows and status texts are adjusted."""
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("No display available for Tkinter")
        root.withdraw()
        try:
            style = ttk.Style(root)
            native = style.theme_use()
            theme.apply_theme(root)
            self.assertEqual(style.theme_use(), native)
            self.assertEqual(str(style.lookup("Treeview", "rowheight")), str(theme.ROW_HEIGHT))
            self.assertEqual(style.lookup("Accent.TLabel", "foreground"), theme.STATUS_COLOR)
        finally:
            root.destroy()
