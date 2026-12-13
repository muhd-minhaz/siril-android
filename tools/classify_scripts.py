"""Classify the script corpus into compatibility tiers from sweep.json."""
import json
import os
import sys

SWEEP = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.environ.get("TEMP", "."), "opencode", "sweep.json")

BUNDLED = {"numpy", "PyQt6", "PyQt5", "PySide6", "PySide2", "requests",
           "packaging", "sirilpy", "urllib3", "certifi", "idna", "pip"}
# Pure-python wheels / sdists that pip can install without a compiler.
PURE = {"tifffile", "tiffile", "yaml", "appdirs", "tzlocal", "pytz",
        "send2trash", "exifread", "largestinteriorrectangle", "plotly",
        "kaleido", "google", "qtpy", "qt_themes", "astropy_healpix",
        "astrot3k_common", "smbclient", "smbprotocol", "spandrel",
        "photutils", "gaiaxpy", "PIL", "psutil", "watchdog", "ttkthemes"}
# Compiled extensions with no Android wheel: cannot be installed here.
BINARY = {"astropy", "scipy", "cv2", "matplotlib", "pandas", "torch",
          "torchvision", "torch_directml", "onnxruntime", "numba", "skimage",
          "sklearn", "pywt", "sep", "astroalign", "imagecodecs", "vispy",
          "pillow"}


def main():
    d = json.load(open(SWEEP, encoding="utf-8"))
    rows = []
    for r in d["scripts"]:
        base = [m[4:] if m.startswith("pip:") else m for m in r["third_party"]]
        hard = sorted({m for m in base if m not in BUNDLED and m not in PURE})
        soft = sorted({m for m in base if m in PURE})
        rows.append({"path": r["path"], "hard": hard, "soft": soft,
                     "qt_missing": r["qt_missing"],
                     "paint": "paintEvent" in r.get("features", []),
                     "risky": r["risky"]})
    rows.sort(key=lambda x: (len(x["hard"]), x["path"]))

    clean = [r for r in rows if not r["hard"]]
    print(f"scripts {len(rows)}   environment-clean {len(clean)}   "
          f"needs compiled deps {len(rows) - len(clean)}")
    print("\n== no compiled deps ==")
    for r in clean:
        flags = []
        if r["paint"]:
            flags.append("paint")
        if r["risky"]:
            flags.append("subprocess")
        print(f"  {r['path']}" + (f"   [{', '.join(flags)}]" if flags else ""))
    print("\n== blocked by compiled deps ==")
    for r in rows:
        if r["hard"]:
            print(f"  {r['path']}   <- {', '.join(r['hard'])}")


if __name__ == "__main__":
    main()
