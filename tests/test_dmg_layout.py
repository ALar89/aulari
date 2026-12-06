"""Tests for the layout and the background of the macOS disk image.

Ported from pull request #11 by wilantr0.
"""

import importlib.util
import struct
import unittest
from pathlib import Path
from types import ModuleType

PACKAGING = Path(__file__).resolve().parent.parent / "packaging"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def load_script(name: str) -> ModuleType:
    """Import one script of the packaging folder (it is not a Python package).

    Raises: OSError if the script cannot be read.
    """
    spec = importlib.util.spec_from_file_location(name, PACKAGING / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def png_size(path: Path) -> tuple[int, int]:
    """Return width and height of a PNG file.

    Raises: OSError if it cannot be read; ValueError if it is not a PNG file.
    """
    with path.open("rb") as png_file:
        data = png_file.read(24)
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("Not a PNG file")
    return struct.unpack(">II", data[16:24])


layout = load_script("dmg_layout")
background = load_script("make_dmg_background")


class DmgSettingsTests(unittest.TestCase):
    """Tests for dmg_settings()."""

    def test_image_holds_the_app_and_the_shortcut(self) -> None:
        """The image has Aulari.app and a link to /Applications, both placed."""
        settings = layout.dmg_settings()
        self.assertEqual(settings["files"], [str(layout.APP)])
        self.assertEqual(settings["symlinks"], {"Applications": "/Applications"})
        self.assertEqual(sorted(settings["icon_locations"]), ["Applications", "Aulari.app"])
        self.assertEqual(settings["format"], "UDZO")

    def test_icons_are_inside_the_window(self) -> None:
        """Both icons fit completely in the window."""
        width, height = layout.WINDOW_RECT[1]
        half = layout.ICON_SIZE / 2
        for x, y in layout.dmg_settings()["icon_locations"].values():
            self.assertTrue(half <= x <= width - half)
            self.assertTrue(half <= y <= height - half)


class DmgBackgroundTests(unittest.TestCase):
    """Tests for the background images and their generator."""

    def test_images_have_the_window_size(self) -> None:
        """The background is as large as the window, and the Retina one twice that."""
        width, height = layout.WINDOW_RECT[1]
        self.assertEqual(png_size(layout.BACKGROUND), (width, height))
        retina = layout.BACKGROUND.with_name("dmg-background@2x.png")
        self.assertEqual(png_size(retina), (2 * width, 2 * height))

    def test_cards_hold_the_icons(self) -> None:
        """Each icon and the line of its name are inside its card."""
        half = layout.ICON_SIZE / 2
        pairs = (
            (background.APP_CARD, layout.APP_POSITION),
            (background.TARGET_CARD, layout.SHORTCUT_POSITION),
        )
        for (left, top, right, bottom), (x, y) in pairs:
            self.assertEqual((left + right) / 2, x)
            self.assertTrue(left < x - half and x + half < right)
            self.assertTrue(top < y - half and y + half + 2 * layout.TEXT_SIZE <= bottom)

    def test_arrow_is_between_the_cards(self) -> None:
        """The arrow goes from one card to the other without touching them."""
        for x, _y in background.ARROW_POINTS:
            self.assertTrue(background.APP_CARD[2] < x - background.ARROW_RADIUS)
            self.assertTrue(x + background.ARROW_RADIUS < background.TARGET_CARD[0])

    def test_polygon_distance(self) -> None:
        """The distance is negative on the arrow and positive away from it."""
        shape = (background.ARROW_POINTS, background.ARROW_RADIUS)
        self.assertLess(background.polygon_distance(300.0, 180.0, shape), 0)
        self.assertGreater(background.polygon_distance(10.0, 10.0, shape), 0)

    def test_paint_covers_only_the_shape(self) -> None:
        """Painting changes the pixels inside the shape and leaves the rest."""
        canvas = background.Canvas(1, [[(0, 0, 0)] * 20 for _row in range(20)])
        box = ((5.0, 5.0, 15.0, 15.0), 2.0)
        fill = background.Fill((255, 255, 255))
        background.paint(canvas, (0, 0, 20, 20), background.rounded_box_distance, box, fill)
        self.assertEqual(canvas.rows[10][10], (255, 255, 255))
        self.assertEqual(canvas.rows[1][1], (0, 0, 0))

    def test_name_is_centred_above_the_cards(self) -> None:
        """The name of the app is in the middle, above both cards."""
        paths, _dot = background.name_paths()
        columns = []
        heights = []
        for path in paths:
            columns.extend(x for x, _y in path)
            heights.extend(y for _x, y in path)
        self.assertAlmostEqual((min(columns) + max(columns)) / 2, background.WIDTH / 2, delta=1)
        self.assertLess(max(heights) + background.NAME_RADIUS, background.APP_CARD[1])


if __name__ == "__main__":
    unittest.main()
