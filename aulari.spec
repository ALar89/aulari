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
from aulari.ui.mac_url_handler import BUNDLE_IDENTIFIER, SCHEME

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
    excludes=["unittest", "pydoc"],
    noarchive=False,
)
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
            # macOS hands moodlemobile:// links (the login redirect) to the app.
            "CFBundleURLTypes": [
                {"CFBundleURLName": "Moodle mobile login", "CFBundleURLSchemes": [SCHEME]}
            ],
        },
    )
