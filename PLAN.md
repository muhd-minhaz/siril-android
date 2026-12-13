# Plan: Port Siril to Android (x64 / arm64)

> Status: **DRAFT for review** �?" no code changes yet.
> Source tree used: `C:\Users\Minhaz\Documents\Default Project\tools\siril_src\siril-1.4.5`
> Working dir: `E:\Siril Android Port`

---

## 1. Goal

Ship Siril (astronomical image processor, v1.4.5) as an Android application that
runs natively on **64-bit Android phones**, primarily **x86_64 ("x64")** and
**arm64-v8a**, instead of only desktop Linux/Windows/macOS.

Deliverable: an installable APK/AAB with Siril's processing engine available on
device, driven by an Android UI, with the same file formats and command set as
desktop Siril where feasible.

---

## 2. Hard constraints discovered

- **No GTK on Android.** Siril's entire `src/gui/` (GTK3 + gtksourceview4) cannot
  run. The GUI layer must be replaced by a Kotlin/Compose (or Qt) Android UI.
- **No meson/ninja on the build host** (`meson`, `ninja` not installed). Build
  must use **CMake + NDK** (as the existing "Astro Stacker" project does) or
  install meson into the venv.
- **No OpenCV prebuilt for Android in the tree.** Siril requires OpenCV >= 4.2
  (core, imgproc, calib3d/geometry, stitching). Must build OpenCV for Android
  ABIs or use the OpenCV Android SDK.
- **Python runtime.** Siril embeds/uses Python >= 3.9 for scripts. Android has
  no system Python; must bundle (e.g. Chaquopy or python-for-android) or drop
  script support in v1.
- **Storage/permissions.** Android 11+ scoped storage; large RAW/FITS/sequence
  files; need SAF + MediaStore + foreground service + wake lock (as Astro
  Stacker already does).
- **Memory/thermals.** Siril allocates large float buffers; 8 GB phones OK but
  need tiling and `largeHeap`.

---

## 3. Strategy (recommended)

**Headless engine + new Android UI**, not a literal GTK port.

- Reuse Siril's **command processor** (`processcommand`, `execute_script`,
  `execute_command`) as the API boundary. The Android UI generates Siril
  commands and feeds them to the engine; results/logs come back via callbacks.
  This avoids rewriting every algorithm and keeps parity with desktop.
- Build `libsiril.so` (shared) for Android from the non-GUI sources, dropping
  `src/gui/*`, `src/livestacking/gui.c`, and the GTK resource compilation.
- Replace `main()`/`main-cli.c` activation with a JNI entry point that:
  1. calls `global_initialization()` + `checkinitfile()`,
  2. sets working dir to an app-private/SAF-backed path,
  3. exposes `runCommand(String)`, `runScript(String)`, `cancel()`,
  4. streams log lines to Kotlin via a registered callback.
- Android UI = Kotlin + Jetpack Compose, mirroring Astro Stacker's structure
  (`MainActivity`, `NativeBridge`, foreground `StackService`).

This is the only route that fits months, not years. A full GUI rewrite of
~70 GTK files is out of scope for v1.

---

## 4. Target ABIs & SDK

