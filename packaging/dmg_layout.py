"""Create the macOS disk image with a laid out Finder window (needs dmgbuild, macOS).

Called by packaging/make_dmg.sh from the project folder:
    python packaging/dmg_layout.py <output.dmg>

The window shows Aulari.app and a shortcut to the Applications folder over
packaging/dmg-background.png (and its @2x version, which dmgbuild adds for
Retina screens). dmgbuild writes the window layout itself, without Finder, so
it also works on the GitHub runners. Ported from pull request #11 by wilantr0.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "dist" / "Aulari.app"
BACKGROUND = ROOT / "packaging" / "dmg-background.png"
VOLUME_NAME = "Aulari"
SHORTCUT_NAME = "Applications"
# Window position on screen and size, in points; the size is that of the background.
WINDOW_RECT = ((200, 120), (600, 400))
# Centres of the two icons; the arrow of the background goes between them.
APP_POSITION = (150, 180)
SHORTCUT_POSITION = (450, 180)
ICON_SIZE = 128
TEXT_SIZE = 13


def dmg_settings() -> dict:
    """Return the dmgbuild settings of the disk image."""
    result = {
        "format": "UDZO",
        "filesystem": "HFS+",
        "files": [str(APP)],
        "symlinks": {SHORTCUT_NAME: "/Applications"},
        "background": str(BACKGROUND),
        "window_rect": WINDOW_RECT,
        "default_view": "icon-view",
        "icon_size": ICON_SIZE,
        "text_size": TEXT_SIZE,
        "icon_locations": {APP.name: APP_POSITION, SHORTCUT_NAME: SHORTCUT_POSITION},
    }
    return result


def main(arguments: list[str]) -> None:
    """Build the disk image named by the only argument.

    Raises: SystemExit for wrong arguments; dmgbuild.core.DMGError or OSError
    if the image cannot be created.
    """
    if len(arguments) != 1:
        raise SystemExit("Usage: python packaging/dmg_layout.py <output.dmg>")
    # Imported here so the settings can be checked without the build tool.
    import dmgbuild  # noqa: PLC0415

    dmgbuild.build_dmg(arguments[0], VOLUME_NAME, settings=dmg_settings())


if __name__ == "__main__":
    main(sys.argv[1:])
