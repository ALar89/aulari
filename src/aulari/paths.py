"""Where Aulari keeps its data: settings, registry, logs (no interface code here).

Both interfaces (Tkinter and Qt) and the background mode use these folders.
"""

import os
import sys
from pathlib import Path

from aulari import xdg

APP_DIR_NAME = "aulari"
LOG_DIR_NAME = "logs"
LOG_FILE_NAME = "aulari.log"


def default_app_dir() -> Path:
    """Return the app data folder.

    macOS: ~/Library/Application Support/aulari. Windows: %LOCALAPPDATA%\\aulari.
    Linux: $XDG_DATA_HOME/aulari, usually ~/.local/share/aulari.
    Elsewhere, or without LOCALAPPDATA: ~/.aulari.
    """
    base = os.environ.get("LOCALAPPDATA")
    if sys.platform == "darwin":
        result = Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    elif sys.platform == "linux":
        result = xdg.data_home() / APP_DIR_NAME
    elif base:
        result = Path(base) / APP_DIR_NAME
    else:
        result = Path.home() / f".{APP_DIR_NAME}"
    return result


def private_app_dir() -> Path:
    """Return the app data folder, creating it readable only by this user if it is new.

    On Linux and macOS other users of the computer cannot list it or read
    the login hand-off file (login_handoff.py). Windows ignores the mode:
    %LOCALAPPDATA% is already private.

    Raises: OSError if it cannot be created.
    """
    result = default_app_dir()
    result.mkdir(mode=0o700, parents=True, exist_ok=True)
    return result
