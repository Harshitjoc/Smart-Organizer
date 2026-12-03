"""Copies the shared Python engine into the Android project. Run before building (CI does it automatically):
       python android/prepare_engine.py
"""
import shutil
from pathlib import Path

root = Path(__file__).resolve().parent.parent
dest = Path(__file__).resolve().parent / "app" / "src" / "main" / "python"
for name in ("smart_organizer_v2.py", "smart_organizer_ui.py", "smart_organizer_lang.py"):
    shutil.copy2(root / name, dest / name)
    print("copied", name)
