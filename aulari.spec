# PyInstaller spec for Aulari: one folder (--onedir), windowed, no UPX.
# Build from the project folder with the dev environment active:
#   pyinstaller --clean --noconfirm aulari.spec
# Output on Windows: dist/Aulari/Aulari.exe.
# Output on macOS: dist/Aulari.app (Apple Silicon, ad-hoc signed, not notarized).
# Output on Linux: dist/Aulari/Aulari (x86_64, packed in a .tar.gz by the release).
# build/ and dist/ are ignored by git.
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

from aulari import __version__

# Reverse-DNS id of the macOS app (never changes, D8) and the URL scheme the
# app receives the login redirect on; both live in the package.
from aulari.mac_url_handler import BUNDLE_IDENTIFIER, SCHEME

IS_MACOS = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"

# UI texts and the window icon are data files inside the package.
datas = collect_data_files("aulari", includes=["strings/*.json", "assets/*.ico"])
# The licenses travel with the executable (MIT for Aulari, others for dependencies).
datas += [("LICENSE", "."), ("THIRD_PARTY_LICENSES", ".")]
# keyring picks its backend at run time (Windows Credential Manager, macOS
# Keychain, Secret Service on Linux).
hiddenimports = collect_submodules("keyring.backends")

if IS_WINDOWS:
    platform_options = {
        "version": "packaging/version_info.txt",
        # Built from packaging/aulari-logo-1024.png by packaging/make_icon.py.
        "icon": "src/aulari/assets/aulari.ico",
    }
else:
    # The version resource and the .ico are Windows only; on macOS BUNDLE gets
    # the .icns, and a Linux executable has no icon (the window sets its own).
    platform_options = {}

a = Analysis(
    ["src/aulari/__main__.py"],
    pathex=["src"],
    datas=datas,
    hiddenimports=hiddenimports,
    # Aulari uses QtCore, QtGui, QtWidgets and QtSvg; QtNetwork comes in only as a
    # dependency PyInstaller guesses, with its TLS plugins and OpenSSL copy.
    # tkinter (with Tcl/Tk): the Tkinter interface was removed in Phase 6.7.
    # readline: only for an interactive console; on Linux it brought GNU
    # Readline (GPL-3.0) into the build.
    excludes=["unittest", "pydoc", "tkinter", "readline", "PySide6.QtNetwork"],
    noarchive=False,
)
# Qt files Aulari never uses: the software OpenGL fallback (the widgets do
# not draw with OpenGL) and Qt's translations other than the three languages
# of the interface (qtbase_*.qm gives the standard buttons such as 'Yes').
KEPT_QT_TRANSLATIONS = {"qtbase_ca.qm", "qtbase_es.qm", "qtbase_en.qm"}


def is_unused_qt_file(dest: str) -> bool:
    """Return True for a bundled Qt file that Aulari never loads."""
    parts = dest.replace("\\", "/").split("/")
    unused_translation = "translations" in parts and parts[-1] not in KEPT_QT_TRANSLATIONS
    result = parts[-1].lower() == "opengl32sw.dll" or (parts[0] == "PySide6" and unused_translation)
    return result


a.binaries = [entry for entry in a.binaries if not is_unused_qt_file(entry[0])]
a.datas = [entry for entry in a.datas if not is_unused_qt_file(entry[0])]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Aulari",
    console=False,
    upx=False,
    **platform_options,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Aulari", upx=False)

if IS_MACOS:
    app = BUNDLE(
        coll,
        name="Aulari.app",
        # Built from packaging/aulari-logo-1024.png by packaging/make_icon.py.
        icon="packaging/aulari.icns",
        bundle_identifier=BUNDLE_IDENTIFIER,
        version=__version__,
        info_plist={
            "CFBundleDisplayName": "Aulari",
            "CFBundleVersion": __version__,
            "NSHumanReadableCopyright": "Copyright (c) 2026 ALar89. MIT License.",
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.education",
            # macOS hands moodlemobile:// links (the login redirect) to the app
            # (pull request #9).
            "CFBundleURLTypes": [
                {"CFBundleURLName": "Moodle mobile login", "CFBundleURLSchemes": [SCHEME]}
            ],
        },
    )
