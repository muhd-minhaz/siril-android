# deps/ - native dependency tree

Git tracks only the small text files here: build scripts, toolchain files,
package lists and the pure-Python wheels. Everything the build actually links
against is downloaded from upstream by one script:

```powershell
python tools/fetch_deps.py            # download everything into deps/
python tools/fetch_deps.py --check    # verify an existing tree
```

## What is tracked

| File | Purpose |
|---|---|
| `android-arm64.cmake` | CMake toolchain file for the NDK build |
| `android-arm64.meson.ini.in` | Meson cross file template; `deps/env.sh` renders it to `android-arm64.meson.ini` (git-ignored) from the environment |
| `native-meson.ini` | Native (host) meson file used to build tools |
| `packages-termux.txt` | Termux packages that make up `deps/arm64-v8a` |
| `packages-termux-x11.txt` | Additional packages from the Termux X11 repo (GTK3) |
| `packages-python.txt` | Termux packages that make up `deps/python` |
| `termux-Packages.txt`, `termux-x11-Packages.txt` | Checked-in copies of the Termux package indexes (filename + SHA-256 per package) |
| `termux_Packages-x86_64.txt` | The x86_64 index, kept for a future ABI |
| `termux_fetch.sh`, `termux_fetch_x11.sh` | Original hand-written fetchers, kept for reference |
| `build_*.sh`, `build_*.ps1` | Build glib/gtk3, cairo and the CMake library set for ARM64 |
| `apk-list.txt` | Debian packages pulled from the X11/Termux repos |
| `env.sh`, `env.ps1` | Resolve NDK/SDK and the dependency root from the environment (no paths hard-coded) |
| `fix_symlinks.sh`, `test_cc.sh` | Helper scripts used by the native build |
| `missing-symbols.txt`, `stub-functions.txt` | Symbol workarounds for the headless build |
| `pure-wheels/` | Wheels for the pure-Python packages shipped in `python-extra.zip` |

## What gets downloaded

| Stage | Lands in | Source |
|---|---|---|
| `termux` | `arm64-v8a/{lib,include,share}` | Termux aarch64 `.deb` packages |
| `x11` | same prefix | Termux X11 repo (GTK3, X extensions) |
| `python` | `python/` | Termux CPython 3.14, numpy, plus `site-fixed/` assembled here |
| `opencv` | `opencv/OpenCV-android-sdk` | OpenCV 4.10.0 Android SDK (arm64 only) |
| `wheels`, `pipwheel` | `pure-wheels/`, `python/pipwheel` | PyPI |

Every `.deb` is verified against the SHA-256 in the checked-in index and cached
in `deps/downloads/`, so an interrupted run just resumes.

Three groups are compiled locally instead of downloaded (their Termux builds
assume a different sysroot): GLib/GTK3 via `build_glib.sh`, cairo/pixman via
`build_cairo.sh`, and the CMake library set via `build_cmake_libs.ps1`. The
engine itself is built out of tree into `build-siril/`:

```powershell
python tools/fetch_deps.py native --run     # all of the above, then libsiril.so
```

`deps/build-siril/libsiril.so` is what `collect_libs.py` reads, so the engine
build comes before packaging and before Gradle.

## Why not in git

The full tree is about 2 GB in 19,700 files, one of them a 292 MB archive.
GitHub rejects files over 100 MB, and the free LFS quota (1 GB) does not cover
it, so committing the binaries would either fail or force every contributor to
fetch 2 GB before working. A ~78 MB clone plus `tools/fetch_deps.py` gives the
same result, with checksums, and nothing large in history.
