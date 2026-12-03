<div align="center">

<img src="packaging/assets/icon.png" width="96" alt="Smart Organizer icon">

# Smart Organizer

**Tidy any folder in one click - and undo anything, anytime.**

[![Latest release](https://img.shields.io/github/v/release/OWNER/REPO?label=latest&color=6366f1)](../../releases/latest)
[![Downloads](https://img.shields.io/github/downloads/OWNER/REPO/total?color=8b5cf6)](../../releases)
![Platforms](https://img.shields.io/badge/Windows%20%7C%20macOS%20%7C%20Linux-ec4899)

### [⬇ Download the latest version](../../releases/latest)

</div>

## Download

Pick your system. These links always give you the **newest** release.

| | Installer (recommended) | Portable (no install, run from a folder or USB drive) |
|---|---|---|
| 🪟 **Windows 10 / 11** | [**SmartOrganizer-Setup.exe**](../../releases/latest/download/SmartOrganizer-Setup.exe) | [Portable .exe](../../releases/latest/download/SmartOrganizer-Portable-Setup.exe) · [Portable .zip](../../releases/latest/download/SmartOrganizer-Portable.zip) |
| 🍎 **macOS - Apple Silicon (M1+)** | [**.dmg**](../../releases/latest/download/SmartOrganizer-macOS-arm64.dmg) | [Portable .zip](../../releases/latest/download/SmartOrganizer-macOS-arm64-portable.zip) |
| 🍎 **macOS - Intel** | [**.dmg**](../../releases/latest/download/SmartOrganizer-macOS-x64.dmg) | [Portable .zip](../../releases/latest/download/SmartOrganizer-macOS-x64-portable.zip) |
<<<<<<< HEAD
| 🤖 **Android 7+ (64-bit phones)** | [**SmartOrganizer-Android.apk**](../../releases/latest/download/SmartOrganizer-Android.apk) | - (the APK is the installer) |
=======
>>>>>>> 99fa898086ecbf98970e17942057a35749fe7f78
| 🐧 **Linux (Debian / Ubuntu)** | [**.deb**](../../releases/latest/download/smart-organizer_amd64.deb) | [Portable .tar.gz](../../releases/latest/download/SmartOrganizer-Linux-portable.tar.gz) |

Not sure which one? Take the **Installer**. Choose **Portable** for USB drives, office/school PCs, or to try it without installing.
Checksums: [SHA256SUMS.txt](../../releases/latest/download/SHA256SUMS.txt)

<<<<<<< HEAD
<details><summary><b>Installing on Android</b></summary>

1. Download the APK on your phone and open it. Android asks to allow **"Install unknown apps"** for your browser/file app - allow it.
2. Play Protect may say "unrecognized developer" → **Install anyway** (the app is not on the Play Store).
3. On first start the app asks for **"All files access"** (Android's permission for file managers). Switch it on, go back, done.
4. Your undo history and App Trash are kept in `SmartOrganizer/` on your phone's storage (they survive reinstalling). Android blocks access to other apps' private folders (`Android/data`) - that is Android's rule.
</details>
=======
>>>>>>> 99fa898086ecbf98970e17942057a35749fe7f78
<details><summary><b>Windows shows "Windows protected your PC"?</b></summary>

New apps without a paid code-signing certificate show this once. Click **More info → Run anyway**.
</details>
<details><summary><b>macOS says the app can't be opened?</b></summary>

Right-click the app → **Open** → **Open** (needed once for apps not notarized by Apple).
</details>

## What it does

- 🗂️ Sorts files by type, date, name patterns (Screenshots, WhatsApp, Camera), photo/music info, or what is *inside* documents
- 🔗 Keeps related files together (a movie with its subtitles, a web page with its assets)
- 👯 Finds duplicates, empty folders, old installers - **nothing is ever deleted**, it goes to an App Trash
- ↩ **Full undo / redo history that never expires**, plus restoring single files
- 🤖 Optional AI suggestions (Claude, OpenAI, Gemini, OpenRouter, Grok, or free local Ollama)
<<<<<<< HEAD
- 📱 Also on Android (same engine, touch-friendly screen)
=======
>>>>>>> 99fa898086ecbf98970e17942057a35749fe7f78
- 🌐 8 languages (English, हिन्दी, Hinglish, বাংলা, Español, Français, العربية, 中文) and you can add more
- 🔒 100% local. No account, no tracking. **Nothing runs until you click, and every option is off by default.**

<p align="center">
<img src="docs/screenshots/home-light.png" width="48%" alt="Home">
<img src="docs/screenshots/hindi-dark.png" width="48%" alt="Hindi, dark mode">
<img src="docs/screenshots/preview.png" width="48%" alt="Preview before applying">
<img src="docs/screenshots/setup-wizard.png" width="48%" alt="First-run setup">
</p>

## Privacy

Everything stays on your computer. If you turn on AI suggestions, only file *names* (or short excerpts, only if you tick that box) are sent to the provider you picked - local Ollama sends nothing anywhere. See [PRIVACY.md](PRIVACY.md).

## Help translate

Copy the English block in `smart_organizer_lang.py` into `~/.smart_organizer/lang/yourlanguage.txt`, translate the values, and it appears in the language menu. Pull requests welcome.

## For developers

See [BUILDING.md](BUILDING.md).
