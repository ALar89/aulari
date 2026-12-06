#!/bin/sh
# Package dist/Aulari.app into a compressed, read-only disk image whose window
# shows the app, a shortcut to the Applications folder and an arrow between
# them (layout in packaging/dmg_layout.py, pull request #11), for the macOS
# release. Run from the project folder, with the development requirements
# installed, after 'pyinstaller --clean --noconfirm aulari.spec':
#   packaging/make_dmg.sh Aulari-vX.Y.Z-macos-arm64.dmg
set -eu

if [ "$#" -ne 1 ]; then
    echo "Usage: packaging/make_dmg.sh <output.dmg>" >&2
    exit 2
fi
output="$1"

# PyInstaller signs the app ad hoc; a broken signature makes macOS report it as damaged.
codesign --verify --deep --strict "dist/Aulari.app"

rm -f "$output"
python packaging/dmg_layout.py "$output"
