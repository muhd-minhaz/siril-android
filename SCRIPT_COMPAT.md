# Script compatibility on Android

Status of the 95 Python scripts in the [free-astro/siril-scripts](https://gitlab.com/free-astro/siril-scripts)
repository when run by the embedded CPython 3.14 runtime on-device.
Measured with `tools/script_compat_sweep.py` (static AST pass over the whole
repo) and `tools/sweep_runner.py` (imports every script in a fresh
interpreter on the phone with `run_name != "__main__"`).

## Why this exists

Scripts fail for a small number of *environment* reasons, not because they
are individually broken. Fixing the environment fixes whole failure classes:

| Class | Cause | Fix | Status |
|---|---|---|---|
| Versioned SONAMEs | Termux extension modules link `libssl.so.3`, `libcrypto.so.3`, … but our native libs are unversioned, and bionic does not search `LD_LIBRARY_PATH` for `DT_NEEDED` | `tools/patch_sonames.py` rewrites `DT_NEEDED` strings in place (14 entries) | **fixed** — `ssl`, `_hashlib`, `pip`, HTTPS |
| Missing PyQt6 names | 81 classes/enums used at import time (`QSize`, `QFormLayout`, `QTreeWidget`, `QDialogButtonBox`, …) were absent | `assets/pyqt6-shim/PyQt6/_compat.py` + tolerant nested enums (`_EnumVal`) | **fixed** — all 81 present |
| Pure-python deps | `tifffile`, `pytz`, `platformdirs`, `appdirs`, `tzlocal`, `send2trash`, `exifread`, `largestinteriorrectangle`, `imageio` | `assets/python-extra.zip` seeded into `files/python-user` on first run | **fixed** |
| `tifffile.imsave` removed upstream | CosmicClarity scripts still import it | appended alias in the bundled `tifffile` | **fixed** |
| `ensure_installed()` network installs | pip had no TLS | pip now actually works; pure wheels install on demand | **fixed** (verified `pip install pytz tifffile`) |
| `QFileDialog` returned `''` | content:// URIs cannot be opened by Python | real-filesystem picker (Compose) + blocking shim ack; asks for all-files access once | **fixed, needs device re-test** |
| GPU probing | `nvidia-smi` missing | `gpuhelper.py` catches `OSError` | **fixed** |

## Measured result

On-device import sweep, 95 scripts, 30 s timeout each:

| Result | Count |
|---|---|
| imports cleanly (`OK`) | 33 (+2 with `imsave` fix → 35) |
| blocked by a compiled dependency (`DEPS`) | 34 |
| missing package via `ensure_installed` (`ERROR`, same class) | 26 |
| other import error | 2 |

The 27 scripts the static pass predicted as "no compiled deps" match the
runtime result almost exactly; the extra 6–8 come from pure-python packages
now bundled.

## What blocks the rest

Frequency among the 68 blocked scripts:

```
45  astropy      20  scipy       15  cv2         15  matplotlib
10  pillow        8  astroquery   5  torch        3  astrot3k-common
 3  onnxruntime   2  imagecodecs  2  numba        2  skimage
```

* **astropy is the wall.** 45 scripts need it, 9 need nothing else. PyPI has
  no Android wheel, and Termux does not package it.
* **Termux does ship** `python-scipy`, `python-pandas`, `python-pillow`,
  `python-psutil`, `python-torch` for `aarch64-linux-android` (verified
  against the Termux repo index). Bundling scipy/pillow/psutil would unblock
  **4–6 more** scripts (~40 MB) and could later unlock scipy-based VeraLux /
  CosmicClarity variants.
* **Not feasible without cross-compilation:** astropy, opencv, matplotlib,
  numba, scikit-image/learn, imagecodecs, onnxruntime Python bindings.
  torch is available from Termux but the SyQon scripts require
  `torch-directml`, which is Windows-only; they would need a CPU fallback to
  be useful.
* Two accordion/`NavigationToolbar` scripts raise `NameError` in their own
  code when matplotlib is absent (`Flat_On_Flat_Analyzer`,
  `Sequence_Statistics_Analyzer`) — a script bug, not an environment gap.

## Verdict on "compatible with all Py scripts"

Environment-level fixes are the right strategy and they work: four classes of
failure were removed centrally, taking the corpus from "nothing imports" to
**~37 % importing cleanly**, including every script whose needs are
pure-python + numpy.

Full parity is not reachable this way because 45 scripts depend on astropy
and another ~20 on opencv/matplotlib/numba, none of which have Android
builds. The realistic target is:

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
