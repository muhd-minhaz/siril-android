# Siril for Android

A native Android port of [Siril](https://siril.org) 1.4.5, the open-source
astronomical image processor. The app runs the real Siril engine headlessly
through JNI and drives it from a Jetpack Compose interface designed for phones
in portrait and landscape.

This is a work-in-progress port, not a wrapper or a remote desktop: Siril's
C sources are compiled for `arm64-v8a`, and the UI talks to the engine through
a small JNI bridge.

> **License:** GPLv3. See [LICENSE.md](LICENSE.md). Siril itself is Copyright
> the Siril development team.

## Status

The app builds, installs and runs on Android 10+ phones (arm64-v8a). The
engine, the native UI, Siril `.ssf` scripting and Python scripting are all
functional. Remaining work is concentrated in third-party Python package
availability and some desktop-only GUI tools (see [Known limitations](#known-limitations)).

### Works today

- Siril 1.4.5 engine built from source (GUI sources replaced by headless
  stubs), driven via `processcommand` / `execute_script`.
- Image I/O and conversion (FITS, TIFF, PNG, JPEG), sequences, registration,
  stacking, save-as, undo/redo.
- Native Compose UI: image preview with fit/pan/zoom, double-tap to fit,
  crop handles, histograms, stretch tools, background extraction, star tools,
  preferences and menus.
- Docked dialogs in both orientations: processing dialogs dock right in
  landscape and to the bottom in portrait; live previews stay open while
  sliders move.
- Siril scripting: bundled `.ssf` scripts plus user scripts discovered from
  the scripts directory, with a script browser and downloader.
- Python 3.14 (Termux aarch64 build) with `sirilpy`, `numpy`, `scipy`,
  `onnxruntime`, `astropy`/`pyerfa`/`PyYAML`/`astropy-healpix`, `lz4`,
  `PyWavelets`, `Pillow`, `psutil`, `matplotlib`, `astroquery`, `asdf`/`gwcs`,
  `cryptography`/`cffi`, `smbprotocol`/`pyspnego`/`astrot3k-common`,
  `ssl`/TLS, `pip`, and a PyQt6 compatibility shim plus a PySide6 facade that
  let third-party Siril scripts open their real Qt GUIs (for example VeraLux,
  `Statistical_Stretch`, `NarrowbandNormalization`, CosmicClarity Denoise,
  `AstroT3kStack`, `AstroT3kAnnotate`, `Naztronomy-Mono_PP`).
- `QFileDialog` is bridged to a native Android file picker so Python scripts
  can browse the real filesystem.

See [SCRIPT_COMPAT.md](SCRIPT_COMPAT.md) for the on-device script
compatibility sweep and [STATUS.md](STATUS.md) for the development log.

## Repository layout

| Path | Contents |
|---|---|
| `android/` | Android app: Kotlin/Compose UI, JNI bridge, Gradle build |
| `android/app/src/main/cpp/` | JNI bridge, headless GUI stubs, native CMake build |
| `android/app/src/main/assets/pyqt6-shim/` | Pure-Python PyQt6 compatibility layer, PySide6 facade and `shiboken6` stand-in |
| `android/app/src/main/assets/python-sirilpy/` | Bundled `sirilpy` client |
| `android/app/src/main/assets/python-*.zip` | Generated CPython stdlib, site-packages, pip and extra wheels (ignored; see below) |
| `siril/` | Patched Siril 1.4.5 source tree |
| `deps/` | Dependency build scripts, package lists and toolchain files |
| `tools/` | Dependency fetcher, script sweep, shim tests, SONAME patching |

`deps/` binaries (about 2 GB: Termux packages, OpenCV SDK, prebuilt libs),
the generated `android/app/src/main/jniLibs/` and the generated
`android/app/src/main/assets/python-*.zip` bundles are **not** in git;
`python tools/fetch_deps.py` downloads the dependencies and
`python tools/fetch_deps.py assemble` rebuilds those assets. See
[CONTRIBUTING.md](CONTRIBUTING.md) before sending a pull request.

## Building

Current development environment is Windows 11 x64, but the Android project is
portable. Prerequisites:

- JDK 17
- Android SDK 35, NDK `27.2.12479018`, CMake 3.22.1
- Python 3.11+ on the host for the helper scripts
- The native dependency tree (see below)

### Native dependencies

The CMake build links against a prefix of Termux aarch64 libraries and headers
(glib/gtk3, GSL, FFTW, cfitsio, wcslib, cairo, libraw, libtiff, libjpeg,
libpng, exiv2, curl, lcms2, X11/xcb, harfbuzz/pango, …) plus the OpenCV Android
SDK 4.10.0. None of that is committed — about 2 GB of prebuilt binaries — so one
script downloads it from upstream and verifies every package against the
SHA-256 in the checked-in Termux indexes:

```powershell
python tools/fetch_deps.py             # download deps/arm64-v8a, python, opencv
python tools/fetch_deps.py --check     # confirm the tree is complete
```

Stages can be run on their own (`termux`, `x11`, `python`, `manylinux`,
`opencv`, `wheels`, `pipwheel`); `--refresh-index` pulls the current Termux
indexes, `--offline` works from what is already cached in `deps/downloads/`.
Downloads are checksum-verified on every run, so an interrupted fetch is safe
to repeat.

The dependency root defaults to `<repo>/deps`. To keep it elsewhere (for
example a faster disk), set `SIRIL_DEPS_ROOT`; `fetch_deps.py`,
`collect_libs.py` and the CMake build all read it:

```powershell
$env:SIRIL_DEPS_ROOT = "D:\sirildeps"
python tools/fetch_deps.py
```

A few libraries are compiled locally rather than downloaded (their Termux
builds assume a different sysroot), and the engine itself is built out of tree
into `<deps>/build-siril`:

```powershell
python tools/fetch_deps.py native --run
```

That needs Git Bash with `meson` and `ninja` (`python -m pip install meson`),
the NDK and CMake from the SDK, and it finishes with
`<deps>/build-siril/libsiril.so`. Every path comes from `ANDROID_HOME`,
`ANDROID_NDK_HOME` and `SIRIL_DEPS_ROOT` (`deps/env.sh` and `deps/env.ps1`), so
no script needs editing. Re-run it whenever `siril/` sources change.

Then package everything the APK needs:

```powershell
python tools/fetch_deps.py assemble    # python-*.zip assets + CPython jniLibs
python collect_libs.py                 # dependency .so files from the prefix
python tools/patch_sonames.py          # unversioned DT_NEEDED/DT_SONAME in bundled libs
```

### Build and install

```powershell
cd android
.\gradlew.bat assembleDebug
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

The APK is roughly 225 MB and is debug-signed.

## Python runtime

CPython 3.14 comes from Termux and is bundled as `libpython3.14.so` plus the
launcher. The standard library, site-packages (numpy, scipy, onnxruntime,
Pillow, psutil, matplotlib, astropy/pyerfa/PyYAML/astropy-healpix, lz4,
PyWavelets, cryptography, requests, astroquery/asdf, smbprotocol/pyspnego,
astrot3k-common, qtpy/qt-themes and the pure-Python helpers) and pip
ship as zip assets and are extracted into the app's private storage on first
launch (the extraction is versioned with a marker file, so app updates refresh
them).

Compiled packages come from two sources: Termux debs for numpy, scipy,
onnxruntime, Pillow, psutil, matplotlib (with contourpy, kiwisolver and
qhull) and cryptography (with its Rust bindings), and PyPI aarch64 manylinux
wheels for astropy, pyerfa, PyYAML, astropy-healpix, lz4, PyWavelets and
cffi (with embedded libffi for cryptography).
`tools/patch_manylinux.py` rewrites the manylinux ELF objects in place (bionic
SONAMEs, unversioned symbols and a `libpy.so` glibc compatibility shim built
from `android/app/src/main/cpp/glibc_compat.c`, relocating `.dynstr` when a
wheel has no spare bytes), so the unmodified wheels load on Android. Python
3.14 links OpenSSL 4 while the engine and libcurl need OpenSSL 3, so both are
shipped side by side: `libssl.so`/`libcrypto.so` are OpenSSL 3 and the Python
extension modules use `libssl4.so`/`libcrypto4.so`.

Bundled extension modules have their `DT_NEEDED` and `DT_SONAME` entries
rewritten to unversioned names by `tools/patch_sonames.py`, which is what makes
`ssl`, `_hashlib`, `pip`, Pillow's codecs and HTTPS requests work inside the
APK.

## Known limitations

- **Third-party dependency wheels.** Packages without Android/ARM64 builds
  cannot be installed by scripts: `cv2` (OpenCV), `numba`, `scikit-image`,
  `imagecodecs`, `sep`, `spandrel`/`torch`, `pandas`,
  `pydantic-core` (and therefore `google-genai`), `vispy` and `GaiaXPy`.
  Scripts that need them fail fast with an actionable message. `astropy`,
  `Pillow`, `psutil`, `matplotlib`, `astroquery`, `asdf`/`gwcs`, `lz4`,
  `PyWavelets`, `cryptography`/`cffi`, `smbprotocol`/`pyspnego`,
  `astrot3k-common`, pure-Python helpers, `qtpy`/`qt-themes`, PyQt6 and the
  PySide6 facade are bundled, but scripts that also require OpenCV, a compiled
  scientific package or a desktop-only helper binary remain blocked. This is
  the main reason some popular scripts (RC-Astro tools, VeraLux Curves/Nox,
  the SyQon torch tools) do not run yet.
- **x86_64 ABI** is not built; only `arm64-v8a` is packaged.
- **Video** (FFMS2/FFmpeg) and git integration are disabled.
- **Custom Qt painting.** Scripts that draw with `QPainter.paintEvent` or
  rely on `QGraphicsView` interactions are rendered as images only;
  mouse/keyboard interaction inside those custom widgets is not replayed.
- **StarNet** has no public ONNX model yet, and external executables cannot
  run from app storage on Android 10+.
- Some desktop-only tools are still simplified: manual registration,
  comet/star picking, plot data export, aberration inspector, full
  astrometry index workflow.

## Contributing

Bug reports and pull requests are welcome once the repository is public.
Please keep the engine portable (no absolute paths), add a note to
`STATUS.md` for larger changes, and run `tools/test_shim.py` after touching
the PyQt6 shim.
