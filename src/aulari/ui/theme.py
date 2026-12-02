"""Small adjustments on top of the native ttk theme of each system.

Windows keeps its own controls ('vista' theme, light only: Tk cannot draw
native controls in dark mode) and macOS its 'aqua' theme. Only the font
size, the table row height, the tab padding and the colour of status
texts are changed.
"""

import tkinter as tk
from tkinter import font, ttk

FONT_SIZE = 10
ROW_HEIGHT = 24  # table rows, readable with FONT_SIZE
STATUS_COLOR = "#1a5fb4"  # blue of status texts (login screen)


def apply_theme(root: tk.Tk) -> None:
    """Adjust fonts, tables and tabs; the system theme draws everything else."""
    font.nametofont("TkDefaultFont").configure(size=FONT_SIZE)
    font.nametofont("TkTextFont").configure(size=FONT_SIZE)
    style = ttk.Style(root)
    style.configure("Treeview", rowheight=ROW_HEIGHT)
    style.configure("TNotebook.Tab", padding=(12, 4))
    style.configure("Accent.TLabel", foreground=STATUS_COLOR)
