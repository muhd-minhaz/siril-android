# AGENTS.md — working on this repository

This file is for humans and AI agents contributing to the port. Read it before
changing code.

## What this is

A native Android port of Siril 1.4.5. Siril's C engine is compiled for
`arm64-v8a` and runs headlessly; Kotlin/Jetpack Compose provides the UI and
talks to the engine over JNI. Python scripting runs on a bundled CPython 3.14
with `sirilpy`, a pure-Python PyQt6 compatibility shim and a PySide6 facade
over that shim.

## Golden rules

- **GPLv3.** By contributing you agree to license your work under GPLv3.
- **Do not commit generated or vendored binaries.** `deps/` (≈2 GB),
  `android/app/src/main/jniLibs/`, `android/app/build/` and the generated
  `android/app/src/main/assets/python-*.zip` bundles are ignored.
  Git cannot take the dependency tree anyway: it contains files over GitHub's
  100 MB limit and LFS free storage is 1 GB. `python tools/fetch_deps.py`
  downloads it from Termux/OpenCV/PyPI with SHA-256 verification (see
  README.md); only the build scripts, package lists and source wheels are
  tracked under `deps/`. `python tools/fetch_deps.py assemble` rebuilds the
  `python-*.zip` assets (and jniLibs).
- **No absolute paths in tracked files.** Resolve the dependency root from
  `SIRIL_DEPS_ROOT` (CMake, `collect_libs.py` and `fetch_deps.py` already do).
- **Fix the environment, not individual scripts.** When a third-party script
  fails, prefer a general fix in `assets/pyqt6-shim/` or `assets/python-sirilpy/`
  over patching that script.
- The only supported ABI is `arm64-v8a`. Do not add `x86_64` conditionals
  without building its dependency set first.

## Layout

| Path | Purpose |
|---|---|
| `android/app/src/main/java/org/siril/android/` | Kotlin UI, controller, JNI wrapper |
| `android/app/src/main/cpp/` | JNI bridge, headless GUI stubs, CMake build |
| `android/app/src/main/assets/pyqt6-shim/PyQt6/` | Qt compatibility layer (`_shim.py`, `_compat.py`) |
| `android/app/src/main/assets/pyqt6-shim/PySide6/` | PySide6 facade over the PyQt6 shim, `shiboken6` stand-in and dist-info |
| `android/app/src/main/assets/python-sirilpy/` | Bundled `sirilpy` client |
| `siril/` | Patched Siril source (engine only; GUI sources stubbed) |
| `tools/` | Shim tests, script sweep, SONAME patching |

## Build

Prerequisites: JDK 17, Android SDK 35, NDK `27.2.12479018`, CMake 3.22.1, and
the dependency tree (default `<repo>/deps`, override with `SIRIL_DEPS_ROOT`).

```powershell
python tools/fetch_deps.py              # download Termux/OpenCV/CPython deps
python tools/fetch_deps.py --check      # verify a tree before blaming a build
python tools/fetch_deps.py native --run # build glib/cairo/libs + libsiril.so
python tools/fetch_deps.py assemble     # python-*.zip assets + jniLibs
python collect_libs.py                  # copy required .so files into jniLibs
python tools/patch_sonames.py           # unversioned DT_NEEDED/DT_SONAME in bundled libs
cd android
gradlew.bat assembleDebug               # or ./gradlew on Linux/macOS
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

`fetch_deps.py native --run` is the only step that needs Git Bash (meson for
GLib and cairo); it ends with `<deps>/build-siril/libsiril.so`, which
`collect_libs.py` reads. Re-run it whenever `siril/` changes.

Do not edit `android/app/src/main/jniLibs/` or `deps/` by hand; regenerate them.

## Tests

- `python tools/test_shim.py` — offline import/API check for the PyQt6 shim,
  PySide6 facade and `shiboken6` stand-in. Run it after any shim change; CI
  runs it too.
- `python tools/gui_probe.py --repo <siril-scripts>` — offline GUI probe: builds
  every script's widget tree against the shim with the real bundled `sirilpy`
  (transport stubbed) and reports `PASS`/`DEPS`/`TK`/`EXIT`/`HOSTPY`/`FAIL`.
  Needs `tools/probe-requirements.txt` installed; use the Python that has numpy
  (`py -3.14` here). Only `FAIL` is a shim regression; `DEPS` is the known
  package wall. Run it before touching `_shim.py`/`_compat.py` and after.
- `python tools/script_compat_sweep.py` — device sweep over a script
  repository (see SCRIPT_COMPAT.md). Requires a connected device.
- Kotlin/C++: no unit-test harness yet; verify by installing on a device and
  checking `adb logcat -s SirilNative:* QtGui:*`.

When a script fails because a package is missing, record the package. If it
has no Android/ARM64 build, it belongs in the fail-fast list in
`python-sirilpy/utility.py` rather than in per-script workarounds.

## Device testing

- Use a real arm64 phone (the reference device is a Xiaomi on Android 14).
- Widget tree dumps come from `uiautomator dump`; tap coordinates from there,
  not from screenshots.
- After editing the shim in the APK assets, either rebuild the APK or push
  `_shim.py`/`_compat.py` (and any `PySide6/` facade module) into the app's
  `files/python/lib/python3.14/site-packages/` and delete the corresponding
  `__pycache__`.
- Bump the Python extraction marker in `MainActivity.kt` (`.python_vNN` or
  `.python_extra_vN`) when packaged Python assets change in a way that must
  overwrite existing files.

## Workflow

- Keep `main` buildable. Use a branch and a PR for anything non-trivial.
- Add a dated section to `STATUS.md` for larger changes, including what was
  verified and on which device.
- Group commits by concern; avoid mixing UI, engine and shim changes.
- Never force-push shared branches.
