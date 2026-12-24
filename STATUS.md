# Status / handoff notes

Last session: 2026-11-12. Device disconnected on request; engine and GUI
verified on the Poco X5 Pro before disconnecting.

## Verified on device (Poco X5 Pro, Android 14, arm64-v8a)

- `libsiril.so` loads and headless init completes:
  `Welcome to siril 1.4.5 for linux (aarch64)`, file types listed, CWD set.
- OpenMP enabled through NDK `libomp.so`: `Parallel processing enabled:
  using 8 logical processors.` (was 1 before).
- Command execution via JNI works: `help` prints the full command list.
- Script execution works, e.g.:
  ```
  requires 1.4.0
  load /data/local/tmp/test.fits
  stat
  autostretch
  crop 10 10 100 100
  savejpg /data/user/0/org.siril.android/files/out 90
  save /data/user/0/org.siril.android/files/out.fits
  ```
  All commands succeed; JPG and FITS are written to app storage.
- Image preview bridge works: `getPreview()` returns a downsampled ARGB
  bitmap; verified visually (100x100 crop rendered in the app).
- Note: Siril scripts require a `requires <version>` line at the top; without
  it the script stops at the first command (by design).

## Current UI

- Compose screen: preview pane, image info, command field + Run, built-in
  script chips, scrolling console log, Open (SAF multi-file import) and
  Refresh buttons.
- Assets: `siril-data/*.csv` and `siril-scripts/*.ssf` are copied to
  `filesDir` on first launch (marker `.assets_v2`).
- Test hooks (debug only): launch with
  `--es cmd "<command>"` or `--es script <path>`.

## Work in progress when the session ended

Enabling JXL / XISF / HEIF image formats. Changes already made:
- `config.h`: `HAVE_LIBJXL`, `HAVE_LIBJXL_THREADS`, `HAVE_LIBXISF`,
  `HAVE_LIBHEIF` set to 1.
- `CMakeLists.txt`: links `libjxl.so`, `libjxl_threads.so`, `libXISF.so`,
  `libheif.so`.
- Termux packages fetched into `E:\sirildeps\arm64-v8a`: libjxl, libxisf,
  libheif, libde265, libaom, libdav1d, librav1e, libx264, libx265, highway,
  giflib.

A standalone native build (`E:\sirildeps\build-siril`) has now completed
successfully: `[147/147] Linking CXX shared library libsiril.so`, no errors.
The bundle was then refreshed:

- `collect_libs.py` -> `copied 87 libraries`
- `unversion_elf.py` -> `0 renamed` (already unversioned)
- `check_needed.py` -> `All NEEDED libraries resolve within the bundle
  (plus platform libs)`

The APK was rebuilt and verified on device (2026-11-14):

```
Supported file types: BMP, PIC, PGM/PPM, RAW, FITS-CFA, SER, TIFF, XISF,
JPG, JPEG XL, PNG, HEIF, AVIF
```

Verified end to end with scripts:

- HEIF: loaded a multi-image `.heic` (takes the primary image; 1280x854 RGB)
- AVIF: loaded a `.avif` (403x302 RGB)
- JPEG XL: `savejxl` then `load` round-trip (256x256, 16-bit)
- XISF: generated with the Python `xisf` package, loaded and `stat`-ed

Two fixes were needed for this:

1. `libsiril.so` was linked against `libheif.so.1` while the APK only carries
   `libheif.so`; the dependency prefix was unversioned with
   `unversion_elf.py` so the link now emits `libheif.so`.
2. Prebuilt Termux `libXISF.so` references `__hash_memory`, which NDK r27's
   `libc++_shared.so` no longer exports. `jni_bridge.cpp` now provides a
   deterministic FNV-1a implementation of that symbol.
3. `read_single_image()` was called with `allow_dialogs=TRUE`; in headless
   mode HEIF loading tried to open a GTK chooser dialog and aborted. It now
   passes `!com.headless`, so headless loads pick the primary image.

Note: XISF is read-only in Siril; HEIF/AVIF writing is only reachable through
the GUI save dialog, not a CLI command in this version.

## End-to-end UI workflow verified (2026-11-15)

Real 3-frame FITS sequence (`files/work/light_00001..3.fits`), driven only
through the Compose UI in landscape:

1. Conversion tab lists the working-directory images (Source list), with
   Add/Remove/Clear/Refresh.
2. `Convert` produced `converted_.seq` plus `converted_00001..3.fit` symlinks.
   Siril names the sequence `converted_` (normalize_seqname adds `_`), and on
   POSIX FITS->FITS conversion always creates symlinks in
   `symlink_uniq_file()`, whatever the Symbolic Link checkbox says.
3. Stacking tab `Start stacking` produced `converted_stacked.fit`; the result
   is loaded automatically and the preview shows `256 x 256, mono`.

Implementation changes made for this:

- Conversion now mirrors `gui/conversion.c initialize_convert()` instead of the
  CLI `convert` command. New JNI entry point
  `NativeBridge.convertFiles(files[], destroot, start, outputType, debayer,
  makeLink)`: it fills `_convert_data` with the explicit file list, starts
  `convert_thread_worker` and waits for `get_thread_run()` like
  `processcommand(..., TRUE)`. The CLI command scans the whole CWD, so a second
  run picked up its own output symlinks and produced self-referencing links.
- `SirilController.refreshWorkFiles()` scans the working directory for image
  files and skips frames that belong to an existing `.seq` (prefix + digits).
  Called at init, after import, after conversion.
- Each control-centre tab now keeps its own `ScrollState`
  (`remember(selectedTab) { ScrollState(0) }`), so switching tabs no longer
  inherits the previous scroll offset.
- Stacking appends `load <sequence>stacked.fit` (or `<out>.fit`) so the result
  appears in the image pane, like the desktop does.

Note for landscape testing: `adb shell input swipe` with 300-400 ms and a
start point on a label/blank area scrolls reliably; very slow drags and swipes
starting on a checkbox/text-field row are often swallowed.

## Dialogs ported (2026-11-16)

First Gtk dialogs reimplemented in Compose (`ui/SirilDialogs.kt`):

- **Statistics** (`StatWindow.ui`) — opens from Processing -> Image Analysis ->
  Statistics, runs `stat`, prints the real per-layer statistics. The
  "Normalized Real [0, 1]" checkbox divides the displayed values by 65535;
  "Per CFA channel" re-runs with `-cfa`. "Execute" re-runs.
- **FITS Header** (`keywords_dialog.ui`) — read-only `dumpheader` output.
- **Information** (`file_information_dialog.ui`) — focal length, pixel size
  X/Y, binning combo (1x1..4x4, 1x2, 1x3), "Real pixel size" (= `binning_update`),
  computed sampling (`RADCONV / focal * pixel`) and "Save as default values".
  Values are read/written through new JNI entry points
  `getCameraInfo`/`setCameraInfo`/`saveCameraDefaults`/`clearCameraInfo`, which
  touch `gfit.keywords` exactly like the desktop callbacks, so edits end up in
  the saved FITS header.
- **Asinh Transformation** (`asinh_dialog.ui`) — stretch factor (1..100) and
  black point (0..0.2) sliders, "Preview" toggle, "Human-weighted luminance",
  clip-mode combo (Clip / Rescale / RGB Blend / Global Rescale), Reset/Apply/
  Cancel. Slider changes update the image live through a non-destructive
  preview (see below); Apply re-runs the real `asinh [-human] <stretch>
  [<offset>] -clipmode=<mode>` command so undo and statistics stay correct.
- **About Siril**, and a generic `NotPortedDialog` placeholder for everything
  else in the menus.

`runCommandCapture(cmd)` in JNI now also strips the command processor's
"Running command:" echo before handing the text to a dialog.

### Floating, compact dialogs (2026-11-16, late)

Dialogs are no longer near-full-screen modal windows. `SirilDialogFrame` is a
`Popup` (no scrim, no dimming) that:

- is 372 dp wide (540 dp for wide dialogs such as Statistics / FITS Header)
  and wraps its content, capped at 66% of the screen height in landscape and
  60% in portrait, so the image always remains visible;
- docks to the right edge in landscape (image on the left) and to the bottom
  in portrait;
- can be dragged by its title bar and collapsed with the "—" button;
- has no dismiss-on-outside-click, so taps on the image do not close it.

### Immersive full-screen UI (2026-11-16, late)

`MainActivity.enterImmersiveMode()` sets `decorFitsSystemWindows=false` and
hides the status bar plus navigation bar / gesture hint with
`BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE`; bars are re-hidden on focus loss
(rotation, returning from a dialog). Only the display-cutout inset is kept, so
the punch-hole camera is not covered. `FLAG_KEEP_SCREEN_ON` is set while the
activity is visible.

### Touch adaptations (2026-11-16, late)

- `ui/Widgets.kt`: `CompactSlider`, a 22 dp slider that accepts taps and drags
  anywhere on its track (Material's Slider forces a 48 dp touch target that
  does not fit the desktop-dense toolbars).
- Image canvas: one-finger drag pans, pinch zooms, double-tap resets to fit;
  `+ / − / Fit / 1:1` buttons still work.
- Menus: 13 sp rows, submenu chevrons, a real "← parent" back row, scrolling
  long pages, larger header buttons; CWD/LiveStack/undo/redo use icon glyphs
  like the desktop header bar.
- Bottom toolbar: compact Min/Max sliders, a three-row Min/Max · MIPS-LO/HI ·
  User radio group that now shows all three options, and a scrollable tool
  strip.

### Non-destructive live preview (engine)

New JNI entry points `beginPreview()`, `updateAsinhPreview(...)` and
`endPreview(keep)` keep a backup `fits` (via `copyfits`) while a stretching
dialog is open, restore the original pixels on every slider change and
re-apply the transform, exactly like the desktop `asinh_update_preview()` /
`copy_backup_to_gfit()` scheme. Cancel restores the backup; Apply reverts and
then runs the command through the normal pipeline.

## Post-processing dialogs

`ui/PostProcessingDialogs.kt` ports the processing menu dialogs to the same
floating, draggable, collapsible frame used by Asinh. All of them keep the live
image visible and only take effect on Apply:

- Histogram Transformation (MTF): shadows/midtones/highlights, RGB channel
  selection, live preview via `apply_linked_mtf_to_fits`.
- Generalised Hyperbolic Stretch: stretch type (normal, inverse, mod. asinh,
  inverse mod. asinh, linear), colour model, D (log space, converted with
  `expm1` for the preview), B, LP/SP/HP/BP, channels, live preview.
- Curves: touch curve editor (tap to add, drag to move, double-tap to delete),
  cubic/linear interpolation, RGB channels, live preview through
  `apply_curve`; Apply records an undo state through `undo_save_state`.
- Pixel Math: RGB/K expression field with optional rescale range.
- Saturation, Remove Green Noise, Background Extraction, CLAHE, Banding
  Reduction, Unpurple, Rotational Gradient: parameter forms mapped to `satu`,
  `rmgreen`, `subsky`, `clahe`, `fixbanding`, `unpurple`, `rgradient` with an
  optional command preview.
- Resample, Binning, Rotation: scale/factor/angle, interpolation, crop/clamp.
- Noise Reduction (`denoise`), Edge Preserving Filter (`epf`) and
  Deconvolution (`rl`/`sb`/`wiener`): parameter forms with preview off by
  default because they are CPU intensive.
- Save As: FITS/TIFF/PNG/JPEG, JPEG quality, SAF `CreateDocument` destination.
  The engine writes a temporary file in `files/work`, which is copied to the
  document URI (Snapshot uses the same dialog).

JNI additions: `restorePreview`, `updateMtfPreview`, `updateGhtPreview`,
`updateCurvePreview`, `applyCurve`, `updatePreviewCommand`. The generic
command preview restores the backup before each run, so effects never compound.
`beginPreview` now discards (and reverts) a stale session left open by an
orientation change.

### Docked-pane verification (2026-11-20)

Verified on device with the new split layout, every dialog opening inline in
the right pane and restoring the control centre on close:

- Histogram: baseline 114.25 → preview 137.57, Cancel restores 114.25.
- GHT: D = 1.945 preview 211.79, Cancel restores 114.25.
- Curves: tap-to-add point preview 184.84, Apply keeps 184.84, control centre
  returns.
- Saturation: docked form renders with Amount/Background/Hue/Preview.
- Median: preview and Apply both 185.73, dialog closes cleanly.
- Deconvolution/Filters submenu reachable; the Filters list scrolls with a
  swipe (Median is below the fold).
- Save As: FITS written to `/sdcard/Download/image.fits` (267840 bytes) and
  the app resumes after the SAF picker.

Fixed during verification: `savepng`/`savejpg`/`savetif` append their own
extension, so the temporary path passed by `exportImage` already having
`.png` produced `…image.png.png`, and the SAF document was left at 0 bytes.
The engine path now excludes the extension and failed exports delete the
empty document. After the fix all four formats write real files to
`/sdcard/Download`: FITS 267840 B, TIFF 140128 B, PNG 102909 B, JPEG 12701 B.

Still not ported: manual registration, star picking/comet, color
calibration/PCC/SPCC, wavelet layers, cosmetic correction, StarNet,
linearmatch, sequence export. Channel extraction (`split`), RGB composition
(`rgbcomp`), CCM (`ccm`), FFT (`fftd`/`ffti`) and CFA split/merge
(`split_cfa`/`merge_cfa`) are now available as docked dialogs. Median filter,
noise reduction (`denoise`), EPF and deconvolution are available through the
matching CLI commands (with live preview disabled by default where the
processing is heavy).

## Right-pane layout (2026-11-20)

Requested redesign implemented and installed:

