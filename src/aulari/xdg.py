"""Base folders of the XDG specification, used on Linux (decided on 2026-12-02).

The data folder, the menu entries (.desktop files) and the systemd user
units live where the desktop expects them: $XDG_DATA_HOME and
$XDG_CONFIG_HOME, or ~/.local/share and ~/.config when they are not set.
"""

import os
from pathlib import Path


def xdg_home(variable: str, default: str) -> Path:
    """Return the folder in $variable, or ~/<default> if it is unset or relative.

    The specification says a relative value must be ignored.
    """
    value = os.environ.get(variable, "")
    result = Path(value) if value and Path(value).is_absolute() else Path.home() / default
    return result


def data_home() -> Path:
    """Return $XDG_DATA_HOME or ~/.local/share."""
    result = xdg_home("XDG_DATA_HOME", ".local/share")
    return result


def config_home() -> Path:
    """Return $XDG_CONFIG_HOME or ~/.config."""
    result = xdg_home("XDG_CONFIG_HOME", ".config")
    return result
