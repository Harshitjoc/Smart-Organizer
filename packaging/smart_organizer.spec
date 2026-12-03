# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe. Run from the repo root:  pyinstaller --noconfirm --clean packaging/smart_organizer.spec
# Result: dist/SmartOrganizer/  (a folder with SmartOrganizer.exe + everything it needs: Python, libraries, icons)
import os, sys
HERE = os.path.abspath(SPECPATH)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import smart_organizer_v2 as _so  # noqa: E402  (just to read the version)
VERSION = _so.__version__
ICON = os.path.join(HERE, "assets", "icon.ico" if sys.platform == "win32" else "icon.icns" if sys.platform == "darwin" else "icon.png")

a = Analysis(
    [os.path.join(ROOT, "smart_organizer_ui.py")],
    pathex=[ROOT],
    hiddenimports=["smart_organizer_v2", "smart_organizer_lang", "PIL.Image", "mutagen", "mutagen.id3", "mutagen.mp3",
                   "mutagen.mp4", "mutagen.flac", "mutagen.oggvorbis", "pypdf"],
    excludes=["tkinter", "_tkinter", "unittest", "pydoc", "doctest", "test", "distutils"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="SmartOrganizer", console=False, icon=ICON, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="SmartOrganizer", upx=False)
if sys.platform == "darwin":
    app = BUNDLE(coll, name="SmartOrganizer.app", icon=ICON, bundle_identifier="com.smartorganizer.app",
                 info_plist={"CFBundleName": "Smart Organizer", "CFBundleDisplayName": "Smart Organizer",
                             "CFBundleShortVersionString": VERSION, "NSHighResolutionCapable": True})
