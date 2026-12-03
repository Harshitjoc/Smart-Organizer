# Third-party components bundled in the installers

| Component | Use | License |
|---|---|---|
| Python | runtime | PSF License |
| PyInstaller | packaging (bootloader) | GPL-2.0 **with exception** allowing any license for the packaged app |
| Pillow | photo EXIF | HPND (permissive) |
| pypdf | reading PDF text | BSD-3-Clause |
| mutagen | music tags | **GPL-2.0-or-later** |
<<<<<<< HEAD
| Chaquopy (Android app only) | Python runtime for Android | MIT |
=======
>>>>>>> 99fa898086ecbf98970e17942057a35749fe7f78

> Note: mutagen is GPL. Shipping it inside the installer means the distributed program as a whole must be offered under
> GPL-compatible terms (and source made available). If you want a different license, remove mutagen from
> `packaging/build_*` and `smart_organizer.spec` - the app then falls back to its built-in ID3v1 reader. This is a
> general note, not legal advice.