- ABIs: **`x86_64`** (x64 phones / emulators) **and** `arm64-v8a`.
  (Keep Astro Stacker's arm64-only stance revisited; user explicitly wants x64.)
- `minSdk = 29`, `targetSdk = 35`, `compileSdk = 35`.
- NDK 27.2.12479018, CMake 3.22.1, Gradle 8.9, JDK 17 (reuse existing).

---

## 5. Dependency matrix (build for Android)

### Mandatory (must build for both ABIs)
| Dep | Source | Notes |
|---|---|---|
| glib-2.0, gio-2.0 (unix) | glib | Core; disable gobject-introspection |
| gsl | GNU Scientific Lib | PSF, hist, background |
| lcms2 >= 2.14 | Little CMS | Color management |
| wcslib >= 7.12 | subproject (cmake) | Astrometry |
| fftw3f (+threads/omp) | fftw | Fourier transforms |
| cfitsio | cfitsio | FITS I/O |
| cairo | cairo | (used by gui/plot; check if non-gui needs it) |
| kplot | subproject | Plotting |
| OpenCV >= 4.2 | OpenCV Android SDK / build | Registration, transforms |
| librtprocess | subproject (cmake) | RAW processing |
| htmesh | subproject (cmake) | Healpix mesh |
| healpix_cxx >= 3.83 | subproject | Healpix |
| yyjson >= 0.10 | subproject | JSON/metadata |

### Optional (disable in v1 to shrink scope; re-enable later)
exiv2, libraw, libtiff, libjpeg, libjxl, libpng, libheif, libXISF, libgit2,
ffms2, ffmpeg, libcurl, gtksourceview (GUI-only, drop), criterion (tests).

### Recommended v1 subset
Keep: **libraw, libtiff, libjpeg, libpng, exiv2 (thumbnails)**, drop video
(ffms2/ffmpeg), drop git sync, drop heif/jxl/xisf unless needed, keep curl for
catalogues (or disable offline).

### Drop entirely on Android
gtk+-3.0, gtksourceview-4 (GUI), dbghelp (Windows), python GUI (tk).

---

## 6. Build system plan

1. **Install meson + ninja** into the existing Python venv (or use pip) so the
   Siril meson build can run with a cross file. *Or* write a `CMakeLists.txt`
   that compiles Siril sources directly with NDK, mirroring Astro Stacker.
   - Meson cross-compilation is better for dependency resolution but needs
     every dep installed for the target. On Windows this is painful.
   - **Recommended: hybrid.** Build dependencies with their own build systems
     (autotools/cmake/meson) using NDK toolchain files, install into a
     `deps/<abi>/` prefix, then compile Siril with a hand-written
     `CMakeLists.txt` against those prefixes. This matches the Astro Stacker
     workflow and Gradle's `externalNativeBuild`.
2. Create `android/` project skeleton copied from Astro Stacker, with
   `app/src/main/cpp/CMakeLists.txt` listing Siril `src_files` (minus GUI).
3. Generate `config.h` via a small script (instead of meson's
   `configure_file`) with the right `HAVE_*` macros for the chosen subset.
4. Generate `git-version.h` from the tarball (static version string).
5. Add `src/main/java/...` Kotlin UI + JNI bridge.

---

## 7. Phases & milestones

### Phase 0 �?" Feasibility (1-2 weeks)
- M0.1: Install meson+ninja in venv; verify `meson setup` of Siril on host
  (Windows, MSYS2 or Linux via WSL if available) to learn config.h values.
- M0.2: Confirm which source files compile without GTK (remove gui/* and
  adjust includes). Produce a "headless siril" source list.
- M0.3: Decide Python strategy (drop scripts v1 vs bundle Chaquopy).
- Deliverable: `config.h` template + trimmed source list + dependency list.

### Phase 1 �?" Dependencies for Android (3-6 weeks)
- Build each mandatory dep for `x86_64` and `arm64-v8a` using NDK toolchain,
  install into `deps/<abi>/`.
- OpenCV: use OpenCV Android SDK prebuilt (4.x) for both ABIs.
- Deliverable: `deps/` tree + a CMake toolchain file.

### Phase 2 �?" Native library (2-4 weeks)
- Write `CMakeLists.txt` compiling Siril core (non-GUI) into `libsiril.so`.
- Provide `jni_bridge.cpp` with init/runCommand/runScript/cancel/logCallback.
- Handle paths, locale, OpenMP thread count, FFTW init.
- Build `siril-cli`-equivalent as a test binary runnable via `adb shell`.
- Deliverable: `lib/.../libsiril.so` + `siril-cli` android binary; M1 parity
  test on device (run a known script, compare output to desktop).

### Phase 3 �?" Android app shell (2-4 weeks)
- Kotlin + Compose UI: project/file browser, command console, log view,
  progress, image preview, export/share (reuse Astro Stacker patterns).
- Foreground service + wake lock for long stacks.
- SAF import/export; MediaStore for outputs.
- Deliverable: installable APK that can run Siril commands and show results.

### Phase 4 �?" Feature parity & polish (4-8 weeks)
- Image viewer (FITS/TIFF/JPEG/PNG) with zoom/pan.
- Sequence handling, stacking UI, registration preview.
- Optional deps re-enabled (TIFF/JPEG/PNG writers already in Siril).
- Python scripts (if bundled).
- Performance/thermal tuning, memory profiling.

### Phase 5 �?" Release
- Signing, privacy policy, store assets, on-device validation on x64 phone
  and arm64 device.

---

## 8. Minimum Viable Port (MVP) recommendation

To keep the first release achievable, ship v1 with:
- Siril **command console** + script runner (headless) over files in app
  storage / SAF.
- Core image/sequence processing commands (convert, preprocess, register,
  stack, filter) �?" everything already in the non-GUI engine.
- Export to FITS/TIFF/JPEG/PNG.
- **No** GUI widgets ported (histogram, plot, interactive registration
  preview) in v1; those remain desktop-only until Phase 4.
- **No** Python scripts in v1 unless Chaquopy proves easy.

This matches what Astro Stacker validated: a native engine driven by a thin UI.

---

## 9. Risks

1. **GTK coupling.** Some "core" code may call GTK/GLib UI helpers; need
   audit. `src/gui` separation is mostly clean but `progress_and_log.c` and
   `siril_log` are used by core.
2. **OpenCV Android.** Siril needs specific modules; OpenCV Android SDK 4.x
   may differ in available modules. Verify `opencv2/opencv_modules.hpp`
   symbols.
3. **FFTW threading on Android.** OpenMP availability in NDK; may need
   pthreads variant.
4. **Python.** Bundling CPython for Android is heavy (~30 MB + packages).
   Recommend deferring.
5. **Memory.** Siril's in-memory image handling for large FITS; need tiling
   and `largeHeap=true`.
6. **File paths with spaces/unicode.** SAF URIs must be materialized to
   app-private files before passing to Siril.
7. **License compliance.** Siril is GPL-3.0-or-later; Android app must comply
   (source availability, third-party licenses). Astro Stacker used LibRaw (CDDL)
   carefully �?" same care needed here.

---

## 10. Locked decisions (from user)

1. **Full Siril** (all commands) — not a subset.
2. **Python script support** required on mobile.
3. **Physical device available:** Poco X5 Pro (Snapdragon 778G, 8 GB, 256 GB,
   Android 14, arm64-v8a). x64 = emulators / secondary. ABI priority:
   arm64-v8a first, then x86_64.
4. **GUI like original Siril**, adapted for mobile screens (not console-only).
5. **New project** in `E:\Siril Android Port` (keep Astro Stacker untouched).

## 11. Immediate next step (in progress)

Create the Android project skeleton in `E:\Siril Android Port\android` copied
from Astro Stacker, add a `deps/` directory, and start Phase 0 by producing a
trimmed, GTK-free source list and a `config.h` template. Native builds will
follow once disk space is freed (C: is currently ~99% full).
