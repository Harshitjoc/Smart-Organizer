# Smart Organizer

Tidy any folder in one click - and undo anything, anytime. Desktop app, 100% local.

## For users
Download from your release page (see `website/download.html`): **Installer** (recommended) or **Portable**.

## How to get the installers (you do not need Windows/macOS yourself)
1. Create a GitHub repository and upload this whole folder.
2. In `website/download.html` change `OWNER/REPO` to your repository.
3. Publish a version:  `git tag v2.2.0 && git push --tags`
4. GitHub Actions (`.github/workflows/release.yml`) builds everything in the cloud and creates a Release page with:
   `SmartOrganizer-Setup.exe`, `SmartOrganizer-Portable-Setup.exe`, `SmartOrganizer-Portable.zip`,
   macOS `.dmg` (Apple Silicon + Intel) and portable zips, Linux `.deb` and `.tar.gz`, plus `SHA256SUMS.txt`.
5. Host `website/download.html` anywhere (GitHub Pages is free). Its buttons always point to the newest release.

## Build on your own PC instead
* Windows: install Python 3.12 + Inno Setup 6.3+, run `packaging\build_windows.bat`
* macOS:   `bash packaging/build_macos.sh`        * Linux: `bash packaging/build_linux.sh`

## Run from source (developers)
`python smart_organizer_v2.py`  (opens its own app window)  -  CLI: `python smart_organizer_v2.py --help`
Useful: `--self-check`, `--version`, `--browser` (tab instead of app window), `--classic` (old tkinter window).

## Files
* `smart_organizer_v2.py` engine + CLI    * `smart_organizer_ui.py` app window/server/UI    * `smart_organizer_lang.py` translations
* `packaging/` PyInstaller spec, Inno Setup script, build scripts, icons    * `website/` download page
