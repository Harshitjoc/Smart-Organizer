#!/bin/bash
# Builds on Linux:  dist/smart-organizer_amd64.deb (installer)  +  dist/SmartOrganizer-Linux-portable.tar.gz
# Needs Python 3.12 + dpkg-dev (Debian/Ubuntu). Tip: build on the OLDEST distro you want to support (glibc compatibility).
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv-build && source .venv-build/bin/activate
python -m pip install --upgrade pip pyinstaller pillow mutagen pypdf
python packaging/make_icons.py
pyinstaller --noconfirm --clean --distpath dist --workpath build packaging/smart_organizer.spec
SMART_ORGANIZER_HOME="$(mktemp -d)" dist/SmartOrganizer/SmartOrganizer --self-check
VER="$(python -c 'import smart_organizer_v2 as s;print(s.__version__)')"
bash packaging/make_deb.sh dist/SmartOrganizer "$VER" "dist/smart-organizer_$(dpkg --print-architecture).deb"
rm -rf dist/SmartOrganizer-Portable && cp -a dist/SmartOrganizer dist/SmartOrganizer-Portable
echo portable > dist/SmartOrganizer-Portable/portable.flag
cp packaging/portable_README.txt dist/SmartOrganizer-Portable/README.txt
tar -C dist -czf dist/SmartOrganizer-Linux-portable.tar.gz SmartOrganizer-Portable
echo "DONE - see dist/"
