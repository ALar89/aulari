"""Tests for the packaged icons (.ico for Windows and the windows, .icns for macOS)."""

import struct
import unittest
from pathlib import Path

EXPECTED_SIZES = [16, 24, 32, 48, 64, 128, 256]
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
ROOT = Path(__file__).resolve().parent.parent
ICO_PATH = ROOT / "src" / "aulari" / "assets" / "aulari.ico"
ICNS_PATH = ROOT / "packaging" / "aulari.icns"
ICO_DIRECTORY_SIZE = 6
ICO_ENTRY_SIZE = 16
# Type -> pixel size of every image the macOS icon must hold (see packaging/make_icon.py).
EXPECTED_ICNS = {
    b"icp4": 16,
    b"icp5": 32,
    b"icp6": 64,
    b"ic07": 128,
    b"ic08": 256,
    b"ic09": 512,
    b"ic10": 1024,
    b"ic11": 32,
    b"ic12": 64,
    b"ic13": 256,
    b"ic14": 512,
}
ICNS_HEADER_SIZE = 8


def read_icon_images(data: bytes) -> list[tuple[int, bytes]]:
    """Return (size, PNG bytes) for every image of an .ico whose images are PNG.

    Raises: ValueError if the data is not an icon file.
    """
    reserved, kind, count = struct.unpack("<HHH", data[:ICO_DIRECTORY_SIZE])
    if reserved != 0 or kind != 1:
        raise ValueError("Not an icon file")
    result = []
    for index in range(count):
        start = ICO_DIRECTORY_SIZE + index * ICO_ENTRY_SIZE
        side, _height, _colors, _reserved, _planes, _bits, length, offset = struct.unpack(
            "<BBBBHHII", data[start : start + ICO_ENTRY_SIZE]
        )
        result.append((side or 256, data[offset : offset + length]))
    return result


def read_icns_entries(data: bytes) -> dict[bytes, bytes]:
    """Return type -> image bytes for every entry of an .icns file.

    Raises: ValueError if the data is not an .icns file or its length is wrong.
    """
    if data[:4] != b"icns" or struct.unpack(">I", data[4:8])[0] != len(data):
        raise ValueError("Not an .icns file")
    result = {}
    position = ICNS_HEADER_SIZE
    while position < len(data):
        kind, length = struct.unpack(">4sI", data[position : position + ICNS_HEADER_SIZE])
        result[kind] = data[position + ICNS_HEADER_SIZE : position + length]
        position = position + length
    return result


class IconFileTests(unittest.TestCase):
    """The .ico used by the executable and the windows."""

    def test_icon_has_every_size_as_png(self) -> None:
        """The icon holds the seven sizes, each a square PNG of its size."""
        images = read_icon_images(ICO_PATH.read_bytes())
        self.assertEqual([size for size, _png in images], EXPECTED_SIZES)
        for size, png in images:
            self.assertTrue(png.startswith(PNG_SIGNATURE))
            self.assertEqual(struct.unpack(">II", png[16:24]), (size, size))

    def test_not_an_icon(self) -> None:
        """Other data is refused."""
        with self.assertRaises(ValueError):
            read_icon_images(PNG_SIGNATURE)


class IcnsFileTests(unittest.TestCase):
    """The .icns used by the macOS app bundle."""

    def test_icns_has_every_size_as_png(self) -> None:
        """The icon holds the eleven entries, each a square PNG of its size."""
        entries = read_icns_entries(ICNS_PATH.read_bytes())
        self.assertEqual(set(entries), set(EXPECTED_ICNS))
        for kind, png in entries.items():
            size = EXPECTED_ICNS[kind]
            self.assertTrue(png.startswith(PNG_SIGNATURE), kind)
            self.assertEqual(struct.unpack(">II", png[16:24]), (size, size), kind)


if __name__ == "__main__":
    unittest.main()
