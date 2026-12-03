#!/bin/bash
# make_deb.sh <folder-with-the-built-app> <version> <output.deb>
# Packages an already-built app folder (must contain the 'SmartOrganizer' executable) as a Debian/Ubuntu installer.
set -euo pipefail
SRC="$1"; VER="$2"; OUT="$3"
HERE="$(cd "$(dirname "$0")" && pwd)"
ARCH="$(dpkg --print-architecture)"
PKG="$(mktemp -d)/smart-organizer"
mkdir -p "$PKG/DEBIAN" "$PKG/opt/smart-organizer" "$PKG/usr/bin" "$PKG/usr/share/applications" "$PKG/usr/share/icons/hicolor/256x256/apps"
cp -a "$SRC"/. "$PKG/opt/smart-organizer/"
ln -s /opt/smart-organizer/SmartOrganizer "$PKG/usr/bin/smart-organizer"
cp "$HERE/assets/icon.png" "$PKG/usr/share/icons/hicolor/256x256/apps/smart-organizer.png"
cat > "$PKG/usr/share/applications/smart-organizer.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Smart Organizer
Comment=Tidy any folder in one click - and undo anything
Exec=/opt/smart-organizer/SmartOrganizer
Icon=smart-organizer
Terminal=false
Categories=Utility;FileTools;
StartupWMClass=SmartOrganizer
DESK
cat > "$PKG/DEBIAN/control" <<CTL
Package: smart-organizer
Version: $VER
Section: utils
Priority: optional
Architecture: $ARCH
Maintainer: Smart Organizer <noreply@example.com>
Recommends: chromium | chromium-browser | google-chrome-stable | microsoft-edge-stable
Description: Tidy any folder in one click - and undo anything, anytime
 Sorts files by type, keeps related files together, finds duplicates and has
 full undo/redo history. 100% local. Opens in its own app window.
CTL
cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
exit 0
POST
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/opt/smart-organizer/SmartOrganizer"
dpkg-deb --build --root-owner-group "$PKG" "$OUT" >/dev/null
echo "Built $OUT"