- Landscape is split in half: the image notebook occupies the left half only.
- The right half hosts the control-centre notebook (Conversion/Sequence/
  Calibration/Registration/Plot + console) when no processing window is open.
- Opening any post-processing dialog (Histogram, GHT, Curves, Pixel Math,
  Saturation, filters, geometry, Save As, …) replaces the notebook in the
  right half instead of floating over the image. `LocalDockedDialog` in
  `SirilDialogs.kt` switches `SirilDialogFrame` to inline mode.
- The sequence bar, min/max sliders, display-mode selectors and the wrapped
  tool buttons are docked under the right pane.
- Header is now icon-based with grouped dropdowns: File (Open, Recent, Save,
  Save As, Snapshot, CWD, LiveStack), Undo/Redo icons, Processing, Tools,
  Scripts, hamburger, Precision, panel toggle. Material icons extended is a
  new dependency.
- Portrait places the same right-hand column under the image (see the
  portrait split section below).

Verified: Curves tap-to-add point updates the image (79.35 → 142.43), Apply
keeps the effect, Cancel restores; GHT slider preview works (D = 2.487).
Undo/Redo: previously only Curves recorded an undo state. `NativeBridge.runCommand`
now calls `undo_save_state(&gfit, ...)` + appends to `gfit.history` before every
command, and the denoise internal save was guarded with `!com.headless` to avoid
duplicates. Verified on device: `neg` followed by the Undo toolbar button restores
the original image, Redo re-applies.

## Portrait split layout (2026-11-21)

The portrait window is now divided like the desktop window instead of using an
overlay drawer:

- The header (File, Undo/Redo, Processing, Tools, Scripts, Menu, Precision,
  Panels) is identical in both orientations.
- The image notebook (RGB tabs, canvas, zoom/pan, info overlay) occupies the
  top part of the remaining area.
- A draggable separator (`SplitHandle`) adjusts the split fraction, clamped to
  20–72 % of the area; the default is 42 % image / 58 % panel.
- The bottom part is exactly the landscape right-hand column: control-centre
  notebook, or the active processing dialog docked in its place, followed by
  the sequence bar, min/max sliders, display modes and tool strip.
- Processing/settings windows (Histogram, GHT, Curves, Asinh, Background
  Extraction, filters, geometry, Save As, …) therefore open in the bottom panel
  in portrait instead of floating over the image. `LocalDockedDialog` is
  provided around `PostProcessingDialogHost` in both orientations.
- The Asinh dialog now goes through the same docked path as the other stretch
  dialogs (`win.asinh-processing` maps to `postDialog`, added to the host).
- Other windows (Statistics, FITS Header, Information, About) still float.
- Extracted `RightPane` and `DisplayDock` composables so landscape and portrait
  render the identical right-hand column.

Background Extraction: dialog already wired to `win.background-extr-processing`
and verified on device in portrait — opens docked in the bottom pane, runs
`subsky` (RBF/polynomial, samples, tolerance, smoothing, dither) on Apply
(128.46 baseline → 128.47 at default tolerance 1.0), Cancel restores the
original via `finishPreview()`. Live preview is available via the Preview
checkbox but the threaded `subsky` produces only a marginal change in preview
mode; Apply is the reliable path. The "Add dither" checkbox was replaced with a "Generate samples" button that auto-generates sample boxes based on current settings. Sample boxes
are now **blue**. Tapping the preview adds a sample (empty area) or removes
one (on a box); box size derived from samples-per-line (imageWidth/(samples*2),
clamped 2..12). `from_ui = use_existing` in `process_subsky` prevents samples
being freed during preview, so manual edits persist. Verified on device: button
shows "Add dither", blue boxes render.
2..12). A `ProcessingPopup` overlay (progress bar + console log tail +
Minimize/Cancel) is shown while `controller.busy` is true. Undo/redo fixed via
runCommand-level undo_save_state.

## Compositing / colour / FFT / CFA dialogs (2026-11-22)

Added docked dialogs wired through `PostProcessingDialogHost`:

