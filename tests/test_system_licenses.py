"""Tests for the licenses of the system libraries in the Linux build."""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest import mock

PACKAGING = Path(__file__).resolve().parent.parent / "packaging"


def load_script() -> ModuleType:
    """Import packaging/add_system_licenses.py (the folder is not a package).

    Raises: OSError if the script cannot be read.
    """
    spec = importlib.util.spec_from_file_location(
        "add_system_licenses", PACKAGING / "add_system_licenses.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


licenses = load_script()


class OwnerPackageTests(unittest.TestCase):
    def test_takes_the_package_without_the_architecture(self) -> None:
        output = "libssl3t64:amd64: /usr/lib/x86_64-linux-gnu/libssl.so.3\n"
        self.assertEqual(licenses.owner_package(output, "libssl.so.3"), "libssl3t64")

    def test_needs_the_whole_file_name(self) -> None:
        output = "libxcb-shm0:amd64: /usr/lib/x86_64-linux-gnu/libxcb-shm.so.0\n"
        self.assertEqual(licenses.owner_package(output, "libxcb.so.1"), "")

    def test_skips_other_lines(self) -> None:
        output = (
            "diversion by foo from: /usr/lib/libz.so.1\n"
            "zlib1g:amd64: /usr/lib/x86_64-linux-gnu/libz.so.1\n"
        )
        self.assertEqual(licenses.owner_package(output, "libz.so.1"), "zlib1g")


class BundledLibrariesTests(unittest.TestCase):
    def test_lists_only_system_libraries(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            names = [
                "libz.so.1",
                "libbz2.so.1.0",
                "libpython3.14.so.1.0",
                "_ssl.cpython-314-x86_64-linux-gnu.so",
                "LICENSE",
            ]
            for name in names:
                (folder / name).write_text("", encoding="utf-8")
            (folder / "PySide6").mkdir()
            self.assertEqual(licenses.bundled_libraries(folder), ["libbz2.so.1.0", "libz.so.1"])

    def test_links_to_qt_libraries_are_skipped(self) -> None:
        """libQt6Core.so.6 is a link into PySide6/, covered by the Qt sections."""
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "PySide6").mkdir()
            qt_library = folder / "PySide6" / "libQt6Core.so.6"
            qt_library.write_text("", encoding="utf-8")
            (folder / "libz.so.1").write_text("", encoding="utf-8")
            try:
                (folder / "libQt6Core.so.6").symlink_to(qt_library)
            except OSError:
                self.skipTest("This system does not let the tests create symbolic links")
            self.assertEqual(licenses.bundled_libraries(folder), ["libz.so.1"])


class GroupByPackageTests(unittest.TestCase):
    def test_a_library_without_package_stops_the_build(self) -> None:
        with (
            mock.patch.object(licenses, "find_package", return_value=""),
            self.assertRaises(licenses.MissingLicenseError),
        ):
            licenses.group_by_package(["libunknown.so.1"])

    def test_groups_the_libraries_of_one_package(self) -> None:
        owners = {"libglib-2.0.so.0": "libglib2.0-0t64", "libgio-2.0.so.0": "libglib2.0-0t64"}
        with mock.patch.object(licenses, "find_package", side_effect=owners.get):
            grouped = licenses.group_by_package(["libgio-2.0.so.0", "libglib-2.0.so.0"])
        self.assertEqual(grouped, {"libglib2.0-0t64": ["libgio-2.0.so.0", "libglib-2.0.so.0"]})


if __name__ == "__main__":
    unittest.main()
