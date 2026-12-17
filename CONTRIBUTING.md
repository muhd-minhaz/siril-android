# Contributing to Siril for Android

Thanks for helping. This is a port of [Siril](https://siril.org) 1.4.5 to
64-bit Android: Siril's C engine is compiled for `arm64-v8a` and runs headlessly
behind a Jetpack Compose UI, with Python scripting on a bundled CPython 3.14.

By contributing you agree to license your work under **GPLv3** (see
[LICENSE.md](LICENSE.md)). Please also read [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

`AGENTS.md` is the detailed engineering guide (invariants, layout, device
workflow, golden rules). Read it if you are changing the shim, JNI bridge or
build. This file is the short version for getting set up and landing a PR.

## Quick start

Prerequisites: JDK 17, Android SDK 35, NDK `27.2.12479018`, CMake 3.22.1,
Python 3.11+ on the host, and a phone on Android 10+ (`arm64-v8a` — the only
supported ABI). The native library step also needs Git Bash and
`python -m pip install meson ninja`. Paths are read from `ANDROID_HOME`,
`ANDROID_NDK_HOME` and `SIRIL_DEPS_ROOT` (`deps/env.sh`, `deps/env.ps1`), so no
script has to be edited.

```powershell
git clone https://github.com/muhd-minhaz/siril-android
cd siril-android

python tools/fetch_deps.py          # ~2 GB of Termux/OpenCV/CPython deps
python tools/fetch_deps.py native --run   # builds deps/build-siril/libsiril.so
python tools/fetch_deps.py assemble       # python-*.zip assets + jniLibs
python collect_libs.py                    # dependency .so files
python tools/patch_sonames.py             # unversioned DT_NEEDED in bundled libs
cd android
.\gradlew.bat assembleDebug
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

`python tools/fetch_deps.py --check` verifies the tree in a second if a build
fails in a strange way. Everything it downloads is checked against the SHA-256
in the checked-in Termux indexes, and cached in `deps/downloads/`.

Set `SIRIL_DEPS_ROOT` to keep the 2 GB out of the checkout; the fetcher,
`collect_libs.py` and CMake all honour it. A fresh clone needs no environment
variables: the defaults are `<repo>/deps` and the Android SDK/NDK on your
machine, and every build script resolves its paths from `ANDROID_HOME`,
`ANDROID_NDK_HOME` and `SIRIL_DEPS_ROOT`.

## Before you open a pull request

- Branch from `main`, one concern per PR. Don't mix UI, engine and shim changes.
- Keep `main` buildable — CI runs the Python checks but **not** Gradle, so a
  Kotlin/C++ change must be built and installed locally.
- Run the Python tests that CI runs, plus the offline GUI probe if you touched
  the shim:

  ```powershell
  python tools/test_shim.py
  py -3.14 tools/gui_probe.py --repo <checkout of a siril-scripts repo>
  ```

  `tools/test_shim.py` is fast and runs on any Python 3.11+. The probe needs
  the packages in `tools/probe-requirements.txt`; use the interpreter that has
  numpy.
- Add a dated section to `STATUS.md` for anything larger than a fix, saying
  what you verified and on which device.
- Update `SCRIPT_COMPAT.md` when a script starts or stops working.

CI (`pyqt6-shim`) must be green; the repo requires a pull request with the
branch up to date with `main`. Review is requested automatically.

## Where to work

| Area | Path | Notes |
|---|---|---|
| UI (Compose) | `android/app/src/main/java/org/siril/android/` | portrait and landscape both matter |
| JNI bridge, engine glue | `android/app/src/main/cpp/` | keep the Kotlin wrapper in sync |
| PyQt6 shim | `android/app/src/main/assets/pyqt6-shim/` | fix the shim, not individual scripts |
| Bundled `sirilpy` | `android/app/src/main/assets/python-sirilpy/` | |
| Engine patches | `siril/` | keep patches minimal and documented |
| Tooling | `tools/` | |

Golden rule from `AGENTS.md`: when a third-party script fails, prefer a general
fix in the shim or `python-sirilpy` over patching that script. If a package has
no Android/ARM64 build, add it to the fail-fast list in
`python-sirilpy/utility.py` instead of working around it.

## Good first issues

- Teach `tools/gui_probe.py` to render each script's widget tree to an image,
  so layout regressions are visible in CI.
- Add a Gradle build job: the dependency tree is downloaded by
  `tools/fetch_deps.py`, so a runner could cache it and actually compile the
  app on every PR.
- `QPainter`/`paintEvent` widgets are currently no-ops. Several scripts draw
  their whole UI; a minimal raster backend would unlock them.
- Tk-only scripts cannot run on Android. A small "this script needs tkinter"
  message in the script browser would be better than a silent failure.

## Reporting bugs

Use the issue templates. For script problems, include the script name, the
verdict from `tools/gui_probe.py` or `SCRIPT_COMPAT.md`, and the `adb logcat -s
SirilNative:* QtGui:*` lines. Please don't paste entire logs — trim to the
traceback.
