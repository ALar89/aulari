#!/bin/sh
# Package dist/Aulari into a Debian package (Ubuntu, Debian and derivatives)
# for the Linux release: the program in /opt/aulari, an 'aulari' command,
# a menu entry and the icon, in the hicolor icon theme (GNOME looks there
# before /usr/share/pixmaps, and dpkg's triggers refresh the icon cache).
# Depends lists the system libraries Qt needs (its X11 plugin and OpenGL),
# which are not bundled. Installing a newer package updates it; settings,
# session and registry live in the user's home folder and are kept.
# Run from the project folder after 'pyinstaller --clean --noconfirm aulari.spec':
#   packaging/make_deb.sh 0.8.1 Aulari-v0.8.1-linux-amd64.deb
set -eu
umask 022

if [ "$#" -ne 2 ]; then
    echo "Usage: packaging/make_deb.sh <version> <output.deb>" >&2
    exit 2
fi
version="$1"
output="$2"

staging="$(mktemp -d)"
trap 'rm -rf "$staging"' EXIT
chmod 755 "$staging"
mkdir -p "$staging/DEBIAN" "$staging/opt" "$staging/usr/bin" \
    "$staging/usr/share/applications"
cp -a dist/Aulari "$staging/opt/aulari"
ln -s /opt/aulari/Aulari "$staging/usr/bin/aulari"
cp packaging/linux/aulari.desktop "$staging/usr/share/applications/aulari.desktop"
for icon_size in 48 128 256 512; do
    folder="$staging/usr/share/icons/hicolor/${icon_size}x${icon_size}/apps"
    mkdir -p "$folder"
    cp "packaging/linux/icons/aulari-$icon_size.png" "$folder/aulari.png"
done
size="$(du -sk "$staging" | cut -f1)"
cat > "$staging/DEBIAN/control" <<CONTROL
Package: aulari
Version: $version
Architecture: amd64
Maintainer: ALar89 (https://github.com/ALar89/aulari/issues)
Installed-Size: $size
Depends: libc6 (>= 2.39), libegl1, libgl1, libfontconfig1, libdbus-1-3, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xkb1
Recommends: xdg-utils, desktop-file-utils
Section: education
Priority: optional
Homepage: https://github.com/ALar89/aulari
Description: Download and organize your Moodle course material
 Aulari syncs the files of your Moodle courses (by default the Campus
 Virtual of the UAB) into tidy folders and exports your deadlines to a
 calendar file. Works with Moodle(TM).
CONTROL
dpkg-deb --root-owner-group --build "$staging" "$output"
