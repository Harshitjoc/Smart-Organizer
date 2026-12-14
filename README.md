<div align="center">

<img src="packaging/assets/icon.png" width="88" alt="Smart Organizer app icon">

# Smart Organizer

**Tidy your files, review every change, and undo whenever you need.**

A local-first file organizer for Windows, macOS, Linux, and Android. Sort cluttered folders by type and optional signals, keep related files together, and stay in control with a preview and reversible history.

[![Latest release](https://img.shields.io/github/v/release/Harshitjoc/Smart-Organizer?label=latest%20release&color=706cff)](https://github.com/Harshitjoc/Smart-Organizer/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Harshitjoc/Smart-Organizer/total?color=aa70df)](https://github.com/Harshitjoc/Smart-Organizer/releases)
![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Android-248c78)

[Download the latest release](https://github.com/Harshitjoc/Smart-Organizer/releases/latest) ·
[Project website](https://harshitjoc.github.io/Smart-Organizer/) ·
[Privacy](PRIVACY.md) ·
[Build from source](BUILDING.md)

</div>

## What is Smart Organizer?

Smart Organizer is a file management app that helps you bring order to folders such as Downloads, Pictures, and Documents. Choose the folder and the organization options you want; the app prepares a preview so you can review proposed moves before applying them.

It is designed around control and reversibility: options are off by default, organization history is stored locally, and cleanup candidates go to App Trash or a duplicates folder rather than being permanently deleted. Smart Organizer is available as a desktop app, an Android APK, and a command-line tool.

<p align="center">
  <img src="docs/screenshots/home-light.png" width="80%" alt="Smart Organizer home screen with folder selection, sorting options, undo and redo controls, and a preview action">
</p>

## Table of contents

- [Features](#features)
- [Why Smart Organizer?](#why-smart-organizer)
- [Downloads](#downloads)
- [Quick start](#quick-start)
- [Command-line examples](#command-line-examples)
- [Optional features and AI](#optional-features-and-ai)
- [Privacy and local data](#privacy-and-local-data)
- [Languages](#languages)
- [Technology and project structure](#technology-and-project-structure)
- [Build from source](#build-from-source)
- [Contributing](#contributing)
- [License](#license)
- [FAQ](#faq)

## Features

- **Preview before applying:** inspect planned changes and select which items to move.
- **Sort by file type and date:** group common file categories, with optional year or month folders.
- **Keep related files together:** recognize supporting files such as video subtitles and webpage assets.
- **Recognize common file patterns:** optionally group screenshots, WhatsApp media, Camera files, and similar names.
- **Use file information when useful:** optional photo EXIF, music-tag, and document-content detection.
- **Use your own rules:** configure folder destinations and matching criteria.
- **Find duplicates and cleanup candidates:** move them to App Trash or a duplicates folder instead of permanently deleting them.
- **Undo and redo:** review organization history and restore an individual file.
- **Watch folders:** optionally organize new files as they arrive.
- **Use the interface you prefer:** modern local web UI, classic window, Android app, or CLI.
- **Work in your language:** eight built-in languages, with support for custom translations.

## Why Smart Organizer?

Many file organizers prioritize automation. Smart Organizer instead makes the proposed changes visible before they happen. You decide which folder to work on, which options to enable, and whether to apply the preview. It does not need an account or a cloud storage service for normal file organization.

## Downloads

Choose the installer for everyday use or a portable build when you want to run the app from a folder or USB drive. Release downloads are built by the repository's GitHub Actions workflow. Verify files using the published [SHA-256 checksums](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SHA256SUMS.txt).

| Platform | Recommended download | Other available builds |
|---|---|---|
| Windows 10/11 (64-bit) | [Installer](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-Setup.exe) | [Portable setup](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-Portable-Setup.exe) · [Portable ZIP](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-Portable.zip) |
| macOS — Apple Silicon | [DMG](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-macOS-arm64.dmg) | [Portable ZIP](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-macOS-arm64-portable.zip) |
| macOS — Intel | [DMG](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-macOS-x64.dmg) | [Portable ZIP](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-macOS-x64-portable.zip) |
| Android 7+ (64-bit ARM) | [APK](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-Android.apk) | The APK is the installer |
| Debian / Ubuntu Linux (amd64) | [`.deb` package](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/smart-organizer_amd64.deb) | [Portable `.tar.gz`](https://github.com/Harshitjoc/Smart-Organizer/releases/latest/download/SmartOrganizer-Linux-portable.tar.gz) |

Android is distributed as an APK, not through the Play Store. On Android 11 and later, grant the app the file access permission it requests so it can work with folders you choose. Windows and macOS may display an unsigned-app warning; see the [download page](https://harshitjoc.github.io/Smart-Organizer/) for installation notes.

## Quick start

### Desktop installer

1. Download the installer for your operating system from [Releases](https://github.com/Harshitjoc/Smart-Organizer/releases/latest).
2. Install and open Smart Organizer.
3. Choose a specific folder and enable only the sorting options you want.
4. Review the preview before applying any changes.

### Run from source

**Prerequisite:** Python 3.12 is used by the project's desktop and Android build workflows. A Python installation with Tk support is needed for the classic window; the default UI uses a local web interface.

```bash
git clone https://github.com/Harshitjoc/Smart-Organizer.git
cd Smart-Organizer
python smart_organizer_v2.py
```

To open the local web UI in a regular browser tab:

```bash
python smart_organizer_v2.py --browser
```

To see all supported commands:

```bash
python smart_organizer_v2.py --help
```

The app's core organization features use Python's standard library. Optional helper libraries add photo metadata, music tags, PDF text extraction, or drag and drop; the app can detect and, with your permission, install helper libraries into its private data folder.

## Command-line examples

Preview a basic file-type sort without making changes:

```bash
python smart_organizer_v2.py ~/Downloads --type --together --dry-run
```

Use the same options on Windows PowerShell:

```powershell
python smart_organizer_v2.py "$HOME\Downloads" --type --together --dry-run
```

Check the available options before applying a real organization run. Cleanup, recursive scanning, watch mode, and AI suggestions are opt-in.

## Optional features and AI

Optional sorting signals include name patterns, photo and music metadata, document text, custom rules, and AI suggestions. AI is off by default. Supported choices include Anthropic Claude, OpenAI, Google Gemini, OpenRouter, xAI/Grok, local Ollama, and custom OpenAI-compatible endpoints.

When AI suggestions are enabled, the chosen provider receives file names; short document excerpts are sent only if that option is enabled. Local Ollama does not send requests to a remote AI provider. Review [PRIVACY.md](PRIVACY.md) before enabling a remote provider.

## Privacy and local data

- No account, analytics, or telemetry.
- File moves, settings, and organization history are stored on your device.
- Standard organization features do not upload file contents.
- AI suggestions, optional helper installation, and AI translation are the features that can make network requests.
- Portable builds keep app data beside the app; otherwise app data is stored in the user's `.smart_organizer` directory.

Read the full [privacy details](PRIVACY.md).

## Languages

Built-in languages are English, Hindi, Hinglish, Bengali, Spanish, French, Arabic, and Chinese. You can add a translation as a text file in `~/.smart_organizer/lang/`; see the instructions at the top of [`smart_organizer_lang.py`](smart_organizer_lang.py).

## Technology and project structure

- **Organizer engine and CLI:** Python; core organization uses the standard library.
- **Desktop UI:** Python local web server and browser-based interface, with an optional classic Tk window.
- **Android:** Java activity and WebView, with the shared Python engine packaged using Chaquopy.
- **Desktop packaging:** PyInstaller, with platform-specific build scripts and installer configuration.
- **Release automation:** GitHub Actions builds desktop and Android artifacts and attaches checksums to releases.

```text
smart_organizer_v2.py       File organization engine and CLI
smart_organizer_ui.py       Local desktop web UI and API
smart_organizer_lang.py     Built-in translations and language loading
android/                    Android app and shared-engine packaging
packaging/                  Desktop build scripts, icons, and installers
docs/                       Project website and screenshots
.github/workflows/          Release build workflow
```

## Build from source

See [BUILDING.md](BUILDING.md) for platform build requirements, local build commands, release steps, Android APK signing, and GitHub Pages setup.

The desktop build scripts use Python 3.12. The Android workflow uses JDK 17, Gradle 8.13, and Python 3.13 for the Chaquopy engine.

## Contributing

Bug reports, reproducible issues, documentation improvements, and translations are welcome. Open an issue to describe a larger change before starting implementation, then submit a pull request with a clear summary and the checks you ran. Do not include personal files, credentials, API keys, or signing material in a contribution.

## License

No `LICENSE` file is currently included in this repository. Contact the repository owner before redistributing or incorporating the project into another work.

## FAQ

### Does the app permanently delete files?

No. Cleanup options move selected items to App Trash or a duplicates folder. Permanently emptying App Trash is a separate, explicit action.

### Does it organize files automatically?

Not by default. You choose the folder and options, then review a preview. Watch mode is available as an opt-in feature.

### Is an internet connection required?

No for normal organization with the installed app. Network access is only needed for optional features such as remote AI providers, helper-library installation, or AI translation.

### Can I use it without AI?

Yes. The ordinary organization features do not require AI, and AI suggestions are off by default.