- **Channel Extraction** (`win.split-channel-processing`): RGB/HSL/HSV/Cielab
  mode picker plus the three output names; optional automatic reload of the
  first extracted channel. Runs `split` with absolute paths in the working
  directory and `load` afterwards. Verified on device (dialog opens; on the
  mono test image the engine correctly reports "command is not for monochrome
  images").
- **RGB Compositing** (`win.rgb-compositing-processing`): red/green/blue input
  names, output name, metadata-sum toggle and optional result reload. Emits
  `rgbcomp … -out=… [-nosum]`, then `load` when requested. Does not require a
  loaded image.
- **Color Conversion Matrix** (`win.ccm-processing`): editable 3×3 matrix,
  gamma slider, identity reset. Emits `ccm m00 … m22 gamma`. Verified on
  device: dialog renders docked and Apply runs without errors.
- **Fourier Transform** (`win.fft-processing`): Forward/Inverse selector and
  modulus/phase file names. Emits `fftd`/`ffti` with absolute paths; the
  engine displays the modulus (forward) or reconstructed image (inverse).
- **Split CFA / Merge CFA** (`win.split-cfa-processing`,
  `win.merge-cfa-processing`): `split_cfa` in the working directory and
  `merge_cfa` with a RGGB/BGGR/GBRG/GRBG pattern picker. Merge loads the
  reconstructed Bayer image.

Keyboard/IME: added `android:windowSoftInputMode="adjustResize"` to
`MainActivity`; with the keyboard open the header stays at y=100–232 and its
buttons remain tappable (verified via uiautomator while `mInputShown=true`).

Build: `:app:compileDebugKotlin` and `assembleDebug` succeed. On-device
verification pending (wireless ADB was offline when this was written).

## UI direction


Target is an exact replica of Siril's UI, menus and dialogs, rebuilt natively
in Jetpack Compose (no Termux, no VNC, no external app at runtime). The APK is
self-contained: every native dependency is bundled in `jniLibs`.

Progress (2026-11-14):

- `tools/extract_ui_spec.py` parses `siril/src/gui/uifiles/siril.ui` and all
  dialog `.ui` files, writing `assets/ui/menus.json` and `dialogs.json`.
  It understands GtkPopoverMenu *pages* (the way Siril's menu bar works).
- Compose main window built from the same structure as `siril.ui`:
  - header bar: icon buttons (File/Recent/Save group, Undo, Redo,
    Processing, Tools, Scripts, hamburger, Precision, Panels, Mem)
  - Processing/Tools/hamburger menus reproduce the exact labels and page
    navigation (verified on device, including the Stretches submenu)
  - image notebook tabs Red/Green/Blue/RGB
  - right half: control-centre notebook, replaced by the active processing
    dialog; sequence bar and display tools docked underneath
  - min/max sliders and Min/Max, MIPS-LO/HI, User display modes
  - command entry and collapsible console log
- Engine JNI kept intact; controller splits UI state (`SirilController`).

Next UI steps:

1. Port the remaining dialogs to Compose: Preferences (`settings_window.ui`),
   Open/conversion file chooser (SAF directory), split channels, RGB
   compositing, color calibration/PCC/SPCC, wavelet layers.
2. Image selection / ROI and the cut profile, on top of the new pan/zoom
   gestures.
3. RGB layer previews (preview bridge currently returns a single composite).
4. Tidy the control-centre content in the narrower right half (the Source
   file list can overlap the console entry; sections should default to
   collapsed).
5. Statistics/FITS Header/Information/Asinh and the post-processing dialogs
   are done; the rest still falls back to `NotPortedDialog`.

## Gesture and Background Extraction fixes (2026-11-22, late)

- **Preview panning/zooming fixed.** `ImageCanvas` now uses a single
  `awaitEachGesture` detector that resets the accumulated drag whenever a
  finger goes down or up (the old two-detector setup measured the first move
  from the wrong pointer, so pinch-to-pan jumped). Pinch zoom now zooms
  around the pinch centroid and adds the centroid movement. Tap-to-image
  coordinate math now accounts for the `graphicsLayer` scale-about-centre
  transform and the 4 dp padding, so taps land on the correct image pixel
  after pan/zoom. The gesture detector moved onto the `Image` itself, so taps
  on the preview's zoom buttons no longer also add a background sample.
- **Background Extraction reworked to match Siril desktop.**
  - Sample boxes now use the desktop geometry exactly: a square outline of
    `SAMPLE_SIZE` (25) image pixels, stroked at a constant 1.5 screen px,
    in the configured (blue) colour. `sampleBoxRadius` is no longer derived
    from `samples-per-line`.
  - Correction type picker (Subtract/Divide), "Keep all samples", "Add
    dither", "Show original image" (press-and-hold) and a full-width
    "Compute Background" button added; "Generate"/"Add dither"/"Clear" now
    sit on one row. Stepper buttons added to Smoothing/Samples per line/Grid
    tolerance, with sliders below.
  - "Add dither" is now a button that auto-generates samples with dither
    enabled (not a checkbox).
  - Manual sample add/remove persists via the `from_ui` fix in
    `process_subsky`; JNI gained `clearBackgroundSamples`.
  - `process_subsky` honours `-divide` (new `correction` field) in addition
    to `-subtract`.

## Erase mode, desktop box colour and dropdowns (2026-11-22, late)

- Background Extraction sample boxes now use Siril desktop's default colour
  `rgba(255, 51, 26, 1.0)` (orange-red) instead of blue.
- Added an **Erase samples** toggle button. When active (shown as "Erasing: ON"
  in the error colour), every tap on the preview removes the nearest sample
  box regardless of how far the tap is from the box. The engine's
  `remove_background_sample()` already removes the closest sample to the
  tapped image coordinate, so this works with tiny boxes. Propagated through
  `MainScreen` → `RightPane` → `PostProcessingDialogHost` →
  `BackgroundExtractionDialog`; erase mode resets when the dialog closes.
- `ChoiceRow` is now a real dropdown menu (`DropdownMenu` + `DropdownMenuItem`)
  showing the current option and a chevron. This applies to all ~18 pickers
  that used the old click-to-cycle behaviour (interpolation method, correction
  type, hue, protection method, Bayer pattern, etc.), verified on device.

## Preview and sample-generation fixes (2026-11-22, final)

- **Fixed the "colour-map" preview on real images.** Adding/removing a sample
  used to call `updatePreviewCommand(cmd)` immediately, which ran `subsky`
  on every tap and showed a half-finished RBF model (smooth blue/yellow
  blobs, no stars). Sample taps now only edit the sample list and restore the
  original preview; the correction is applied only by "Compute Background",
  exactly like Siril desktop.
- Background Extraction no longer generates samples automatically when the
  dialog opens (desktop waits for the Generate button). Opening the dialog
  clears leftover samples. Generate / Add dither still use Siril's own
  `generate_samples()` (25×25 box median, `median + tolerance*MAD` rejection,
  default tolerance 2.0) with no custom filtering.

## Pending features implemented while device was unavailable (2026-11-22)

- **Tap-to-sample mapping fixed on real TIFFs**: the sample-box overlay now
  uses exactly the same layout/transform as the Image node, so a tap lands its
  box at the tap point (verified on a 3000×4000 RGB TIFF: box centre matched
  the tap at (480,840)).
- Control centre now opens on **Console** instead of Conversion.
- **AutoStretch is now display-only** (`previewOnlyCommand`): it applies the
  stretch to a temporary preview snapshot and restores the image immediately.
- Added a **View mode dropdown** in the bottom panel with Siril's seven
  display modes (Linear, Log, Sqrt, Squared, Asinh, STF, HistEq). The
  renderer in `build_preview()` applies the selected transform to preview
  pixels only; `setDisplayMode()` is a JNI setter for `gui.rendering_mode`.
- New CLI-backed dialogs wired to the existing menu IDs:
  - **Cosmetic Correction** (`win.cosmetic-processing`): `find_cosme` +
    `cosme <list>`, cold/hot sigma and pixel-list fields.
  - **PCC / Color Calibration** (`win.pcc-processing`,
    `win.color-calib-processing`): catalog, limiting magnitude, background
    tolerance.
  - **SPCC** (`win.spcc-processing`): OSC/mono sensor and filter fields,
    white reference, magnitude and background tolerance.
  - **Linear Match** (`win.linearmatch-processing`): reference image and
    low/high range.
  - **Astrometry / Plate Solve** (`win.astrometry`): focal length, pixel size
    and force option for `platesolve`.
- All builds succeed (`assembleDebug`). On-device verification pending until
  the device is available again.

## Batch verification and star processing (2026-11-22, late)

Device reconnected; verified in one pass:
- Console is the default tab; View dropdown shows all 7 modes and Log mode
  visibly changes the preview.
- AutoStretch changes only the view: after forcing a refresh from the
  restored image the preview matched the baseline exactly.
- Dialogs open correctly (no "not ported"): Cosmetic Correction, PCC, SPCC,
  Linear Match, Astrometry/Plate Solve, Desaturate Stars, Synthetic Stars,
  StarNet, Star Recomposition.
- `find_cosme` completed on the 3000×4000 TIFF ("9 corrected pixels").
  Found and fixed a UI bug: `find_cosme` corrects the image directly and does
  not write a .lst file, so the dialog now offers "Detect & correct" and a
  separate optional "Apply list" action.
- Desaturate Stars JNI path ran successfully (found 1157 stars).
- Star recomposition added: simplified native screen-blend of a star-only
  FITS/TIFF with the loaded image (`recomposeStars` JNI), with a dialog.
- Linear Match Apply is disabled until a reference image is entered.

## Stretching rework and persistent panels (2026-11-22, final)

- **AutoStretch moved into the View dropdown**: the standalone bottom-toolbar
  button is gone; the dropdown entry "AutoStretch (STF)" selects Siril's
  `STF_DISPLAY`. `build_preview()` now computes real MTF parameters with
  `find_linked_midtones_balance_default()` and applies them to preview pixels
  only, so autostretch is a genuine view mode.
- **Histogram Transformation and GHT panels reworked** to follow the desktop
  design: transfer-curve graph, channel buttons, logarithmic-scale toggle,
  type/colour-model dropdowns, spin-button + slider rows for every parameter,
  clip-mode dropdown, preview toggle and Reset/Close/Apply actions.
- **Apply no longer closes panels**. Added `SirilController.applyAndKeep()` /
  `commitCurveAndKeep()`: the command is committed once to the image, then a
  fresh preview session is started so the dialog stays open with live preview
  until Cancel/X is pressed. Applied to all processing dialogs.

## Device verification of stretching rework (2026-11-22, late)

Batch-tested on the reconnected device (TIFF 3000×4000):
- No separate AutoStretch button; View dropdown contains "AutoStretch (STF)".
  Selecting it changed the preview strongly; switching back to Linear restored
  the baseline exactly (view-only confirmed).
- Histogram panel: transfer curve + Shadows/Midtones/Highlights spin rows.
  Changing Midtones to 0.35 and pressing Apply changed the preview and the
  panel stayed open (Reset/Close/Apply/Cancel visible afterwards).
- GHT panel: transfer curve, channel buttons, type/colour-model dropdowns,
  stretch factor row, Reset/Close/Apply/Cancel. Apply changed the preview and
  the panel stayed open.

## Panels, live histogram, processing overlay and UI cleanup (2026-11-23)

- Stretch panels (Histogram / GHT) now show the RGB histogram on the **left**
  (real 256-bin data from `getHistogram()`, separate red/green/blue curves)
  with all parameter sliders on the **right**, so the transfer curve updates
  live as settings change.
- **Apply resets the panel**: `applyAndKeep()` now takes an `onComplete`
  callback; Histogram/GHT restore defaults (sliders, channels, clip mode,
  method, log scale) after the command finishes while the dialog stays open.
- **Processing overlay reworked**: translucent dark tint, compact card with
  the command, indeterminate progress bar and the latest console line, plus
  Cancel. Cancel stops the process and issues an undo (tracked with a JNI
  `getUndoEpoch()` counter) so partially applied changes are reverted, while
  the dialog's settings are left untouched.
- **Layer tabs hidden by default**; a Preferences dialog (Menu → Preferences)
  toggles "Show Red / Green / Blue / RGB layer tabs" and persists it.
- **Sequence bar removed** from above the bottom toolbar.
- Batch-verified on device: RGB histogram + sliders layout, Apply reset,
  popup appearance, cancel-with-undo (`Undo: find_cosme ...` in log),
  preferences toggle and hidden sequence bar.

## Slider, histogram styling, popup tint and Geometry (2026-11-23)

- `CompactSlider` now responds only to dragging the thumb (with 8dp slop);
  tapping the track is ignored so scrolling a panel cannot change a value.
- Stretch histogram is now a wide rectangle beside the controls; channel
  selectors sit below the sliders as coloured circular buttons (R/G/B) like
  Siril desktop.
- Processing popup tint changed from black to translucent dark grey
  (`0xB32C2C2C`).
- Added a **Geometry Tools** dialog (menu: Processing → Geometry → Geometry
  Tools...) with rotate 90/180/arbitrary angle, keep-size option, mirrors,
  crop, binning and resampling. All commands are wired through `controller.run`.
- Verified on device: track tap leaves slider unchanged, thumb drag changes it;
  rectangular histogram + R/G/B circles; popup tint; Geometry dialog opens.

## Layout and Geometry fixes (2026-11-23)

- Stretch panels: RGB channel buttons and Preview toggle moved below the
  histogram (left column); sliders remain on the right. Removed fixed-height
  containers so the panel height follows its content.
- Processing popup uses a translucent dark-grey tint (`0x66222222`) drawn as a
  true overlay on top of the main window with z-order raised.
- Geometry: fixed the 90° buttons — they were calling non-existent CLI names
  `rot90`/`rot270`; now use `rotate 90` / `rotate 270` (also fixed the
  header-menu rotation actions). Angle slider is now 0–360 (Siril's valid
  range) with live preview via `updatePreviewCommand`. An empty angle skips
  preview to avoid an engine error.
- Crop now has a draggable yellow guide rectangle on the preview (drag inside
  to move, drag outside to draw a new area), aspect-ratio presets
  (Free/Original/1:1/4:3/3:2/16:9) and an original-ratio lock. Verified on
  device: crop changed the image from 3000×4000 to 2000×2666.

## Analysis dialogs and CWD picker (2026-11-23)

Filled in more of the previously "not ported" Image Analysis menu items:

- **Evaluate Noise** (`win.evaluate-noise`) — docked dialog running `bgnoise`
  and showing the captured per-channel noise estimate.
- **Tilt** (`win.show-tilt`) and **Distortion** (`win.show-disto`) — run
  `tilt` / `disto` and `tilt clear` / `disto clear`, with the command output
  shown inline. These are non-scriptable in Siril, so
  `NativeBridge.runCommandCapture` now clears `com.script` around the call and
  restores it afterwards.
- **Dynamic PSF** (`win.dyn-psf`) — cyan draggable ROI on the preview
  (reusing the crop guide with a configurable `guideColor`), a channel picker
  and `findstar` / `psf` actions. New JNI `setSelection(x,y,w,h)` sets
  `com.selection` before fitting; the ROI is clamped to the image.
- **Change Working Directory** (`win.cwd`) — real SAF `OpenDocumentTree`
  picker; the tree URI is mapped back to a filesystem path (`primary:…` →
  `/storage/emulated/0/…`) and a `cd "<path>"` command is issued.

Build succeeds (`assembleDebug`) and the APK was refreshed. On-device
verification is pending — wireless ADB was offline at the time.

## More dialogs and per-layer preview (2026-11-23, second batch)

- **Live Stacking** (`win.livestacking`) is now a real docked dialog instead
  of a placeholder. It drives Siril's headless `start_ls` / `livestack` /
  `stop_ls` CLI: optional dark/flat calibration frames (SAF pickers copied to
  work via the new `SirilController.importFilesToWork()`), shift-register and
  32-bit toggles, and a multi-file "Add Frames" action that queues each imported
  frame. Progress is reported in the Console tab.
- **ICC Tool** (`win.icc-tool`) — Assign / Convert / Remove using Siril's
  `icc_assign`, `icc_convert_to` and `icc_remove` commands, with profile and
  rendering-intent dropdowns.
- **CCD Inspector** (`win.ccd-inspector`) — runs `bg`, `bgnoise`, `findstar`,
  `tilt` and `disto` and shows a combined, labelled report inline.
- **Wavelet Processing** (`win.wavelets-processing`,
  `win.split-wavelets-processing`) — layer count (clamped to the image's max
  plan) and Linear/B-Spline type, running `wavelet <n> <type>` so the
  coefficient files are written for later layer editing.
- **RGB per-layer previews**: new JNI `setViewLayer(layer)` (0 = composite,
  1..3 = R/G/B). `build_preview()` now computes the display range from the
  selected channel and renders it as grayscale. The Red/Green/Blue/RGB tabs
  (when enabled in Preferences) now call `controller.setViewLayer()` and
  refresh the preview, so they actually show different data.

All builds succeed (`assembleDebug`) and the APK was refreshed. On-device
verification is queued — wireless ADB was offline at the time.

## Wavelet layers, sequence export and cut profile (2026-11-23, third batch)

- **Wavelet Processing** upgraded from a simple decomposition runner to proper
  layer editing: after `wavelet <n> <type>`, one weight slider per layer (0..3)
  drives `wrecons <c1> … <cn>` with live preview through the existing
  restore-then-preview mechanism. Apply commits via `applyAndKeep()` so the
  panel stays open; Cancel calls `finishPreview()`. Layer count is clamped to
  7 because `wrecons` uses a fixed `float coef[7]` in Siril.
- **Export Sequence** (File -> Export Sequence…) — new `SequenceExportDialog`
  plus `SirilController.exportSequenceCsv()`: exports per-frame statistics
  (`seqstat`) or a FITS keyword (`seqheader … -out=`) to a SAF CSV document.
- **Cut Profile…** added to the Image Analysis menu. It runs
  `profile -from=… -to=… -savedat -filename=…`, parses the resulting `.dat`
  file and renders a Compose line plot with a channel selector.
- **RGB per-layer previews** now work: `setViewLayer()` JNI + `build_preview()`
  computes the display range from the selected channel and renders it as
  grayscale when Red/Green/Blue tabs are enabled in Preferences.

All builds succeed (`assembleDebug`) and the APK was refreshed. On-device
verification is queued (wireless ADB offline).

## Stretch panel and scroll indicators (2026-11-23, fourth batch)

- Histogram / GHT panels: the histogram side is now fixed (140 dp graph plus
  channel/toggle controls) while only the slider side scrolls, with a thin
  scroll indicator at the right edge of the slider column.
- The transfer curve is drawn with a shared Catmull-Rom spline helper
  (`Path.smoothThrough` in `Widgets.kt`), so the orange line is smooth in both
  stretch panels. It recomposes from the live slider state while dragging —
  verified on device: moving Midtones 0.5000 → 0.1832 immediately bent the
  curve and changed the preview. The same helper is used by the Curves editor
  (cubic mode) and the Cut Profile plot for consistency across the app.
  Fixed an overshoot where the spline flung the curve past the box edges:
  repeated endpoints are now collapsed and the Catmull-Rom control points are
  clamped to the point cloud's bounds; the graph canvas is also clipped.
  Verified on device at both default and Midtones 0.1758.
- A reusable `ScrollableColumn` / `ScrollIndicator` pair in `Widgets.kt` now
  gives every scrollable container (dialog bodies, console/log boxes, control
  centre tabs, preferences, image-information, asinh, file lists and menus) a
  thin unobstructive scroll-position bar on its right edge, shown only when
  there is content to scroll.

On-device verification (Poco X5 Pro): Histogram and GHT layouts, live curve,
scroll indicators and the per-layer previews from the previous batch were all
confirmed visually. The remaining batch from earlier (PSF result, Cut Profile,
Wavelet, Sequence Export, Live Stacking, ICC, CWD) is still pending.

## Crop area fix (2026-11-23)

- Found the cause of "crop cuts a different area than the guide rectangle":
  Siril's `process_crop()` uses `com.selection` whenever it is non-empty and
  **ignores** the explicit `x y w h` arguments (command.c:2140). A selection
  left over from Dynamic PSF / seqpsf therefore wins over the guide rectangle.
  Added JNI `NativeBridge.clearSelection()` and call it in `GeometryDialog`
  immediately before `crop x y w h` so the drawn rect is always the area used.
  On-device verification of the actual crop region is still pending (ADB
  offline again at the time).

## Crop UI redesign and Apply-resets (2026-11-23, fifth batch)

- **Crop guide redesign** (following a Snapseed-style reference): white thin
  outline, four thick L-shaped corner brackets, four centred rounded side
  grips, and the darkened region moved outside the crop rectangle. All eight
  handles plus move/new-drag are hit-tested and resize with clamped minimum.
  The guide colour for crop is now white (PSF ROI stays cyan).
- **Geometry panel**: added a draggable straighten dial (`-45°…45°`, drag
  horizontally) with tick marks and live angle readout, a chip row for aspect
  presets (Original / 1:1 / 4:3 / 3:2 / 16:9 / Free) and a lock/unlock toggle.
- ** Apply resets parameters**: every processing dialog's Apply now restores
  its defaults after the command commits (Saturation, Remove Green, CLAHE,
  Banding, Unpurple, Rotational Gradient, Denoise, EPF, Deconvolution, Median,
  Curves, Wavelet, Background Extraction, plus the existing Histogram/GHT).
  Geometry Apply also clears the crop guide and resets angle/ratio/bin/scale.
- **Root cause of wrong crop area confirmed**: Siril stores FITS rows
  bottom-to-top while the preview renderer drew row 0 at the top. The preview
  was vertically flipped, so a top-based guide mapped to the wrong region.
  `build_preview()` now flips the sample row (`ry-1-y`); verified the source
  image and the engine's saved PNG are upright and identical. No coordinate
  conversion is needed for `crop`, selection or background samples, because
  Siril's GUI/CLI already uses top-based coordinates internally.
- Fixed the small "new selection" glitch where a tap-drag created a 16-pixel
  minimum rectangle; it now starts at 1 pixel.

Build succeeds. On-device verification of the new crop handle design, dial,
aspect chips and Apply resets is pending (ADB offline again).

## Crop panel compaction and preview colour fix (2026-11-23, sixth batch)

- Removed the redundant angle slider from Crop and geometry; the straighten
  scale is now a shallow horizontal arc with ticks and an inline angle value.
  The action row uses compact glyph buttons (⟳ ⟲ 180° ↔ ↕ Lock ✓) instead of
  wide text buttons, and bin/scale share one tight row — the whole panel is
  much shorter for phone screens.
- Crop default is now the **full image** (`x=0 y=0 w=iw h=ih`); nothing is
  cropped until a side grip or L-corner is dragged. Dragging on empty preview
  area no longer creates a new selection — only handles resize.
- Aspect presets keep the selection's area constant (base area captured once)
  and the rect centred; verified on a 3000×4000 image: 1:1 → 3000×3000,
  4:3 → 3000×2250, 3:2 → 3000×2000, 16:9 → 3000×1687, with no progressive
  shrinking when switching repeatedly.
- Apply now resets parameters in every processing panel (see previous batch).
- **Preview colour/orientation fixed**: `build_preview()`'s `remap()` divided
  by the image's own value range a second time, saturating 8-bit data to
  yellow/white. Display curves now use the full 0..65535 domain. Combined with
  the earlier row flip, the preview now matches the source image exactly
  (verified by pixel sampling against the generated coordinate-gradient TIFF).

## Script support: Siril + Python (2026-11-23, seventh batch)

**Siril scripts (.ssf)** were already executable through the Scripts menu and
`runScript()`. Added a **Script Manager** dialog (Scripts menu → Script Manager…)
that lists bundled and imported `.ssf`/`.py` files, imports new ones via SAF,
shows script source and runs them.

**Python scripts** are now implemented with a real bundled CPython runtime:
- Downloaded Termux `python` / `numpy` packages plus pip pure-Python wheels
  (`requests`, `packaging`, `idna`, `urllib3`, `certifi`, `charset_normalizer`).
- `libpython3.14.so`, the tiny Python launcher (as `libpythonlauncher.so`), all
  77 stdlib extension modules and numpy's 19 compiled modules are packaged in
  `jniLibs/arm64-v8a` (app data is noexec, so native code must load from there).
- At first launch `MainActivity` copies the Python stdlib, `sirilpy` package and
  site-packages into `filesDir/python`, then replaces each copied `.so` with a
  symlink to its `libpy_*` counterpart in the native-library directory.
- Siril source patches: `find_venv_python_exe()` honours `SIRIL_PYTHON_EXE`, and
  the Python IPC socket uses `SIRIL_SHM_DIR`/`TMPDIR` instead of hardcoded
  `/tmp` which does not exist on Android.
- New JNI `configurePython()` sets `PYTHONHOME`, `PYTHONPATH`, `VIRTUAL_ENV`,
  `SIRIL_PYTHON_EXE`, `LD_LIBRARY_PATH`, shm/temp dirs and `com.python_version`;
  `runPythonScript()` runs `pyscript <file>` through the engine's existing
  socket/shm IPC. `SirilController.runPython()` exposes it to the UI.

APK is 193.7 MB. Build succeeds. On-device verification of both script types
is pending (ADB offline).

## Star detection settings and photometry (2026-11-23, eighth batch)

- **Star Detection Settings** dialog (Tools → Image Analysis → Star Detection
  Settings…): reads/writes `com.pref.starfinder_conf` via new JNI
  `getStarFinderSettings()` / `setStarFinderSettings()` — profile (Gaussian /
  Moffat), radius, sigma, roundness, convergence, relax checks, photometry
  focal length / pixel size / min beta / min-max area / max radius. These
  settings are used by findstar, PSF, tilt and registration.
- **Photometry** dialog (Tools → Photometry → Photometry Controls…): sets a
  small star selection through JNI `setSelection()`, runs `findstar`,
  `clearstar` and `setmag <magnitude>` with a captured-output log.
- Build succeeds. On-device verification pending.

## Stretch histogram, transfer curves and mini histogram (2026-11-24)

On-device verification on `final rho.tif` (6016×4016 16-bit RGB):

- **Global live histogram**: `SirilController.histogram` is a Compose state
  refreshed after every preview update (`beginPreview`, `updateAsinhPreview`,
  `updateMtfPreview`, `updateGhtPreview`, `updateCurvePreview`,
  `updatePreviewCommand`, `restorePreview`, `refreshPreview`, `applyAndKeep`).
  All stretch dialogs now read it, so RGB channels shift live while sliders
  move, exactly like desktop Siril. Measured on the GHS dialog: dragging the
  stretch factor moved the plotted red channel mean from x=187 to x=372 while
  preview brightness went 42→84; dragging SP moved it to x=89 and HP/LP moved
  it again. Histogram Transformation behaves the same way.
- **Exact orange transfer curve**: new JNI `ghtCurve()` / `mtfCurve()` sample
  Siril's own `GHT()`+`GHTsetup()` and `MTF()` functions (129 points); the
  plot no longer ignores D/B. Verified the curve changes with D, B, SP, LP, HP
  and with MTF midtones (previously byte-identical before/after a change).
- **GHS D semantics**: the spin shows the log amount `d`; preview receives
  `expm1(d)`, while the `ght` CLI receives `d` because `process_ght_args()`
  applies `expm1` itself (`command.c:2411`). Passing `expm1(d)` to the CLI
  double-stretched on Apply (preview 84 → result 198); fixed, and verified
  Apply now keeps 84 with sliders reset to defaults and the panel open.
- **Apply race guard**: `previewApplying` blocks queued slider previews while
  a commit and its fresh backup are being made.
- Every GHS stretch type was exercised: Normal, Inverse, Modified Asinh,
  Inverse Mod. Asinh and Linear (BP); all five Normal sliders (D, B, SP, LP,
  HP) plus Linear BP were dragged and each changed the curve, histogram and
  preview.
- **Mini histogram** (Preferences → "Show mini histogram over preview"):
  compact 156×64 dp translucent RGB histogram at the preview's top left,
  like Lightroom Mobile. Hidden automatically while a stretch panel is open;
  preference persisted in `siril_prefs` as `show_mini_histogram`. Verified on
  device (enabled → visible, stretch panel → hidden, disabled → gone).

## Crop handle hit-testing, canvas size and panning (2026-11-24)

- **Root cause of unresponsive crop handles**: the crop `Canvas` applied
  `graphicsLayer(zoom, pan)` *before* `pointerInput`, so pointer coordinates
  arrived already transformed and `toImage()` inverted the zoom/pan a second
  time. The `Image` node used the correct order. Moved `pointerInput` before
  `graphicsLayer` on the crop overlay, matching the image and background-sample
  geometry. Verified on device in portrait **and** landscape: dragging the
  south handle changed the crop 4016→2706 px, the north handle moved `y0` to
  836, and a landscape drag changed height 2706→1942 px.
- **Preview canvas shrunk**: `ImageCanvas` now has 12 dp horizontal / 8 dp
  vertical padding around the whole preview pane before `clipToBounds()`, so
  the image and every overlay stay clear of the docked panels.
- **Two-finger-only panning**: single-finger drags no longer move the image
  (verified: 0 changed pixels in the preview before/after a one-finger drag).
  Pinch/two-finger pan/zoom is unchanged.

## BP shift / Linear stretch fix (2026-11-24)

- Console log showed `Running command: linstretch` followed by
  `ERROR: invalid arguments (code 32)`. `process_ght_args()` rejects
  `-independent` / `-human` / `-even` for `STRETCH_LINEAR` (it only accepts
  `-BP`, `-sat`, `-clipmode`, channels, `-prefix`). The GHS dialog was always
  appending `-independent`; colour-model flags are now only emitted for the
  four hyperbolic/asinh methods. Also fixed the "No Clipping" clip mode: the
  CLI does not understand `noclip`, so it now maps to `clip` (and the preview
  receives the matching numeric mode).
- The method is now labelled **"Linear stretch (BP shift)"**, matching Siril's
  desktop combo, and the unused Stretch factor slider is hidden in that mode
  so only Black point (BP) is shown, like the desktop panel.
- Verified on device: BP slider drags move the orange curve to the new black
  point and the RGB histogram collapses to bin 0 accordingly; Apply now
  succeeds with no console error and the committed image matches the preview
  (preview mean 5.9 → result mean 5.9). "No Clipping" + Apply also succeeds.

## BGE panel, popup, view logging and STF preview (2026-11-24)

- **BGE Compute now shows the processing popup**: `SirilController.runPreviewWithPopup()`
  drives `busy`/`currentCommand` around a preview command; `BackgroundExtractionDialog`
  uses it for Compute, and `applyAndKeep()` also sets the popup state so every
  Apply shows progress. Verified on device: popup showed
  "Applying: Background Extraction: subsky -rbf …" with live log + Cancel.
- **Popup tint**: scrim lowered to `0x33222222` and the card is translucent
  `0xAA1B1B1B` with zero elevation, so the main window remains visible behind.
- **View mode logging**: changing the preview mode now appends
  `Display mode: <name>` to the console, like the desktop.
- **STF shadow fix**: `build_preview()` evaluated the MTF balance on the
  min/max-rescaled preview value; desktop Siril evaluates it on the absolute
  normalised pixel value. STF now uses the raw sample, so AutoStretch view mode
  no longer crushes shadows after background extraction changed the value range.
- **BGE panel compacted**: parameters are single-line rows (label / stepper /
  slider / value), sample tools are one compact row, and all controls fit the
  docked pane without scrolling. Button labels/padding adjusted.

## Final BGE/popup verification (2026-11-24)

- BGE Compute button now shows an inline spinner + "Computing background" and
  no popup; after a settings change the label becomes "Recompute". Apply uses
  the global popup (confirmed dialog content stays visible behind it). The
  popup card is opaque, only the outside scrim is semi-transparent (`0x44222222`).
- Fixed popup placement: it was a child of the weighted `Column`, so its
  `fillMaxSize()` collapsed the main UI during processing; it is now a direct
  child of the outer `Box` overlay.
- Mini histogram background is more transparent (`0x55000000`) and is composed
  last in the preview, so sample boxes / crop handles never draw over it.
- Console now logs `Display mode: AutoStretch (STF)` on view-mode changes.
- Verified on device after Apply BGE + View → AutoStretch: shadow/dust detail
  is preserved (previously crushed), with the console log line present.

## AutoStretch button and popup tint (2026-11-24)

- **Histogram Transformation AutoStretch gear**: added a gear button above the
  Shadows/Midtones/Highlights controls, matching Siril desktop. New JNI
  `autostretchParams()` calls `find_linked_midtones_balance_default()` on the
  preview backup (the untouched image), so the sliders, transfer curve and
  histogram jump to the auto-stretch values. Applying then runs
  `mtf <shadows> <midtones> <highlights>` on the real image. Verified on device:
  gear set 0 → 0.247810 shadows, 0.5 → 0.261550 midtones; Apply logged those
  exact values.
- **Popup scrim darkened** to `0x99222222` so the card stands out while the
  main window remains visible behind; the card itself is opaque.
- Verified popup during a console `subsky` run: main screen visible through the
  dark tint, opaque card with progress and Cancel.

## Full script support additions (2026-11-24)

- `.py` scripts now appear in the **Scripts** menu alongside `.ssf` and run
  through `pyscript`. Siril scripts are run with `runSirilScript()` (Siril's
  script executor has no argv support); Python scripts use
  `runPython(path, args)` which runs `pyscript "<path>" <args>` through the
  normal command path, so the global popup, console log, undo and preview
  refresh all work.
- Script Manager has an **Arguments** field for Python scripts.
- Built Python runtime: CPython 3.14 + sirilpy + numpy + requests/packaging in
  `python-stdlib` / `python-site` assets and `libpy_*` native libs; stdlib/extension
  symlinks are created in `filesDir/python` on first launch. Siril source was
  patched for `SIRIL_PYTHON_EXE` and a writable socket dir (`SIRIL_SHM_DIR`).
- Device verification of Python execution remains pending (device offline).

## Full Python runtime verified on device (2026-11-24)

After reconnecting, the Python runtime was debugged end-to-end and is now
fully working:

- **Native libs extracted**: `useLegacyPackaging = true` plus
  `android:extractNativeLibs="true"`; `libpythonlauncher.so` and 94 `libpy_*`
  modules are real executable files in `nativeLibraryDir`.
- **Python stdlib and site-packages shipped as ZIP assets** (`python-stdlib.zip`,
  `python-site.zip`) and expanded at startup. AAPT2 silently dropped every
  asset directory beginning with `_` (numpy `_core`, `_utils`, zipfile `_path`,
  etc.), which broke imports.
- **Termux libc++ swapped in** (`libc++_shared.so` from `libc++_30`): NDK's
  version lacked `_ZNSt6__ndk113__hash_memoryEPKvm` needed by numpy's
  `_multiarray_umath`.
- **Versioned SONAME aliases** in `filesDir/pylibs` (libz.so.1 → Termux zlib,
  libcrypto.so.3, libexpat.so.1, liblzma.so.5, libssl.so.3, libzstd.so.1,
  libbz2.so.1.0, libncursesw.so.6, libreadline.so.8) exposed via
  `LD_LIBRARY_PATH` so C extensions dlopen correctly.
- **Shared memory**: bundled sirilpy's `shm.py` replaced with a file-backed
  mmap implementation using the same `$SIRIL_SHM_DIR/siril-shm-<name>` naming
  as the native `shm_open()` shim; `multiprocessing.shared_memory` cannot see
  Android's /dev/shm.
- Extension symlinks are rebuilt on every install (marker `.python_v8`) since
  `nativeLibraryDir` changes each time.

Verified on device with `pyscript`:
- `from sirilpy import SirilInterface`, `siril.connect()`, `siril.log()`,
  numpy 2.5.5, requests + packaging all work.
- `siril.get_image()` returns an `FFit`; `.data` gives a real numpy ndarray
  with the image pixels (256×256, min 0.0 / max 0.995).
- `siril.set_image_pixeldata()` inside `with siril.image_lock():` writes back
  to the loaded image (mean 0.8245 → 0.5000).
- Siril `.ssf` scripts still work (`requires`/`load`/`pyscript`/`stat`).

APK refreshed in `/sdcard/Download/SirilAndroid-debug.apk` (126 MB).

## Custom / third-party script support (2026-11-25)

- Script Manager now has **Folder** (SAF tree) to import a whole custom script
  directory, preserving relative paths, and **Modules** (SAF multi-file) to
  install third-party `.py` modules and `.whl` wheels into
  `filesDir/python-user`, which precedes bundled packages on `PYTHONPATH`.
- New JNI `setScriptPaths()` registers `filesDir/scripts` and the work dir with
  Siril's script search path, so bare names work for `script`/`pyscript`.
- Fixed the bundled `charset_normalizer` package layout: the sdist shipped its
  package under `src/charset_normalizer`, so requests warned that no character
  detection dependency was available. `python-site.zip` now has the correct
  flat layout (`api.py`, `md.py`, …).
- Python setup marker bumped to `.python_v9` so the corrected site-packages
  are re-extracted.
- **Verified on device (2026-11-26)**: `pyscript test_full.py` logs
  "numpy 2.5.5 / requests/packaging OK" with no charset warning; bare-name
  `pyscript test_custom.py` resolves via the new script path and imports a
  third-party module from `filesDir/python-user`; `pyscript test_args.py hello
  world` passes `sys.argv[1:]` correctly.
- APK refreshed in `/sdcard/Download/SirilAndroid-debug.apk` (136 MB).

## Script menus and repository (2026-11-26)

- **Scripts menu** now has two sub-pages: "Siril Scripts (n)" and "Python
  Scripts (n)", each with a back row to the main page (Script Manager, Folder,
  Modules, Get scripts). Test scripts were removed from the device
  (`files/scripts`, `files/work`, `/data/local/tmp`).
- **Get scripts…** in Script Manager downloads GitLab's
  `free-astro/siril-scripts` repository ZIP (the same repo the desktop clones;
  libgit2 is disabled in this build) and extracts `.ssf`/`.py` files into
  `filesDir/scripts`. Needs the new INTERNET permission. Uses the global
  processing popup while downloading.

## Script repository browser (2026-11-26)

- "Get Scripts…" in the Scripts menu opens **Preferences docked in the panel**
  (no floating window), focused on the Scripts Repository section.
- Repository is listed from GitLab's tree API (110 scripts) with search and
  checkboxes; only selected scripts are downloaded via the raw file URL,
  preserving their repository folder. No bulk ZIP download.
- Script discovery is recursive, so menu counts reflect nested folders
  (verified 23 Siril / 93 Python after import).
- Scripts submenus now have one page per folder (RC-Astro, VeraLux, SyQon, …)
  with working back rows, grouping scripts by developer like desktop Siril.
- The Scripts Preferences page uses a compact layout (search field + results
  only) so the search bar and results stay visible when the soft keyboard is open.
- APK refreshed in `/sdcard/Download/SirilAndroid-debug.apk` (136 MB).

## Script GUI limitation and UI fixes (2026-11-26)

- Verified top menus now open left-aligned regardless of which header icon is
  tapped; sub-page entries are recreated per page so a parent-item ripple does
  not carry over to the first submenu item.
- Scripts Preferences compact layout keeps the search field and results visible;
  the panel takes 88% of the split while the soft keyboard is visible
  (`ImeState` tracked from window insets).
- Rebuilt Python extension symlinks on every launch (stale links after installs
  broke numpy / `_posixsubprocess`), matching on filename rather than `isFile`.
- **VeraLux_HyperMetric_Stretch.py test**: script imports sirilpy correctly now,
  but calls `s.ensure_installed("PyQt6", "numpy")`. PyQt6 has no Android wheel
  and pip is not bundled, so this third-party script cannot run as-is. Its GUI
  is a Qt desktop window; translating it to a docked Compose panel would
  require a dedicated GUI bridge or a rewrite of the script.

## Not done yet

- Python scripting implementation is in place (see the script-support section);
  only on-device verification remains. The earlier blocker (noexec app data)
  was solved by keeping all native code in the APK native-library directory and
  symlinking the stdlib's extension modules to it.
- x86_64 ABI: package index already downloaded
  (`E:\sirildeps\termux-Packages-x86_64.txt`), dependency set not built.
- Video (FFMS2/FFMPEG) and libgit2 support remain disabled.
- GUI is functional but still far from Siril's full panel/dialog layout.
- Memory budget: large stacking runs may need tuning of `com.max_thread`
  and available-memory checks for 8 GB devices.

## Useful commands

APK build:
```powershell
$env:JAVA_HOME="C:\Users\Minhaz\Android\jdk-17.0.21+9"
$env:ANDROID_HOME="C:\Users\Minhaz\AppData\Local\Android\Sdk"
& "C:\Users\Minhaz\Android\gradle\gradle-8.9\bin\gradle.bat" -p "E:\Siril Android Port\android" assembleDebug --no-daemon
```

Standalone native build:
```powershell
& "C:\Users\Minhaz\AppData\Local\Android\Sdk\cmake\3.22.1\bin\ninja.exe" -C "E:\sirildeps\build-siril" -k 0
```

Reconnect device (wireless debugging): `adb pair <ip:port>` with the code,
then `adb connect <ip:port>`; the mDNS serial in `adb devices` also works.

## 2026-12-11 — script environment sweep

Full corpus (95 Python scripts from free-astro/siril-scripts) is now measured
on-device instead of script-by-script guesswork. See `SCRIPT_COMPAT.md`.

Environment fixes landed this session:

- `tools/patch_sonames.py`: rewrites versioned `DT_NEEDED` entries in the
  bundled Termux extensions (14 edges). This is what made `ssl`, `_hashlib`,
  pip and HTTPS requests work; `pip install pytz tifffile` verified on device.
- `assets/pyqt6-shim/PyQt6/_compat.py`: the 81 PyQt6 names imported by
  scripts (`QSize`, `QFormLayout`, `QTreeWidget`, `QDialogButtonBox`,
  `QImageReader.setAllocationLimit`, ...), plus `_EnumVal` so nested enum
  lookups never raise. `tools/test_shim.py` checks the whole surface on host.
- `assets/python-extra.zip` + `.python_extra_v2` marker: pure-python
  packages seeded into `filesDir/python-user` (tifffile + `tiffile` alias +
  `imsave`, pytz, platformdirs, appdirs, tzlocal, send2trash, exifread,
  largestinteriorrectangle, imageio). Built by
  `tools/build_python_extra.py` from `deps/pure-wheels`.
- `sirilpy/utility.py`: `_install_package` fails immediately on Android for
  dependencies with no Android build (astropy, scipy, cv2, matplotlib,
  pillow, onnx, ...), with an explanatory message instead of a pip traceback.
- `QFileDialog` is now real: the shim blocks and asks the host, Compose shows
  a filesystem picker (`ui/QtFilePicker.kt`), and the result is returned as a
  real path. Requests `MANAGE_EXTERNAL_STORAGE` once so scripts can open
  sequences outside the sandbox. Not yet re-tested on device.

Result: 35 of 95 scripts import cleanly on device (was 0 before pip/TLS, 27
before the extras bundle). Remaining 60 need astropy (45), scipy (20), cv2
(15), matplotlib (15), pillow (10) etc.; only scipy/pandas/pillow/psutil/torch
exist as Termux packages, so a Termux-based bundle is the next possible win
(+4-6 scripts, ~40 MB).

Markers: `.python_v30` (stdlib/shim/sirilpy extraction), `.python_extra_v2`
(pure-python extras). Bump both when changing those assets.

## 2026-12-13 - PyQt6 runtime fixes and real script previews

Marker is now `.python_v32` (the PyQt6 shim ships inside the extraction block).

Shim fixes that unblocked real script GUIs:

- `QImage(buffer, w, h, bytesPerLine, format)` is parsed as a buffer now; it
  used to treat the memoryview as the width (NarrowbandNormalization crashed
  with `memoryview * float`). `QPixmap` gained `fill`, `size`, `rect`,
  `toImage`, `copy`, `scaled`, `devicePixelRatio`, `loadFromData`.
- `QWidget.resize`/`setFixedSize` accept `QSize`; `QPainter` and
  `QPainterPath` no longer raise on transform/paint helpers (they are silent
  no-ops because `paintEvent` is not replayed). Unknown instance methods on
  `QObject`/`QApplication` resolve to `_NoOp` (falsy), so optional Qt calls
  cannot kill a script.
- Flat Qt5 enum spellings are aliased (`Qt.AlignCenter`, `Qt.KeepAspectRatio`,
  `QImage.Format_RGB888`, `QFrame.HLine`) while nested PyQt6 enums stay.
- `QLabel.setText`/`setHtml`/`QGroupBox.setTitle` strip HTML to plain text
  and decode entities; VeraLux_Starting_Point no longer shows markup.
- `QStyleFactory.keys()/styles()` added (CosmicClarity_Denoise).
- `QLayout.addWidget(..., stretch=)` accepts keyword arguments and
  `insertWidget` exists.

Live preview images from scripts are now rendered:

- `_qimage_to_png()` converts the raw `QImage` buffer (RGB888, RGBA8888,
  ARGB32, Grayscale8/16) to a downscaled PNG written into `SIRIL_SHM_DIR`,
  and the widget props carry `pixmapPath` + `pixmapRevision`. This avoids
  pushing megabytes of base64 through the line-based JSON socket.
- `QLabel.setPixmap` and `QGraphicsPixmapItem.setPixmap` (forwarded to the
  owning `QGraphicsView`) publish that path; `QtGuiRenderer.kt` decodes it
  with `BitmapFactory` and draws it with `ContentScale.Fit` (max 300 dp).

Verified GUIs after the fixes: VeraLux_Starting_Point, Statistical_Stretch,
NarrowbandNormalization, AutoStretch_Preview, CosmicClarity_Denoise.
Remaining failures in that batch are dependency-level only (astropy, cv2,
matplotlib, scipy/numba) and hit the fail-fast message added in `sirilpy`.

## 2026-12-13 - GitHub publication

The project is now public at https://github.com/muhd-minhaz/siril-android
(GPLv3). The repository is source-only: `deps/` (about 2 GB), the generated
`jniLibs/`, build outputs and APKs are ignored. `README.md` documents how to
restore the native dependency tree (default `E:/sirildeps`, override with
`SIRIL_DEPS_ROOT`) and `collect_libs.py` was made portable.

- Release `v0.1.0-alpha` carries the debug APK for arm64 phones.
- `.github/workflows/shim-tests.yml` runs `tools/test_shim.py` and a Python
  byte-compile pass; it passes in CI.
- `AGENTS.md` is the shared guide for human and AI contributors (build,
  testing, device workflow, golden rules).
- `main` is protected: pull request required, the `pyqt6-shim` check must
  pass, force pushes and branch deletion are blocked. The owner keeps admin
  bypass; collaborators get Write access.
## 2026-12-14 - dependency fetcher, offline GUI probe, shim batch 5

### Dependency tree is fetched, not stored

The 2 GB `deps/` tree cannot live in git: it contains 19,700 files including a
292 MB archive, GitHub rejects files over 100 MB, and LFS free storage (1 GB)
does not cover it. A first attempt published it as a `deps-v1` release asset
with `tools/bootstrap.py`; that was dropped in favour of fetching from upstream,
because every payload is public anyway and the repository keeps the tree current
instead of freezing one snapshot.

`tools/fetch_deps.py` (standard library only) now rebuilds `deps/` from scratch:

- stages `termux`, `x11`, `python`, `opencv`, `wheels`, `pipwheel` resolve each
  package through the checked-in Termux indexes, verify the published SHA-256,
  cache the `.deb`/`.zip`/`.whl` in `deps/downloads/` and unpack it;
- indexes are refreshed from
  `packages.termux.dev` before every download, because Termux prunes old
  versions and a stale filename is a 404 (the new X11 repo dist is `x11`, not
  `stable`, and only serves `Packages.gz`);
- `python` also assembles `deps/python/site-fixed` (numpy from the Termux deb
  plus requests/urllib3/idna/certifi/packaging/charset_normalizer from
  universal wheels), which is what `python-site.zip` is built from;
- symlinks that Windows refuses to create are materialised as copies, so the
  prefix resolves correctly without Developer Mode;
- `native --run` builds GLib/GTK3, cairo/pixman, the CMake library set and
  finally the engine into `<deps>/build-siril/libsiril.so` - the file
  `collect_libs.py` reads, which was previously undocumented for newcomers;
- the tracked build scripts no longer contain machine paths: `deps/env.sh` and
  `deps/env.ps1` resolve the NDK, CMake/ninja (from the SDK CMake package or
  `PATH`) and the dependency root from `ANDROID_HOME`, `ANDROID_NDK_HOME` and
  `SIRIL_DEPS_ROOT`, and pick the right NDK prebuilt directory per host;
- `assemble` regenerates `python-{stdlib,site,pip,extra}.zip` and the CPython
  `jniLibs`; `--check` validates an existing tree in a second;
- `SIRIL_DEPS_ROOT` moves the whole tree, matching CMake and `collect_libs.py`.

Verified: `--check` passes against the full local tree (160 `.so` plus
`libsiril.so`); the engine configure command it runs (
`cmake -S android/app/src/main/cpp -B <deps>/build-siril -G Ninja` with the
NDK 27.2 toolchain and `-DSIRIL_DEPS_ROOT`) completes against the current tree;
the gsl package round-trips download -> checksum -> extract -> prefix merge;
a corrupted checksum is rejected and removed; `stage_python` + `stage_assemble`
produce all four `python-*.zip` assets into a scratch directory.

`deps/` keeps its build scripts, toolchain files, package lists and source
wheels in git, and `deps/README.md` explains what is tracked and what is
downloaded.

### Contributor entry points

- `CONTRIBUTING.md`: prerequisites, the five-command build, what CI does and
  does not check, PR expectations, where to work, good first issues.
- `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), a pull request template and
  bug/feature issue templates. The repository health page went from 42% to
  complete except for a security policy.
- `SECURITY.md` covers private vulnerability reporting and scopes the areas that
  matter for a native app with a bundled Python runtime; Dependabot checks
  `actions/*` versions monthly.
- Branch protection: `pyqt6-shim` stays the only required check, `main` must be
  up to date, conversations must be resolved, force pushes and deletion are
  blocked, and required approvals were raised from 0 to 1 (the owner keeps the
  admin bypass). A `pyqt6-shim-314` job now tests the shim on CPython 3.14,
  which is what the APK ships.
- The stray `gitattributes` file (a generic Unity/LFS template, inert without
  the leading dot and wrong for this repo) was removed; `.gitattributes` keeps
  binary markers and LF for text.

### Offline GUI probe

`tools/gui_probe.py` answers "does this community script's GUI actually open"
on the host, without a phone:

- each script runs in its own process with the **real bundled `sirilpy`**
  (connection and image transfer replaced by canned data, `ensure_installed`
  still failing for packages Android does not have), so `ImportError: cannot
  import name ...` results mean a genuine packaging gap rather than a mock
  gap;
- the shim's socket points at a counting server, so `show`/`tree` traffic and
  `QApplication.exec()` prove the GUI opened;
- verdicts separate `DEPS` (package wall), `TK` (tkinter, no Tk on Android),
  `EXIT` (script stopped itself: no image/sequence/folder), `HOSTPY` (newer
  syntax than the host interpreter) from a real `FAIL`.
- `tools/probe-requirements.txt` pins the host packages that mirror what the
  APK bundles; the probe refuses to run without them and prints the install
  command. Use the interpreter that has numpy (`py -3.14` here).

Measured over the 95-script community repository: **18 PASS, 67 DEPS, 7 EXIT,
3 TK, 0 FAIL**. Zero failures is the milestone - every script that clears its
package imports now builds a widget tree the Compose renderer can draw.

### Shim batch 5 (GUI construction coverage)

Named gaps found by the probe and fixed in `_shim.py`/`_compat.py`:

- `QWidget.style()` returns a real `QStyle` singleton; `font()`, `setFont()`,
  `fontMetrics()`, `palette()`, `window()`, `screen()`, `winId()`,
  `devicePixelRatio(F)`, `setFocusPolicy`, `ensurePolished`.
- `QStyle`: `standardIcon`, `standardPixmap`, `subControlRect`,
  `subElementRect`, `pixelMetric`, `styleHint`, `sizeFromContents`, the
  `draw*` no-ops, `polish`/`unpolish`.
- `QWidget.horizontalScrollBar()`/`verticalScrollBar()` return real
  `QScrollBar` objects (parentless and hidden, so they never enter the
  rendered tree) with `rangeChanged`, `sliderMoved/Pressed/Released`,
  `setRange`, `value`, `singleStep`/`pageStep`.
- `QAbstractItemModel` with `rowsInserted`/`rowsRemoved`/`columns*`/
  `modelReset`, `begin*`/`end*` and `_ModelIndex`; `QListWidget` exposes
  `model()`, `setModel()`, `itemDelegate()`, `takeItem`, `row`,
  `selectedItems`, `setCurrentItem`, `currentItemChanged`, and keeps real
  `QListWidgetItem` objects in sync with the renderer's text list.
- `QComboBox.item()/model()/setItemText()/insertItem()/setItemEnabled()`;
  items are `_ComboItem` objects carrying data and an enabled flag.
- `QApplication.processEvents`/`sendPostedEvents` are static, so the
  class-style call no longer raises `TypeError`.
- `QMainWindow.menuBar()/statusBar()` create hidden widgets instead of
  returning `None`; `QScreen` (with `geometry`/`availableGeometry`/`size`)
  backs `primaryScreen()`/`screens()`/`desktop()`.
- Layouts propagate their parent to children (`addLayout`, `insertWidget`,
  `insertLayout`, `QGridLayout`, `QFormLayout.addRow`), including layouts
  attached after construction, so `widget.parentWidget().layout()` works.
  `insertWidget(indexOf(x))` with `-1` appends instead of raising.
- `QRect.adjusted/translated/united/intersected/isValid`.

Regression coverage for all of the above lives in `tools/test_shim.py`; it
passes on 3.11 and 3.14 and in CI.

Not yet re-verified on hardware: the device was offline for this batch. Hot-push
`_shim.py`/`_compat.py`, delete `PyQt6/__pycache__`, and check Lighthouse,
Sequence_Deleter, Umbra_Isochromatic_Stretch, osc-multi-night-stacking,
AutoStretch_Preview and CosmicClarity_Denoise when it reconnects. The Python
extraction marker was bumped to `.python_v33`.

## 2026-12-15 - fresh-clone defaults

### Fresh-clone defaults

A fresh clone needs no environment variables for the documented path:

- `collect_libs.py` defaults `SIRIL_DEPS_ROOT` to `<repo>/deps` (was
  `E:\sirildeps`), finds the NDK's `llvm-readelf` dynamically per host, and
  now copies `libomp.so` from the NDK's clang runtime. The engine is linked
  with `-fopenmp`, so `libsiril.so` needs the OpenMP runtime, but it is not in
  the Termux prefix: on a fresh clone `collect_libs.py` reported it `MISSING`
  and the existing `jniLibs` only had it from an older manual copy. Verified:
  88 libraries copied, nothing missing;
- the engine `CMakeLists.txt` defaults `SIRIL_DEPS_ROOT` to `<repo>/deps`
  (was `E:/sirildeps`), matching `tools/fetch_deps.py`;
- the meson cross file is now the tracked template
  `deps/android-arm64.meson.ini.in`; `deps/env.sh` renders the real
  `android-arm64.meson.ini` into the dependency root from `ANDROID_HOME`,
  `ANDROID_NDK_HOME` and `SIRIL_DEPS_ROOT` (it is git-ignored). Previously it
  pointed at a fixed NDK path and `E:/sirildeps`, so the native step failed for
  anyone else;
- the dev helpers (`parse_termux.py`, `gen_stubs.py`, `classify_symbols.py`,
  `check_needed.py`, `check_cxx_compat.py`, `trim_sources.py`,
  `tools/extract_ui_spec.py`) are repo-relative and run from any directory.
  `git grep` for `E:/sirildeps`, `E:\Siril` or `C:\Users` in code and tooling is
  now empty; only the historical log in `STATUS.md`/`PLAN.md` mentions them.

`check_needed.py` also flagged `libpy__curses_panel...so -> libpanelw.so.6`,
which is absent from the Termux `ncurses` package we fetch. That module backs
`curses.panel` only and is not loaded by Siril or the script host; noting it
for a future cleanup rather than papering over it.

## 2026-12-16 - shim batch 5 verified on hardware

Device: POCO 22101320G (redwood), Android 14, arm64-v8a, 1080x2400, 8 cores.

### Connection

Wireless debugging finally paired once AP/client isolation stopped blocking
unicast TCP (`adb pair 192.168.1.108:43433` succeeded; earlier attempts failed
with `protocol fault (couldn't read status message)` because the phone was
unreachable - its mDNS advertisement arrived but `ping`/`Test-NetConnection`
failed and there was no ARP entry). Remember that the pairing port is **not**
the connect port: after pairing, `adb mdns services` re-advertised the phone on
a different port, and that is the one `adb connect` accepts. The port rotates
between sessions.

### Install and engine

- Uninstalled first so `MainActivity` re-extracted the Python assets from the
  APK rather than reusing the old tree (`primaryCpuAbi=arm64-v8a`).
- Engine banner, file-type list, CWD, color management and ICC all print;
  `Parallel processing enabled: using 8 logical processors.`
- The installed `PyQt6/_shim.py` and `_compat.py` SHA-256 (read via `run-as`)
  match the workspace files, so batch 5 was actually exercised.

### Script checks

Each script was launched through a generated `.ssf` (`requires 1.4.0` +
`pyscript <path>`) passed to the `--es script` test hook, so no UI tapping and
no shell quoting problems:

| Script | Result |
|---|---|
| `processing/Lighthouse.py` | full PyQt6 GUI renders |
| `utility/AutoStretch_Preview.py` | GUI + card dialog "No image is currently open in Siril." |
| `utility/Sequence_Deleter.py` | GUI title bar, sequence dropdown, both buttons |
| `preprocessing/osc-multi-night-stacking-v1.2.py` | GUI panel plus a shim-rendered modal `QMessageBox` ("New version available") drawn over a dimmed card |
| `processing/Umbra_Isochromatic_Stretch.py` | GUI loads; script reports "Failed to retrieve pixel data - no FITS image" (no image loaded - expected) |
| `processing/CosmicClarity_Native.py` | fail-fast: "astropy cannot be installed on Android..." (package wall - expected). `CosmicClarity_Denoise` was renamed upstream to `CosmicClarity_Native`. |

No shim regressions: every failure was either "no image loaded" or a missing
binary-only package, both of which already behave as designed.

### Full processing pipeline

The engine was also exercised end to end on the phone's CPU, not just the
script host: 12 synthetic 512x384 16-bit frames (`70` Gaussian stars, per-frame
jitter of a few pixels), driven by a `.ssf`:

```
convert light -out=seq_
cd .../seq_
register light_
convert r_light -out=aligned
cd .../seq_/aligned
stack r_light_ rej 3 3 -norm=addscale -out=result
```

- `convert` 12/12, `register` **12 registered, 0 failed**, 68 detected stars
  and 67 pair matches per frame, FWHM 2.14 px;
- `stack` with winsorized sigma clipping combined 12 images, rejection 0.29 %,
  result 32-bit 512x384. `stat` then reported Mean 33756.1, Median 33728.0,
  Sigma 497.1, bgnoise 10.7; `savejpg` at quality 95 wrote a correct,
  well-aligned star field.

Two things to know when scripting this on 1.4:

- `convert basename -out=prefix` now writes into a **subdirectory** named
  `prefix`, keeping the input basename (`light_00001.fit`), so the sequence
  lives one level down: `cd <dir>/<prefix>` before `register`/`stack`.
- `stack` refuses a sequence whose registration used rotation/scale ("detected
  registration data ... more than simple shifts"). Default `register` computes
  a homography, which `guess_transform_from_H` classifies as more than shift as
  soon as there is any non-zero off-diagonal term, so `stack` rejects it.
  Register with `-transf=shift` (available: OpenCV 4.10 is linked and
  `HAVE_CV44` is defined) or run `seqapplyreg` before stacking. Converting the
  `r_*` frames into their own directory and stacking that also works. Keep
  input bit depths uniform: mixing 16-bit source frames with 32-bit registered
  ones fails with "input images have different precision".

### Cleanup and test hooks

Removed `files/scripts/testbatch`, all of `/data/local/tmp`, stale
`files/shm/*.sock` and pip temp files. `/data/local/tmp` is empty and
`files/scripts` holds only the bundled `.ssf` scripts.

`adb shell am start ... --es cmd "pyscript /path/x.py"` loses the argument
(adb splits it); use a script file plus `--es script <path>` instead.

### Host note

Local `git fetch`/`push` were broken on this machine because
`C:\Program Files\Git\ucrt64\libexec\git-core` is corrupted on disk:
`git-remote-https.exe` dies with `STATUS_DLL_INIT_FAILED` (0xC0000142) while
`git.exe` still works, and the directory itself reports "The file or directory
is corrupted and unreadable". A system reinstall needs elevation; until then a
portable **MinGit 2.56.1** unpacked under `%TEMP%\opencode\mingit` works and was
used to fetch `9736220` and push the branch for this note. The system install
should still be repaired and the disk checked (`chkdsk`).

## 2026-12-16 - soft keyboard layout in the script browser

Reported: tapping the search box in **Get Scripts** opened the keyboard over the
search field, so neither the field nor the results could be seen.

Three separate causes, all in the Compose layout:

- `MainScreen` gave the **image** 88 % of the portrait split while the keyboard
  was up (`panelSplit = 0.88f`), so the docked pane kept 12 % of the height.
  `panelSplit` is the image's share: it now drops to ~0 while the script search
  is open.
- The window is edge-to-edge (`WindowCompat.setDecorFitsSystemWindows(false)`),
  so `adjustResize` never resized it: the UI stayed at full height behind the
  keyboard. Compose never applied an IME inset; the root column now calls
  `imePadding()`.
- The pane's own `imePadding()` (inside the dialog) double-counted nothing and
  is gone; the padding now lives at the root only.

On top of that, landscape leaves ~40 % of the screen above the keyboard
(1080 - 648 px on the POCO), which cannot hold an app bar, a dialog title, the
search field, a result list and the "Add selected" row. So while the keyboard is
up the app bar and the display tools are hidden (`imeSqueezed`: always in
landscape, and over the script browser in portrait), and in landscape the
dialog's title bar and status line are dropped too, leaving the field, the
results and the actions.

Verified on the POCO (portrait and landscape): the field, the filtered results
and "Add selected"/"Cancel" stay above the keyboard; typing `star`, `stack`,
`osc`, `denoise` filters the list; closing the keyboard restores the app bar,
the image and the display tools; the console command bar above the keyboard
still executes commands (`version` reached the engine and was rejected as
unknown, as expected). No crash in the logcat crash buffer.

## 2026-12-16 - scipy and onnxruntime in the bundled Python

Community scripts most often stopped at `import scipy` or `import onnxruntime`.
Neither has a PyPI wheel for Android, but both are Termux packages, so they are
now part of the packaged interpreter instead of another entry on the
fail-fast list.

### What changed

- `deps/packages-python.txt` gains `python-scipy` (1.18.1) and
  `python-onnxruntime` (1.32.0). The extension modules need libopenblas,
  libandroid-complex-math, libprotobuf-lite, libre2 and 43 `libabsl_*`
  libraries; `deps/packages-termux.txt` gains `libprotobuf` (the `protobuf`
  package only ships `libprotoc`), `libre2`, `abseil-cpp` and
  `libandroid-complex-math`. The `onnxruntime` package itself is not
  downloaded: the Python bindings are one monolithic module and never open
  `libonnxruntime.so` (its `capi/*.so` entries are prefix symlinks).
- `tools/fetch_deps.py` now merges several Termux site trees (numpy, scipy,
  onnxruntime) into `python-site.zip`, and copies the extension modules'
  non-system `DT_NEEDED` closure into `jniLibs`. That closure cannot come from
  `collect_libs.py`, which only walks libsiril's own dependencies.
- jniLibs is flat, and scipy ships two different modules called
  `_zeros.cpython-314-aarch64-linux-android.so` (`optimize/` and
  `optimize/cython_optimize/`). Colliding basenames are stored as
  `libpy_<sha1>__<name>` and `MainActivity` computes the same hash when it
  links them back. The hash has to sit **before** the basename: Android
  packaging only takes files whose name ends in `.so`, so the first layout
  (`name.so__<hash>`) silently dropped both modules from the APK.
- `_curses_panel` is not packaged: nothing in the Termux set ships
  `libpanelw.so.6`, and `curses.panel` importing is not needed by any script.
- `sirilpy/utility.py` no longer lists scipy/onnxruntime as Android-unavailable
  (they import now); scikit-image's message no longer blames scipy.
- The shim gained `QStackedLayout` (page container drawn as a `stack` node,
  `currentIndex` in its props, `setCurrentIndex` publishes an `update`),
  `QApplication.exit(rc)` as a static slot, and `QListView` with the
  `ViewMode`/`Flow`/`Movement`/`ResizeMode` enums on top of `QListWidget`.
  SkyWrapped builds its pages as a layout and HOComposer calls `exit()` on the
  class, so these were hit as soon as the scripts ran.

### Measured

Offline GUI probe, 95-script clone, identical corpus before/after:

| Result | Before | After |
|---|---|---|
| `PASS` | 14 | 17 |
| `EXIT` | 8 | 10 |
| `DEPS` | 70 | 65 |
| `TK` | 3 | 3 |
| `FAIL` | 0 | 0 |

The five that left `DEPS`: `VeraLux/VeraLux_Vectra`, `processing/HDR_multiscale`
and `processing/JR_DarkStructureEnhance` now build their GUI, while
`processing/AberrationRemover` and `processing/HOComposer` stop on their own
(no image selected). `FAIL` stayed at zero, so the new shim code did not
regress anything; `tools/test_shim.py` is green (78 names, 10 submodules).

APK: 142.0 MB -> 163.2 MB. `python-site.zip` (a tracked asset, 29 MB) holds
1702 files: numpy 407, scipy 742, onnxruntime 317, skywrapped 27. jniLibs holds
200 `libpy_*` modules plus 65 support libraries.

### Verification without a device

The phone is unavailable this session, so the checks are all host-side:

- `python tools/fetch_deps.py --check`: dependency tree complete (266 libs,
  `libsiril.so` present).
- `python tools/fetch_deps.py assemble` + `tools/patch_sonames.py`: 13
  versioned `DT_NEEDED` entries rewritten.
- ELF audit of every `lib/arm64-v8a/*.so` in the built APK: 0 unresolved
  `DT_NEEDED`.
- Nested audit of `assets/python-site.zip` inside the APK: all 126 compiled
  modules have their `libpy_*` link in `lib/arm64-v8a`, including the two
  hashed `_zeros`, and `libpanelw`/`_curses_panel` are absent as intended.

Not verified: that `import scipy` / `import onnxruntime` actually dlopen on the
phone (the closure is complete by construction, but only a device run proves
it), and the first-launch symlink rebuild with a hashed module name.

### Cleanup

`deps/packages-termux.txt` no longer fetches the `onnxruntime` runtime package,
the stale 15.5 MB `libonnxruntime.so` is gone from jniLibs, and jniLibs was
regenerated from scratch so the versioned leftovers (`libz.so.1`,
`libssl.so.4`, ...) that Android packaging dropped anyway are not copied again.

## Device verification of scipy/onnxruntime and the Python launcher (2026-12-16)

Wireless debugging finally connected: `adb pair` succeeded on
`192.168.1.108:37839` (GUID `adb-2bcc6b6e-078hxk`), `adb connect` used the
mDNS-discovered `_adb-tls-connect._tcp` port `192.168.1.108:42187`. USB
debugging is enumerated (`VID_2717&PID_FF48`, POCO X5 Pro, MTP + ADB
interface, WINUSB, no errors) but unusable: Windows bound the ADB interface
through its `USB\MS_COMP_WINUSB` compatible ID with no device-interface GUID,
so `setupapi` enumerates 0 ADB devices; fixing it needs the Google/Xiaomi
`android_winusb.inf` installed with admin rights.

**Launcher regression found on the first install.** `pyscript` failed with
`Error finding venv python path, unable to spawn python.` The
`SIRIL_PYTHON_EXE` override points at `<nativeLibraryDir>/libpythonlauncher.so`,
but no build step ever produced that file: it had only existed as an
untracked file in `jniLibs/`, which the scipy/onnxruntime build regenerated
from scratch. The APK's `lib/arm64-v8a` held `libpython3.14.so` but no
launcher, so `find_venv_python_exe()` fell back to the nonexistent
`files/python/bin/python`.

Fix:
- `android/app/src/main/cpp/python_launcher.c` (new): a PIE executable that
  `dlopen`s `libpython3.14.so` (soname through `LD_LIBRARY_PATH`, else the
  directory of `/proc/self/exe`) and returns `Py_BytesMain(argc, argv)`
  (`Py_Main` fallback). It does not link against libpython, so it needs no
  headers and only `libdl`/`libc`.
- `tools/fetch_deps.py`: `build_python_launcher()` compiles it with the NDK
  clang (`--target=aarch64-linux-android29 -O2 -fPIE -pie`) into
  `jniLibs/arm64-v8a/libpythonlauncher.so` during `assemble_jnilibs()`;
  `_ndk_root()` is now shared with `build_engine()`.
- ELF check: AArch64 DYN (PIE), interpreter `/system/bin/linker64`, NEEDED
  only `libdl.so` and `libc.so`, 7,464 bytes (5,776 stripped in the APK).

Verified on the POCO X5 Pro (22101320G, Android 14, arm64-v8a), 163.2 MB
debug APK (171,085,239 bytes):
- `pyscript` spawns Python 3.14.10 again; logcat shows no dlopen errors.
- Imports: numpy 2.5.5, scipy 1.18.1, onnxruntime 1.32.0 (providers
  `NnapiExecutionProvider`, `XnnpackExecutionProvider`, `CPUExecutionProvider`).
- scipy functions: `optimize.minimize`, `linalg.eigvalsh`, `signal.butter`,
  `signal.convolve2d`, `ndimage.gaussian_filter/convolve/zoom/
  distance_transform_edt`, `spatial.cKDTree.query`, `optimize.curve_fit` and
  `sparse.linalg.factorized` return correct results on device.
- onnxruntime: a hand-encoded 2x3 `Relu` ONNX model runs in
  `InferenceSession(..., providers=["CPUExecutionProvider"])` and matches
  `np.maximum(x, 0)`; `get_device()` reports `CPU`.
- First-launch hashed symlinks are rebuilt correctly: `scipy/optimize/_zeros`
  -> `libpy_9f33139c___zeros...so` and
  `scipy/optimize/cython_optimize/_zeros` -> `libpy_0c36a488___zeros...so`;
  both import as distinct modules.
- `import curses` works and `import curses.panel` raises `ImportError` as
  intended (no `libpanelw.so.6`).
- All probe scripts and result files were removed from the device afterwards;
  the user-imported `VeraLux/` script was left untouched.

### Generated Python zip assets untracked (2026-12-16)

`android/app/src/main/assets/python-{extra,pip,site,stdlib}.zip` (~35 MB
together; `python-site.zip` alone is 29 MB) were removed from the git index and
added to `.gitignore` (`android/app/src/main/assets/python-*.zip`). They are
rebuilt by `python tools/fetch_deps.py assemble`, so tracking them broke the
"no generated or vendored binaries" rule. The working copies stay on disk;
fresh clones run `fetch_deps.py` before Gradle, as the README/AGENTS.md already
document. README and AGENTS.md now list the zips with the other ignored
generated outputs. Note this stops future growth only — the earlier copies
remain in existing history (no history rewrite).

## Fresh-clone build check and the missing patch_sonames step (2026-12-17)

Cloned `main` (`c97b23c`, after the `python-*.zip` untracking) from GitHub into
a separate directory (`%TEMP%\opencode\fresh-clone`), pointed
`SIRIL_DEPS_ROOT` at the existing dependency tree and followed the documented
build steps with host Python 3.11.9:

- The clone contains no `python-*.zip` and no `jniLibs/`.
  `python tools/fetch_deps.py --no-refresh` and `assemble` regenerated the four
  zips (stdlib 569 files, site 1702 files, pip, extra), the Python launcher
  (7,464 bytes) and 200 `libpy_*` + 65 support libs; `python collect_libs.py`
  brought jniLibs to 344 files. The clone's `git status` stayed clean.
- **Gap found:** the documented build steps omitted `tools/patch_sonames.py`.
  Its `--dry-run` reported 13 versioned `DT_NEEDED` entries still to patch
  (`libpy_zlib`, `libpy_binascii`, `libpy_pyexpat`, `libpy_readline`,
  `libpy__zstd`, `libreadline`, `libsqlite3`, ...). README, CONTRIBUTING and
  AGENTS.md now list `python tools/patch_sonames.py` after `collect_libs.py`;
  the README's APK size note was updated to ~160 MB.
- `gradle assembleDebug` (standalone Gradle 8.9, NDK 27.2.12479018) built the
  engine and APK from scratch in 5m16s. After patching the 13 entries and a
  13 s incremental rebuild the debug APK is 167,641,424 bytes (~159.9 MiB).
- APK audit: 346 `lib/arm64-v8a` entries, `libpythonlauncher.so` present, all
  four `python-*.zip` assets present, 0 unresolved `DT_NEEDED`; the patched
  modules now reference `libz.so`, `libexpat.so`, `libncursesw.so` (unversioned).
  The zips rebuilt with Python 3.11 are a few KB different in compressed size
  from the Python 3.14 build but have the same file counts.

## Bayer drizzle OpenMP race fixed (2026-12-17)

`OSC_Preprocessing_BayerDrizzle.ssf` failed on the device at the final
`stack r_pp_light ... -out=result` with "Normalization failed. Check image 1
first." Pulling the per-frame drizzle outputs showed frame 1 (identity
transform) all zero, frames 4 and 5 all zero, and frames 3 and 6 with sparse
coverage plus negative garbage values. Frame 2 happened to be correct.

Root cause: in `siril/src/drizzle/cdrizzlemap.c`, `map_image_coordinates_h()`
declared `int index = 0;` outside the OpenMP `parallel for` over rows and
incremented it inside the loop (`p->ymap[index++] = ...`). All worker threads
raced on the same counter, so the input-to-output pixmap was filled with rows
at the wrong offsets depending on thread scheduling; corrupted pixmaps made
`init_image_scanner()`/`invert_pixmap()` fail (silent zero output because
`dobox()` ignored the kernel's return value) or produced negative Jacobians
and garbage weights. Upstream master already fixed this by computing
`size_t index = (size_t)y * source_rx;` per row; ported that fix together with
upstream's local copy of the distortion map instead of mutating the caller's.

Also fixed while there:
- `applyreg.c` logged drizzle errors with `siril_log_color_message("s\n", p->error->last_message)`
  (missing `%s`); both call sites now log the message in red, and the
  `apply_reg_image_hook` error path now frees the output buffers and restores
  the WCS as upstream does.
- `dobox()` now sets a `driz_error` when a kernel handler returns non-zero
  without having set one, so a failed drizzle is reported instead of silently
  producing a zero frame.

Verified on the POCO X5 Pro (22101320G, Android 14, arm64-v8a) with the
6-frame synthetic OSC set in app-private storage: `register pp_light -drizzle
-scale=1.0 -pixfrac=1.0 -kernel=square -flat=../masters/pp_flat_stacked`
processed all 6 frames (~0.48 s each; frame 1 R/G/B nonzero 25/50/25% as
expected for CFA at scale 1 with no shift, shifted frames ~99%, max values
match the calibrated inputs, no negative pixels), and `stack r_pp_light rej 3 3
-norm=addscale -output_norm -rgb_equal -32b -out=result` completed, producing
`../result_drizzle_60s.fit` (3-channel 512x384, 32-bit).

## Stacking scripts end-to-end, Python GUI mode, sequence loading (2026-12-19)

Third-party stacking scripts that drive Siril from Python (most visibly the
multi-night OSC workflow's `@run_project.ssf` path) and the Qt GUI renderer
needed several fixes before they worked unmodified:

- **Non-reentrant cfitsio in conversions.** cfitsio is built without
  `_REENTRANT`, so its global state cannot be shared between the conversion
  scheduler and its worker threads (or concurrent conversions). Conversion now
  serialises its cfitsio calls behind a mutex when `!fits_is_reentrant()`;
  reentrant builds keep full parallelism. Verified with 20 consecutive
  conversion runs and with external-CWD script conversions.
- **Synchronous `@script`.** `execute_script()` always sets `com.script=TRUE`
  and the headless engine never cleared it. `processcommand()`'s `@` branch now
  saves `com.script`, waits for the script thread when `wait_for_completion` is
  set, restores the caller's mode, and maps a script failure to
  `CMD_GENERIC_ERROR` (`wait_for_script_thread()` now returns the join value).
  `iface.cmd('@script.ssf')` therefore returns only when the script has really
  finished, so a following `load` sees the result.
- **Python GUI mode from the Scripts menu.** Desktop Siril runs Scripts-menu
  Python files in GUI mode (`is_cli()` false) and passes arguments; the app
  previously went through `pyscript` (CLI mode). `NativeBridge.runPythonScript`
  now parses arguments with `g_shell_parse_argv` and calls
  `execute_python_script(..., FALSE, FALSE, FALSE)` with `com.script=FALSE` for
  the launch (restored afterwards).
- **Sequence loading.** New `NativeBridge.loadSequence`/`load_seq` path,
  `getCwd`, `getSequenceName`; the ControlCenter Sequence panel shows the
  loaded sequence and has a Load sequence action. `Search sequences` now only
  rescans the engine's current directory (no forced `cd` back to `workDir`).
  External working directories request All-files access (API 30+) or legacy
  storage permission (API 29) before running `cd`.
- **Engine epoch and refresh.** `android_mark_engine_changed()` in
  `siril_pythoncommands.c` bumps a counter after `iface.cmd()` commands; the
  Compose screen polls it while a Python GUI is open and refreshes the preview
  and sequence list, and also refreshes when the GUI closes.
- **Qt GUI updates and layout.** `QtGuiServer` now builds a fresh merged
  `JSONObject` for each widget update (in-place mutation made Compose see the
  same map), keeps message dialogs in separate state so later widget updates
  cannot dismiss them, and the renderer serialises `QSplitter` (`split`) and
  `QGridLayout` (`grid`): side-by-side on wide panes, stacked vertically below
  560/480 dp so narrow phone panes keep buttons and lists visible.

Verified on the POCO X5 Pro (22101320G, Android 14, arm64-v8a) with synthetic
512x384 OSC data in external storage, then all test data/scripts were removed:

- `SuperStack.py` launched from Python Scripts in GUI mode, stacked its chunk
  sequences via `siril.cmd('load_seq', ...)` and showed its success dialog.
- `osc-multi-night-stacking-v1.2.py` launched docked in-app, rendered its
  splitter/session editor, built `run_project.ssf` from the picker and ran it
  through the Siril API: the full SSF (conversion, calibration, registration,
  stacking, final save) completed in 3.80 s, `Script execution finished
  successfully` logged, `Untitled_Project_final.fit` auto-loaded into the
  preview (512x384 RGB), and the dismissible Run dialog closed normally.
- `DSA-StarTrails-WithoutDBF.ssf` and `Seestar_Preprocessing.ssf` ran end to
  end from the Siril Scripts menu on their `lights/` data, producing their
  stacked results (`result_360s.fit`, etc.) with no conversion errors.
- `Search sequences` picked up a `.seq` copied into the engine CWD and showed
  it gone after removal; previously imported `VeraLux/` scripts were left
  untouched.

## Python scientific/GUI libraries and matplotlib/qtpy (2026-12-21)

Expanded the bundled Python runtime and PyQt6 shim so previously blocked
astronomy scripts run unmodified:

- **astropy stack via manylinux wheels.** `tools/patch_manylinux.py` rewrites
  aarch64 PyPI wheels in place (bionic SONAMEs, unversioned symbols,
  `.dynstr` relocation when no spare bytes are available) and links the
  `libpy.so` glibc-compat shim from `android/app/src/main/cpp/glibc_compat.c`.
  `deps/wheels-manylinux.txt` covers astropy, pyerfa, PyYAML, astropy-healpix,
  lz4 and PyWavelets. `PyYAML`/Pillow/psutil/libyaml and the remaining codec
  dependencies are supplied alongside the existing Termux trees.
- **OpenSSL generation split.** CPython 3.14 links OpenSSL 4 while the C
  engine/libcurl/libssh2 need OpenSSL 3. OpenSSL 4 is shipped as
  `libssl4.so`/`libcrypto4.so`; unversioned `libssl.so`/`libcrypto.so` stay on
  OpenSSL 3. `tools/patch_sonames.py` now rewrites `DT_SONAME` as well as
  `DT_NEEDED`, and `fetch_deps.py` records the renamed libraries.
- **matplotlib from Termux.** Added `matplotlib`, `python-contourpy`,
  `python-kiwisolver` and `qhull` Termux packages (`matplotlib 3.11.2`,
  `contourpy 1.4.0`, `kiwisolver 1.5.1`, `qhull`); their site trees are merged
  into `python-site.zip` and their native closure (`libqhull_r.so`,
  `libfreetype.so`, `libraqm.so`, `libc++_shared.so`, `_backend_agg`,
  `ft2font`) into `jniLibs`. Pure wheels add fonttools, cycler, pyparsing,
  python-dateutil and six.
- **astroquery/asdf and pure helpers.** Added checked-in pure wheels for
  astroquery 0.4.12, pyvo 1.10.0, keyring 25.7.0, beautifulsoup4/html5lib,
  asdf 6.0.0/asdf-astropy/gwcs 1.0.4 plus schemas, jmespath,
  semantic-version, attrs, watchdog, qt-themes 0.4.1 and QtPy 2.4.3.
  `tools/build_python_extra.py`, `tools/fetch_deps.py --check` and
  `tools/gui_probe.py` know the new distributions.
- **PyQt6 shim for real matplotlib/qtpy GUIs.** Added `PyQt6/sip.py`;
  enum values are int-like with `.value`/`.name` and callable enum classes;
  added `QLibraryInfo`, `QScreen`, `QIconEngine`, `pyqtProperty`, `QColor`/
  `QPalette` colour conversion, `QToolBar`/`QAction`/`QMenuBar` action APIs,
  `QTableWidget` selection model/signals, `QGraphicsPolygonItem` and other
  graphics item factories, `QRubberBand`, event classes used by qtpy,
  `QActionGroup`, `QFileSystemModel`, `QShortcut`, `QUndoStack`,
  `QOpenGLWidget`, `QMargins`, and scroll-area viewport/child accessors.
  Fixed `QComboBox.findData`, `QListView.sizeHintForRow`, `QFontMetrics`
  using the `pointSize()` method, and `QListWidget`/`QTableWidget` item
  tooltip/icon methods.
- **Fail-fast.** `assets/python-sirilpy/utility.py` now rejects PySide6,
  pandas, numba, scikit-image, imagecodecs, sep, torch, vispy, GaiaXPy and
  friends immediately on Android with an actionable message; matplotlib was
  removed from the unavailable list.

Verification (2026-12-21): `tools/test_shim.py` passes; `fetch_deps.py
--check` reports the dependency tree complete; `fetch_deps.py termux/python/
manylinux/assemble` and `patch_sonames.py` succeed; host `gui_probe.py` on
95 scripts reports **0 FAIL** (PASS 45, DEPS 34, EXIT 13, TK 3; the final
run used `--timeout 40` and had no timeouts). The APK rebuilt cleanly at
225 MB with extraction marker `.python_v41`. Fixed the shim's
`PyQt6-*.dist-info` metadata to report 6.7.0 (matching
`PYQT_VERSION_STR`), so `ensure_installed("PyQt6", ">=6.4")` in
`DG_Modern_Annotator.py` accepts the shim instead of trying to pip-install
PyQt6; `tools/test_shim.py` now checks this version.

On-device (POCO X5 Pro, Android 14, arm64-v8a), final `.python_v41` APK
after a clean install: `numpy 2.5.5`, `scipy 1.18.1`, `onnxruntime 1.32.0`,
`PIL 13.0.0`, `psutil 7.2.2`, `astropy 8.0.3`, `pyerfa 2.0.1.5`,
`PyYAML 6.0.5`, `astropy-healpix`, `lz4` and `pywt` import cleanly;
`matplotlib 3.11.2` (contourpy 1.4.0, kiwisolver 1.5.1) saves a 11292-byte
Agg PNG; `FigureCanvasQTAgg.draw()` and `NavigationToolbar2QT` (11 actions)
work; `qtpy` selects PyQt6 6.7.0, `qt_themes` applies the nord theme, and
`QApplication.style()` returns non-None; `astroquery 0.4.12` (including
`Simbad`/`Vizier`/`Mast`/`Gaia`), `pyvo 1.10.0`, `asdf 6.0.0`/
`asdf-astropy`/`gwcs 1.0.4`, `keyring`, `bs4` and `html5lib` import;
`ensure_installed("PyQt6", ">=6.4")` accepts the shim. A 27-script device
import sweep gave 22 `PASS` (including `DG_Modern_Annotator`,
`SpaceTelescope_Browser`, `StorageFriendlyStacking`,
`Asteroid_Comet_Finder`, `HertzsprungRussell`, `HaloSwatter` and the GPS
scripts), 2 scripts that stop because the standalone test runner lacks
`MY_SOCKET` (`RegistrationInspector`, `plot3D`), and the 2 expected
fail-fast blocks (`Galaxy_Annotations` -> pandas, `AstroT3kAnnotate` ->
PySide6).

All temporary device test artifacts were removed from `/data/local/tmp`,
followed by `pm clear` and a clean relaunch; the app was left installed
with `.python_v41` extracted.

## PySide6 compatibility and AstroT3k/Naztronomy dependencies (2026-12-24)

Added a PySide6 facade over the PyQt6 shim and bundled the remaining pure-Python
and Termux packages needed by the PySide6 scripts:

- **PySide6 facade (`assets/pyqt6-shim/PySide6/`).** 25 forwarder modules
  re-export the PyQt6 shim classes, enums and decorators, with a minimal
  `shiboken6` shim and `PySide6-6.7.0`/`shiboken6-6.7.0` dist-info metadata.
  Removed `pyside6` from the Android fail-fast list in
  `assets/python-sirilpy/utility.py`.
- **Shim completions found by the PySide6 scripts.** Added real
  `Slot`/`Property` decorators, `QThread` lifecycle (`started`, `isFinished`,
  `exit`, static sleeps, `currentThread`, `moveToThread`/`thread`), single-shot
  `QTimer`, `QEvent.Type`, `QImage.copy`/`flipped`/`mirrored`, a flexible
  `QPainter` (rect/line/text overloads and brush conversion), rich
  `QMessageBox` buttons/enums/`exec`, `QDialog.DialogCode`, `QFileDialog`
  flags, `QClipboard`/`QApplication.clipboard()`, static override cursors and
  `QWidget.viewport()`. Added 11 tolerant PyQt6 stub modules (`QtSql`,
  `QtConcurrent`, `QtQml`, `QtQuick`, `QtQuickWidgets`, `QtWebChannel`,
  `QtWebSockets`, `Qt3DCore`, `Qt3DRender`, `QtCharts`, `QtDataVisualization`)
  for imports that have no real API use.
- **Python packages.** Bundled `astrot3k-common`, `smbprotocol`, `pyspnego`
  and `pycparser` as checked-in pure wheels; added the Termux
  `python-cryptography` (51.0.1) package and the PyPI manylinux aarch64
  `cffi` 2.1.1 wheel, patched by `tools/patch_manylinux.py`. `cryptography`'s
  Rust `_rust.abi3.so` needs `_cffi_backend`, which the cffi wheel supplies.
  Updated `deps/packages-python.txt`, `deps/wheels-manylinux.txt`,
  `tools/fetch_deps.py`, `tools/build_python_extra.py` and
  `tools/probe-requirements.txt`.
- **Gradle packaging.** `android/app/build.gradle.kts` sets
  `packaging.jniLibs.keepDebugSymbols += "**/*.so"` so AGP does not strip the
  prebuilt Termux/PyPI libraries and shift their LOAD segments.
- **Extraction markers.** Bumped `MainActivity.kt` markers to `.python_v43`
  and `.python_extra_v4`.
- **Probe updates.** `tools/gui_probe.py` recognizes the new distributions,
  sets `MY_SOCKET` like the app launcher, and stubs `QMessageBox.exec`.
  `tools/test_shim.py` covers the PySide6/shiboken APIs.

Verification (2026-12-24): `tools/test_shim.py` passes (78 script names,
10 submodules, tree JSON 2592 bytes). Host `gui_probe.py` over 95 scripts
reports 52 `PASS`, 24 `DEPS`, 14 `EXIT`, 3 `TK`, 1 `TIMEOUT` (SyQon/Starless
downloading/needing torch), 0 `FAIL`. Rebuilt `app-debug.apk`; the native
libraries including `libpy__rust.abi3.so` and `libpy__cffi_backend...so`
match `jniLibs`. On the POCO X5 Pro (Android 14, arm64-v8a) with the loaded
`input.tif` image (4624x3472 RGB), the device import/API test passed:
PySide6/shiboken6 6.7.0 and Qt stubs import, cryptography 51.0.1 Fernet works,
spnego/smbprotocol/smbclient/astrot3k_common import and all shim checks pass.
The 9 scripts importing PySide6 were probed with a fake `SirilInterface`:
`AstroT3kStack`, `AstroT3kAnnotate`, `AstroT3kFetch`,
`Naztronomy-Mono_PP` and `Naztronomy-OSC_PP` constructed their widget trees
and reached the event loop; the four `SyQon` scripts still fail on missing
`torch`. `AstroT3kAnnotate.py` was then copied into `files/scripts/_probe`,
launched from the Scripts menu in the real app with the loaded image, and its
PySide6 window built (UI tree showed the tool window, Load from Siril, WCS
info and controls; logcat showed QtGui pixmap decode); it was closed via
Force Stop. All temporary device scripts, probe images and app test data
(`files/scripts/_probe`, `.cache`, probe shm dirs/sockets) were removed.

