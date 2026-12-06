"""Add the licenses of the system libraries bundled in the Linux build.

PyInstaller copies into dist/Aulari/_internal/ the shared libraries of
Ubuntu that Qt and Python need (GLib, GTK 3, X11, OpenSSL...). Each one
comes from a Debian package, whose copyright file
(/usr/share/doc/<package>/copyright) holds its license. Run it on the build
machine after pyinstaller, with the bundled THIRD_PARTY_LICENSES:

    python packaging/add_system_licenses.py dist/Aulari/_internal/THIRD_PARTY_LICENSES

libpython is covered by the Python section. The script fails if a library
belongs to no package, so a new one is never shipped without its license.
"""

import re
import subprocess
import sys
from pathlib import Path

SEPARATOR = "=" * 78
DOC_DIR = Path("/usr/share/doc")
LIBRARY_NAME = re.compile(r"^lib.+\.so(\.\d+)*$")
# Bundled libraries whose license is already in the file.
COVERED_PREFIXES = ("libpython",)


class MissingLicenseError(Exception):
    """A bundled library has no Debian package or no copyright file."""


def bundled_libraries(folder: Path) -> list[str]:
    """Return the names of the system libraries in folder, sorted.

    Only the folder itself is read, and only real files: Qt's own libraries
    (libQt6*, ICU, shiboken6) live in PySide6/ and shiboken6/ and appear
    here only as symbolic links; their licenses are in their package sections.

    Raises: OSError if the folder cannot be read.
    """
    files = [entry for entry in folder.iterdir() if not entry.is_symlink()]
    names = [entry.name for entry in files if LIBRARY_NAME.match(entry.name)]
    result = sorted(name for name in names if not name.startswith(COVERED_PREFIXES))
    return result


def owner_package(dpkg_output: str, library: str) -> str:
    """Return the package that owns library in 'dpkg -S' output, or ''.

    Lines look like 'libssl3t64:amd64: /usr/lib/x86_64-linux-gnu/libssl.so.3';
    the architecture is dropped. Other lines, such as "diversion by ...", are
    skipped: a package name has no spaces.
    """
    result = ""
    lines = dpkg_output.splitlines()
    index = 0
    while index < len(lines) and not result:
        package, separator, path = lines[index].partition(": ")
        if separator and " " not in package and path.strip().endswith("/" + library):
            result = package.split(":")[0]
        index = index + 1
    return result


def find_package(library: str) -> str:
    """Ask dpkg which installed package owns library ('' if none).

    Raises: OSError if dpkg cannot be run.
    """
    completed = subprocess.run(["dpkg", "-S", library], capture_output=True, text=True, check=False)
    result = owner_package(completed.stdout, library)
    return result


def group_by_package(libraries: list[str]) -> dict[str, list[str]]:
    """Return {package: [libraries]} for the given libraries.

    Raises: MissingLicenseError if a library belongs to no package;
    OSError if dpkg cannot be run.
    """
    result = {}
    for library in libraries:
        package = find_package(library)
        if not package:
            raise MissingLicenseError(f"No Debian package owns {library}")
        result.setdefault(package, []).append(library)
    return result


def package_section(package: str, libraries: list[str]) -> str:
    """Return the section of one package: header and its copyright file.

    Raises: MissingLicenseError if the package has no copyright file.
    """
    copyright_file = DOC_DIR / package / "copyright"
    if not copyright_file.is_file():
        raise MissingLicenseError(f"No copyright file for {package}")
    content = copyright_file.read_text(encoding="utf-8", errors="replace").strip()
    header = f"{package} (Ubuntu package)\nFiles: {', '.join(libraries)}"
    result = "\n".join([SEPARATOR, header, SEPARATOR, "", content, ""])
    return result


def main() -> None:
    """Append a section for each package of the bundled system libraries.

    Raises: MissingLicenseError, OSError.
    """
    licenses_file = Path(sys.argv[1])
    packages = group_by_package(bundled_libraries(licenses_file.parent))
    sections = ["", "System libraries bundled in the Linux build (from Ubuntu)", ""]
    for package in sorted(packages):
        sections.append(package_section(package, packages[package]))
    with licenses_file.open("a", encoding="utf-8", newline="\n") as output:
        output.write("\n".join(sections))
    print(f"Added {len(packages)} packages to {licenses_file}")


if __name__ == "__main__":
    main()
