#!/bin/bash
# Builds on macOS:  dist/SmartOrganizer.dmg (installer: drag to Applications)  +  dist/SmartOrganizer-macOS-portable.zip
# Needs Python 3.12. Unsigned builds show a Gatekeeper warning (right-click > Open); signing/notarizing needs an Apple Developer ID.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv-build && source .venv-build/bin/activate
python -m pip install --upgrade pip pyinstaller pillow mutagen pypdf
python packaging/make_icons.py
pyinstaller --noconfirm --clean --distpath dist --workpath build packaging/smart_organizer.spec
SMART_ORGANIZER_HOME="$(mktemp -d)" dist/SmartOrganizer.app/Contents/MacOS/SmartOrganizer --self-check
rm -rf dist/portable && mkdir -p dist/portable
cp -R dist/SmartOrganizer.app dist/portable/SmartOrganizer.app
echo portable > dist/portable/SmartOrganizer.app/Contents/MacOS/portable.flag
(cd dist/portable && ditto -c -k --keepParent SmartOrganizer.app ../SmartOrganizer-macOS-portable.zip)
rm -f dist/SmartOrganizer.dmg
hdiutil create -volname "Smart Organizer" -srcfolder dist/SmartOrganizer.app -ov -format UDZO dist/SmartOrganizer.dmg
echo "DONE - see dist/"
