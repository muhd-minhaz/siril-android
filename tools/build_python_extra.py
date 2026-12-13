"""Builds the pure-python support bundle shipped in assets/python-extra.zip.

Scripts call ``sirilpy.ensure_installed()`` for a handful of pure-python
packages. On Android those installs work now (TLS/pip fixed), but requiring a
network round-trip before the first run makes scripts feel broken and fails
offline. We pre-seed the common ones into filesDir/python-user instead.

Binary dependencies (astropy, scipy, opencv, matplotlib, torch, pillow, ...)
have no Android wheels and are deliberately absent: they cannot be fixed by
bundling.

Usage: python tools/build_python_extra.py
"""
import os
import shutil
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
WHEELS = os.path.join(HERE, "..", "deps", "pure-wheels")
STAGE = os.path.join(HERE, "..", "deps", "python-extra")
OUT = os.path.join(HERE, "..", "android", "app", "src", "main", "assets",
                   "python-extra.zip")

# Wheel filenames are taken from deps/pure-wheels; keep the list explicit so a
# stray platform wheel is never bundled.
PACKAGES = [
    "pytz", "tifffile", "platformdirs", "appdirs", "tzlocal", "send2trash",
    "exifread", "largestinteriorrectangle", "imageio",
]

TIFFILE_INIT = '''"""Alias for scripts that import ``tiffile`` (a common typo)."""
from tifffile import *  # noqa: F401,F403
from tifffile import (TiffFile, TiffWriter, imread, imwrite, imsave,  # noqa: F401
                      __version__)
'''

TIFFILE_METADATA = """Metadata-Version: 2.1
Name: tiffile
Version: 2026.3.3
Summary: Alias package re-exporting tifffile (typo compatibility)
"""


def main():
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)

    wanted = [f for f in os.listdir(WHEELS)
              if f.endswith(".whl") and any(f.lower().startswith(p.lower() + "-")
                                            for p in PACKAGES)]
    if len(wanted) != len(PACKAGES):
        missing = [p for p in PACKAGES
                   if not any(f.lower().startswith(p.lower() + "-") for f in wanted)]
        raise SystemExit("missing wheels: " + ", ".join(missing))

    for name in sorted(wanted):
        with zipfile.ZipFile(os.path.join(WHEELS, name)) as z:
            z.extractall(STAGE)
        print("unpacked", name)

    # tifffile removed imsave() in 2024; several scripts still import it.
    # Appending to the bundled module keeps them working without touching the
    # scripts (the alias is picked up by `from tifffile import imsave` too).
    tf_init = os.path.join(STAGE, "tifffile", "__init__.py")
    with open(tf_init, "a") as f:
        f.write("\n# Android compat: imsave was removed in tifffile 2024.x\n"
                "if 'imsave' not in globals():\n"
                "    imsave = imwrite\n")

    # tiffile alias + metadata so ensure_installed("tiffile") is satisfied.
    os.makedirs(os.path.join(STAGE, "tiffile"))
    with open(os.path.join(STAGE, "tiffile", "__init__.py"), "w") as f:
        f.write(TIFFILE_INIT)
    di = os.path.join(STAGE, "tiffile-2026.3.3.dist-info")
    os.makedirs(di)
    with open(os.path.join(di, "METADATA"), "w") as f:
        f.write(TIFFILE_METADATA)
    with open(os.path.join(di, "WHEEL"), "w") as f:
        f.write("Wheel-Version: 1.0\nGenerator: siril-android\n"
                "Root-Is-Purelib: true\nTag: py3-none-any\n")
    with open(os.path.join(di, "INSTALLER"), "w") as f:
        f.write("siril-android\n")

    tmp = OUT + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dirpath, _, names in os.walk(STAGE):
            for n in names:
                full = os.path.join(dirpath, n)
                rel = os.path.relpath(full, STAGE).replace("\\", "/")
                z.write(full, rel)
    os.replace(tmp, OUT)
    print("wrote", os.path.abspath(OUT), os.path.getsize(OUT) // 1024, "KB")


if __name__ == "__main__":
    main()
