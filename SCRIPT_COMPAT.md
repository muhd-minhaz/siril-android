# Script compatibility on Android

Status of the 95 Python scripts in the [free-astro/siril-scripts](https://gitlab.com/free-astro/siril-scripts)
repository when run by the embedded CPython 3.14 runtime on-device.
Measured with `tools/gui_probe.py` (offline: builds every script's widget tree
against the shim) and on-device import/script runs.

## Why this exists

Scripts fail for a small number of *environment* reasons, not because they
are individually broken. Fixing the environment fixes whole failure classes:

| Class | Cause | Fix | Status |
|---|---|---|---|
| Versioned SONAMEs | Termux extension modules link versioned names (`libssl.so.4`, `libz.so.1`, ...) but bionic does not search `LD_LIBRARY_PATH` for `DT_NEEDED` | `tools/patch_sonames.py` rewrites `DT_NEEDED`/`DT_SONAME` to unversioned names | **fixed** |
| manylinux wheels | PyPI aarch64 wheels for astropy/pyerfa/PyYAML/etc. are Linux/glibc ELFs | `tools/patch_manylinux.py` rewrites ELF SONAMEs/NEEDED in place, relocates `.dynstr` when needed, and links a `libpy.so` glibc-compat shim (`android/app/src/main/cpp/glibc_compat.c`) | **fixed** |
| OpenSSL generation conflict | Python 3.14 links OpenSSL 4 while libcurl/libssh2 need OpenSSL 3 symbols | ship OpenSSL 4 as `libssl4.so`/`libcrypto4.so`; keep unversioned `libssl.so`/`libcrypto.so` on OpenSSL 3 | **fixed** |
| Missing PyQt6 names | scripts reach for many Qt classes/enums at import time | `assets/pyqt6-shim/PyQt6/_compat.py` + tolerant nested enums in `_shim.py` | **fixed** |
| Qt value semantics | matplotlib's Qt backend and qtpy need enum `.value`/callable enums, `PyQt6.sip`, `QLibraryInfo.version()`, `QScreen`, `QIconEngine`, `pyqtProperty` | `_shim.py`, `_compat.py`, new `PyQt6/sip.py` | **fixed** |
| matplotlib Qt backend | `backend_qtagg` needs QToolBar actions/widgets, menu actions, `QGraphics*` items, selection-model signals, `QColor`/`QPalette` helpers | shim additions (host import/render verified) | **fixed** |
| qtpy / qt-themes | `qtpy` selects PyQt6 and probes `sip.wrappertype`, event classes and action classes; `qt_themes` builds a full `QPalette` | shim `sip` stand-in, event classes, `QActionGroup`, `QShortcut`, `QUndoStack`, `QOpenGLWidget`, palette/color implementation | **fixed** (host) |
| Pure-python deps | `tifffile`, `pytz`, `platformdirs`, `appdirs`, `tzlocal`, `send2trash`, `exifread`, `largestinteriorrectangle`, `imageio`, `fonttools`, `cycler`, `pyparsing`, `python-dateutil`, `six`, `astroquery`, `pyvo`, `keyring`, `beautifulsoup4`, `html5lib`, `asdf*`, `gwcs`, `jmespath`, `semantic-version`, `attrs`, `watchdog`, `qt-themes`, `qtpy`, `astrot3k-common`, `smbprotocol`, `pyspnego`, `pycparser` | `assets/python-extra.zip` seeded into `files/python-user` on first run | **fixed** |
| Compiled packages | `numpy`, `scipy`, `onnxruntime`, Pillow, psutil, matplotlib/contourpy/kiwisolver/qhull, cryptography | Termux packages merged into `python-site.zip`; their native closure is copied to `jniLibs` by `tools/fetch_deps.py assemble` | **fixed** |
| `tifffile.imsave` removed upstream | CosmicClarity scripts still import it | appended alias in the bundled `tifffile` | **fixed** |
| GPU probing | `nvidia-smi` missing | `gpuhelper.py` catches `OSError` | **fixed** |
| PySide6 imports | PySide6 scripts import `PySide6`, `PySide6.QtWidgets`, `shiboken6`, and use `@Slot`/`@Property`, `QThread`/`QTimer`, `QImage.flipped`/`mirrored`, flexible `QPainter` calls, `QMessageBox` enums/buttons and `QClipboard` | `PySide6`/`shiboken6` facade over the PyQt6 shim (25 forwarder modules + dist-info 6.7.0), shim completions, and 11 tolerant extra Qt stub modules | **fixed** |
| Unavailable packages | pip has no Android wheel and no compiler on device | fail-fast messages in `assets/python-sirilpy/utility.py` for `opencv-python`, `pandas`, `numba`, `scikit-image`, `imagecodecs`, `torch`, `sep`, `vispy`, ... | **fixed** |

## Measured result

Offline GUI probe (`tools/gui_probe.py`, 95 scripts, 2026-12-24):

| Result | 2026-12-16 | 2026-12-21 | 2026-12-24 |
|---|---|---|---|
| GUI built and reached its event loop (`PASS`) | 17 | 45 | 52 |
| stopped on its own: no image, sequence or folder selected (`EXIT`) | 10 | 13 | 14 |
| still blocked by a package with no Android build (`DEPS`) | 65 | 34 | 24 |
| tkinter, which does not exist on Android (`TK`) | 3 | 3 | 3 |
| traceback, i.e. a shim gap (`FAIL`) | 0 | 0 | 0 |
| timed out (`TIMEOUT`) | 0 | 0 | 1 |

The 2026-12-24 run reports **0 FAIL** and adds `PySide6` plus
`cryptography`/`cffi`/`pycparser` and `astrot3k-common`/`smbprotocol`/`pyspnego`
to the bundled runtime. The single `TIMEOUT` is `SyQon/Starless`, which needs
`torch` and tries to download a large model; it is a dependency wall, not a
shim failure.

The 2026-12-21 run reports **0 FAIL**. `astropy` is no longer a blocker
(31 -> 0), `matplotlib` is no longer a blocker (7 -> 0), and `astroquery`,
`asdf`/`gwcs`, `Pillow`, `psutil`, `lz4`, `PyWavelets`, `watchdog` and
`qt-themes`/`qtpy` all import from the bundled runtime.

On-device (POCO X5 Pro, Android 14, arm64-v8a, `.python_v41` APK built
2026-12-22): `numpy 2.5.5`, `scipy 1.18.1`, `onnxruntime 1.32.0`,
`PIL 13.0.0`, `psutil 7.2.2`, `astropy 8.0.3`, `pyerfa 2.0.1.5`,
`PyYAML 6.0.5`, `astropy-healpix`, `lz4` and `pywt` import cleanly;
`matplotlib 3.11.2` (contourpy 1.4.0, kiwisolver 1.5.1) saves a
11292-byte Agg PNG, and `FigureCanvasQTAgg.draw()` plus
`NavigationToolbar2QT` (11 actions) work; `qtpy` selects PyQt6 6.7.0,
`qt_themes` applies the nord theme, and `QApplication.style()` returns
non-None. `astroquery 0.4.12` (with `Simbad`/`Vizier`/`Mast`/`Gaia`),
`pyvo 1.10.0`, `asdf 6.0.0`/`asdf-astropy`/`gwcs 1.0.4`, `keyring`,
`bs4` and `html5lib` import on device. The PyQt6 shim's dist-info now
reports `6.7.0`, so scripts calling `ensure_installed("PyQt6", ">=6.4")`
pass instead of trying to pip-install PyQt6. A 27-script device import
sweep gave 22 `PASS` (including `DG_Modern_Annotator`,
`SpaceTelescope_Browser`, `StorageFriendlyStacking`,
`Asteroid_Comet_Finder`, `HertzsprungRussell`, `HaloSwatter` and the GPS
scripts), 2 scripts that stop because the standalone test runner lacks
`MY_SOCKET` (`RegistrationInspector`, `plot3D`), and the 2 expected
fail-fast blocks (`Galaxy_Annotations` -> pandas, `AstroT3kAnnotate` ->
PySide6).

On-device (same phone, `.python_v43` APK built 2026-12-24): the PySide6
import/API test passed on the loaded `input.tif` (4624x3472 RGB):
`PySide6`/`shiboken6` 6.7.0 and the Qt stubs import, `cryptography 51.0.1`
Fernet works, `spnego`/`smbprotocol`/`smbclient`/`astrot3k_common` import,
and the shim widget tests pass. Probing the 9 scripts that import PySide6
with a fake `SirilInterface`: `AstroT3kStack`, `AstroT3kAnnotate`,
`AstroT3kFetch`, `Naztronomy-Mono_PP` and `Naztronomy-OSC_PP` built their
GUIs and reached the event loop; the four `SyQon` scripts fail on missing
`torch`. `AstroT3kAnnotate.py` launched from the Scripts menu in the real
app with the loaded image and built its PySide6 window (UI dump showed the
annotation tool, Load from Siril, WCS info and controls; `QtGui` logged a
pixmap decode). Device test scripts and temporary app data were removed
afterwards.

## What blocks the rest

Remaining blockers among the 24 `DEPS` scripts (offline probe, 2026-12-24):
13 need `opencv-python`, the four `SyQon` scripts need `torch`, and the rest
need one of `imagecodecs`, `sep`, `spandrel`, `numba`, `pandas`, `GaiaXPy`,
`scikit-image`, `plotly`, `google-genai` or `vispy` (some scripts need more
than one, so these do not simply sum to 24).

* **OpenCV (`cv2`)** has no usable Android Python wheel for CPython 3.14;
  13 scripts need it. It is the largest remaining blocker.
* **PySide6** is now provided by a facade over the PyQt6 shim, so the
  AstroT3k and Naztronomy PySide6 scripts construct their GUIs. The `SyQon`
  scripts import PySide6 as well but additionally need `torch`.
* **imagecodecs/sep/spandrel/pandas/numba/scikit-image/GaiaXPy/plotly/google-genai**
  either need compiled C/C++/Rust extensions or heavy native dependencies
  (torch, LLVM, pyarrow, h5py) without Android ARM64 builds. `plotly` is pure
  Python but pulls a large JS/browser stack and was left out; it can be added
  as a pure wheel later if needed.
* `PyWavelets` (previously listed as infeasible) is now bundled from a
  manylinux wheel and imports on device.
* StarNet/DeepSNR still need external closed-source binaries/models; desktop
  StarNet models have no Android runner.
* Two scripts that previously raised `NameError` in `NavigationToolbar`
  (`Flat_On_Flat_Analyzer`, `Sequence_Statistics_Analyzer`) now pass after
  matplotlib's Qt backend loads.

## Re-running the checks

```
python tools/test_shim.py                     # offline shim import/API check
python tools/fetch_deps.py --check            # verify deps tree
py -3.14 tools/gui_probe.py --repo <siril-scripts>   # host probe
py -3.14 tools/gui_probe.py --repo ... --only VeraLux -v
```

Requirements for the host probe are in `tools/probe-requirements.txt`.
The probe runs each script's module code and widget construction on the host
with the real bundled `sirilpy` (transport stubbed to canned image data, plus
a small valid `test.fit`) and the shim's socket pointed at a local counting
server. A script counts as `PASS` when it reaches `QApplication.exec()`, opens
a dialog, or publishes a `show` message.

| Verdict | Meaning | Action |
|---|---|---|
| `PASS` | GUI opened | none |
| `DEPS` | needs a package with no Android build | tracked above |
| `TK` | tkinter script, no Tk on Android | desktop-only |
| `EXIT` | stopped on its own (no image/sequence/folder) | none |
| `HOSTPY` | newer syntax than the host interpreter | verify on device |
| `FAIL` | traceback | shim or packaging bug |
| `TIMEOUT` | script did not finish in the probe window | rerun individually |

Treat `FAIL` as the only regression signal: `DEPS` is the dependency wall this
document already describes.
