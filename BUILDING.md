# Building & releasing

## Release a new version (cloud build, nothing to install)
1. Change `__version__` in `smart_organizer_v2.py` (e.g. `2.2.1`) and commit.
2. `git tag v2.2.1 && git push --tags`  (the tag MUST equal the version - the workflow checks this)
3. Open the repo → **Actions** tab → wait for "Build installers" to turn green (about 10-15 min).
4. A **Release** appears with all installers + `SHA256SUMS.txt`. The README download links update automatically.

If the run is red, open it → click the failed job → read the last lines of the log.

## Download page (GitHub Pages)
Repo → **Settings → Pages** → *Deploy from a branch* → branch `main`, folder `/docs`. The page is `https://USER.github.io/REPO/` and auto-detects your repository.

## Build on your own PC
* Windows: Python 3.12 + Inno Setup 6.3+, then `packaging\build_windows.bat`
* macOS: `bash packaging/build_macos.sh`      * Linux: `bash packaging/build_linux.sh`

## Run from source
`python smart_organizer_v2.py` (own app window) · `--help` for the CLI · `--self-check` · `--browser` · `--classic`

## Layout
`smart_organizer_v2.py` engine+CLI · `smart_organizer_ui.py` window/server/UI · `smart_organizer_lang.py` translations ·
`packaging/` PyInstaller + Inno Setup + icons · `docs/` download page + screenshots · `.github/workflows/release.yml` cloud build
