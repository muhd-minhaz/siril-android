# `deps/` — native dependency tree

Git tracks only the small text files here (build scripts, toolchain files,
package lists). Everything the build actually links against is downloaded:

```powershell
python tools/bootstrap.py            # restores the deps-v1 release asset
python tools/bootstrap.py --check    # verifies an existing tree
```

## What is tracked

| File | Purpose |
|---|---|
| `android-arm64.cmake` | CMake toolchain file for the NDK build |
| `android-arm64.meson.ini` | Meson cross file for meson-based libraries |
| `native-meson.ini` | Native (host) meson file used to build tools |
| `termux_fetch.sh`, `termux_fetch_x11.sh` | Download the Termux aarch64 packages |
| `build_*.sh`, `build_*.ps1` | Build glib/gtk3, cairo, GSL, zlib, ... for ARM64 |
| `termux-Packages*.txt` | Exact Termux package set (reproducible rebuilds) |
| `apk-list.txt` | Debian packages pulled from the X11/Termux repos |
| `env.sh`, `fix_symlinks.sh`, `test_cc.sh` | Helper scripts used by the build |
| `missing-symbols.txt`, `stub-functions.txt` | Symbol workarounds for the headless build |
| `pure-wheels/` | Source wheels for the pure-Python packages in `python-extra.zip` |

## What the release asset adds

`arm64-v8a/`, `python/`, `python-extra/`, `python-pip/`, `termux/`,
`termux-x11/`, `opencv/` and `src/` — roughly 1.7 GB after extraction (804 MB
compressed). Restoring it also recreates `python-extra/`, which
`tools/build_python_extra.py` packages into the APK's `python-extra.zip`.

The archive is built to be buildable, not complete: x86/x86_64 OpenCV
binaries, the duplicate `opencv-android-sdk.zip`, `build-siril/` output and
logs are excluded. Only `arm64-v8a` is supported.

## Why not in git

The tree contains 19,700 files, one of which is 292 MB. GitHub rejects files
over 100 MB, and LFS free storage is 1 GB, so committing the binaries would
either fail or force every contributor to fetch ~2 GB before working. Tracked
text plus a verified release download gives the same result with a 15 MB clone.
