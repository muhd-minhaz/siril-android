# Script compatibility on Android

Status of the 95 Python scripts in the [free-astro/siril-scripts](https://gitlab.com/free-astro/siril-scripts)
repository when run by the embedded CPython 3.14 runtime on-device.
Measured with `tools/gui_probe.py` (offline: builds every script's widget tree
against the shim) and `tools/sweep_runner.py` (imports every script in a fresh
interpreter on the phone with `run_name != "__main__"`).

## Why this exists

Scripts fail for a small number of *environment* reasons, not because they
are individually broken. Fixing the environment fixes whole failure classes:

| Class | Cause | Fix | Status |
|---|---|---|---|
| Versioned SONAMEs | Termux extension modules link `libssl.so.4`, `libcrypto.so.4`, … but our native libs are unversioned, and bionic does not search `LD_LIBRARY_PATH` for `DT_NEEDED` | `tools/patch_sonames.py` rewrites `DT_NEEDED` strings in place (13 entries) | **fixed** — `ssl`, `_hashlib`, `pip`, HTTPS |
| Missing PyQt6 names | 81 classes/enums used at import time (`QSize`, `QFormLayout`, `QTreeWidget`, `QDialogButtonBox`, …) were absent | `assets/pyqt6-shim/PyQt6/_compat.py` + tolerant nested enums (`_EnumVal`) | **fixed** — all 81 present |
| Pure-python deps | `tifffile`, `pytz`, `platformdirs`, `appdirs`, `tzlocal`, `send2trash`, `exifread`, `largestinteriorrectangle`, `imageio` | `assets/python-extra.zip` seeded into `files/python-user` on first run | **fixed** |
| `tifffile.imsave` removed upstream | CosmicClarity scripts still import it | appended alias in the bundled `tifffile` | **fixed** |
| `ensure_installed()` network installs | pip had no TLS | pip now actually works; pure wheels install on demand | **fixed** (verified `pip install pytz tifffile`) |
| `QFileDialog` returned `''` | content:// URIs cannot be opened by Python | real-filesystem picker (Compose) + blocking shim ack; asks for all-files access once | **fixed, needs device re-test** |
| GPU probing | `nvidia-smi` missing | `gpuhelper.py` catches `OSError` | **fixed** |
| Compiled packages | `scipy`, `onnxruntime` have no Android wheel on PyPI | Termux `python-scipy` / `python-onnxruntime`: site trees go into `python-site.zip`, their `DT_NEEDED` closure (libopenblas, libandroid-complex-math, libprotobuf-lite, libre2, 43 libabsl_*) is copied into `jniLibs` by `tools/fetch_deps.py assemble` | **fixed** — 5 scripts leave `DEPS` |
| `QStackedLayout`, `QApplication.exit`, `QListView` | SkyWrapped/HOComposer use them; the shim lacked all three | `_shim.py`: page-swapping layout drawn as a `stack` node, static `exit()`, list view with `ViewMode`/`Flow`/`Movement` | **fixed** |

## Measured result

Offline GUI probe (`tools/gui_probe.py`), same 95-script clone, before and
after the compiled packages were added (2026-12-16):

| Result | Before | After |
|---|---|---|
| GUI built and reached its event loop (`PASS`) | 14 | 17 |
| stopped on its own: no image, sequence or folder selected (`EXIT`) | 8 | 10 |
| still blocked by a package with no ARM64 build (`DEPS`) | 70 | 65 |
| tkinter, which does not exist on Android (`TK`) | 3 | 3 |
| traceback, i.e. a shim gap (`FAIL`) | 0 | 0 |

27 of 95 scripts (28 %) now get past their imports, and every script that does
builds a widget tree the Compose renderer can draw: `FAIL` is still zero. The
five that left `DEPS` are `VeraLux/VeraLux_Vectra`, `processing/HDR_multiscale`,
`processing/JR_DarkStructureEnhance` (all three now open their GUI) and
`processing/AberrationRemover`, `processing/HOComposer` (both stop on their own
because no image is selected).

Historical, on-device import sweep (2026-12-14, `tools/sweep_runner.py`), before
the compiled packages:

| Result | Count |
|---|---|
| imports cleanly (`OK`) | 33 (+2 with `imsave` fix → 35) |
| blocked by a compiled dependency (`DEPS`) | 34 |
| missing package via `ensure_installed` (`ERROR`, same class) | 26 |
| other import error | 2 |

The 27 scripts the static pass predicted as "no compiled deps" match that
runtime result almost exactly; the extra 6-8 come from pure-python packages
now bundled.

Offline GUI probe (`tools/gui_probe.py`, 2026-12-14), 95 scripts, the run the
column above is compared against:

| Result | Count |
|---|---|
| GUI built and reached its event loop (`PASS`) | 18 |
| still blocked by a package with no ARM64 build (`DEPS`) | 67 |
| stopped on its own: no image, sequence or folder selected (`EXIT`) | 7 |
| tkinter, which does not exist on Android (`TK`) | 3 |
| traceback, i.e. a shim gap (`FAIL`) | 0 |

## What blocks the rest

Frequency among the 65 blocked scripts (offline probe, 2026-12-16):

```
31  astropy       7  opencv-python  7  matplotlib   7  PySide6
 4  pillow        2  imagecodecs    2  psutil       1  scikit-image
 1  google-genai  1  PyWavelets     1  watchdog     1  spandrel
```

* **astropy is the wall.** 31 scripts need it and Termux does not package it;
  PyPI has no Android wheel and building it needs a cross-compiled
  numpy+pyerfa, so it stays out of reach for now.
* **scipy and onnxruntime are in** (Termux `python-scipy` 1.18.1,
  `python-onnxruntime` 1.32.0), together with `skywrapped`. Their shared
  libraries are copied by the packaging step, so a fresh clone gets them too.
* **Not feasible without cross-compilation:** astropy, opencv, matplotlib,
  scikit-image, scikit-learn, imagecodecs, PyWavelets, spandrel (torch),
  google-genai (pydantic 2 needs `pydantic-core`, a Rust extension with no
  Android wheel).
* **PySide6 is not a target.** Seven scripts import it for its own Qt bindings;
  aliasing it to our PyQt6 shim would need a `QApplication` subclass and still
  fails on `QMessageBox` semantics, and none of the seven is otherwise
  runnable (`AstroT3k*` also need network backends).
* Two accordion/`NavigationToolbar` scripts raise `NameError` in their own
  code when matplotlib is absent (`Flat_On_Flat_Analyzer`,
  `Sequence_Statistics_Analyzer`) - a script bug, not an environment gap.

## Verdict on "compatible with all Py scripts"

Environment-level fixes are the right strategy and they work: the classes in
the table above were removed centrally, taking the corpus from "nothing
imports" to
**28 % getting past their imports and building a GUI**, including every script
whose needs are pure-python + numpy + scipy.

Full parity is not reachable this way because 31 scripts depend on astropy and
another 22 on opencv/matplotlib/PySide6/scikit-image, none of which have
Android builds. The realistic target is:

1. every script without a compiled-dependency blocker runs (that is the
   current focus: GUI rendering, file pickers, subprocess helpers);
2. scripts that genuinely need desktop-only binaries fail fast with a clear
   "not available on Android" message instead of a pip traceback.

## Re-running the sweep

```
python tools/script_compat_sweep.py --json sweep.json     # static, host
python tools/blocker_leverage.py sweep.json               # leverage report
python tools/classify_scripts.py sweep.json               # tier list
# device: push sweep_runner.py + sweep.zip to files/scripts, run run_sweep.ssf
# results: files/shm/import_sweep.txt
```

### Offline GUI probe

`tools/gui_probe.py` answers the next question - does the GUI actually open -
without a phone:

```
py -3.14 -m pip install -r tools/probe-requirements.txt
py -3.14 tools/gui_probe.py --repo /path/to/siril-scripts
py -3.14 tools/gui_probe.py --repo ... --only VeraLux -v
```

It runs each script's module code and widget construction on the host, with the
real bundled `sirilpy` (transport stubbed to canned image data) and the shim's
socket pointed at a local counting server. A script counts as `PASS` when it
reaches `QApplication.exec()`, opens a dialog, or publishes a `show` message.
`tools/probe-requirements.txt` installs the same packages the APK bundles
(numpy, scipy, onnxruntime, skywrapped, the pure-python helpers), so the probe
classifies a script the way the device does.

| Verdict | Meaning | Action |
|---|---|---|
| `PASS` | GUI opened | none |
| `DEPS` | needs a package with no ARM64 build | tracked below |
| `TK` | tkinter script, no Tk on Android | desktop-only |
| `EXIT` | stopped on its own (no image/sequence) | none |
| `HOSTPY` | newer syntax than the host interpreter | verify on device |
| `FAIL` | traceback | shim or packaging bug |

Treat `FAIL` as the only regression signal: `DEPS` is the dependency wall this
document already describes.

