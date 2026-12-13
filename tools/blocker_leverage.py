"""Blocker leverage report for the Siril script corpus.

Reads the AST sweep JSON and answers: which single compiled dependency would
unblock how many scripts, and which scripts are blocked by nothing but
astropy?
"""
import json
import os
import sys
from collections import Counter

SWEEP = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.environ.get("TEMP", "."), "opencode", "sweep.json")

BUNDLED = {"numpy", "PyQt6", "PyQt5", "PySide6", "PySide2", "requests",
           "packaging", "sirilpy", "urllib3", "certifi", "idna", "pip"}
PURE = {"tifffile", "tiffile", "yaml", "appdirs", "tzlocal", "pytz",
        "send2trash", "exifread", "largestinteriorrectangle", "plotly",
        "kaleido", "google", "qtpy", "qt_themes", "astropy_healpix",
        "astrot3k_common", "smbclient", "smbprotocol", "spandrel",
        "photutils", "gaiaxpy", "PIL", "psutil", "watchdog", "ttkthemes",
        "imageio"}
# Termux ships these as aarch64 packages (verified against the repo index).
TERMUX = {"scipy", "pandas", "pillow", "psutil", "torch"}
ALIAS = {"opencv-python": "cv2", "Pillow": "pillow", "PyWavelets": "pywt",
         "scikit-image": "skimage", "scikit-learn": "sklearn",
         "torch-directml": "torch", "torch_directml": "torch"}


def hard_deps(rec):
    base = [m[4:] if m.startswith("pip:") else m for m in rec["third_party"]]
    out = set()
    for m in base:
        m = ALIAS.get(m, m)
        if m in BUNDLED or m in PURE:
            continue
        out.add(m)
    return out


def main():
    d = json.load(open(SWEEP, encoding="utf-8"))
    scripts = [(r["path"], hard_deps(r)) for r in d["scripts"]]

    blocked = [(p, h) for p, h in scripts if h]
    ok = [p for p, h in scripts if not h]
    print(f"scripts {len(scripts)}   importable now {len(ok)}   "
          f"blocked by compiled deps {len(blocked)}")

    single = Counter()
    for _, h in blocked:
        if len(h) == 1:
            single[next(iter(h))] += 1
    print("\nunblocked by exactly one addition:")
    for k, v in single.most_common():
        print(f"  {v:3d}  {k}")

    print("\nastropy-only scripts (fixed by an astropy build):")
    for p, h in blocked:
        if h == {"astropy"}:
            print("  ", p)

    print("\nscripts fixed if Termux scipy/pandas/pillow/psutil are bundled:")
    n = 0
    for p, h in blocked:
        if h and h <= TERMUX:
            n += 1
            print("  ", p, "" if len(h) == 1 else f"({', '.join(sorted(h))})")
    print(f"  total {n}")

    freq = Counter()
    for _, h in blocked:
        for m in h:
            freq[m] += 1
    print("\ndependency frequency among blocked scripts:")
    for k, v in freq.most_common():
        print(f"  {v:3d}  {k}")


if __name__ == "__main__":
    main()
