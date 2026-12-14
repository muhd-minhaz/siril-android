"""Restore the native dependency tree (``deps/``) from the GitHub release.

A fresh clone is source-only: ``deps/`` is about 2 GB of prebuilt ARM64
libraries, headers, Python packages and Siril's vendored sources, which GitHub
will not accept inside git (files over 100 MB are rejected, and every clone
would pay for it). It is published as a release asset instead, and this script
puts it back.

Usage::

    python tools/bootstrap.py                  # download + extract
    python tools/bootstrap.py --from D:\\siril-deps-arm64-v1.zip
    python tools/bootstrap.py --dest E:\\sirildeps   # custom dependency root
    python tools/bootstrap.py --check          # verify an existing tree

After extraction, build as usual (see README.md)::

    python collect_libs.py
    cd android && gradlew.bat assembleDebug

The archive is a plain ZIP, so extraction only needs the Python standard
library - no 7-Zip, no administrator rights.
"""
import argparse
import hashlib
import os
import pathlib
import shutil
import sys
import urllib.error
import urllib.request
import zipfile

REPO = "muhd-minhaz/siril-android"
TAG = "deps-v1"
ASSET = "siril-deps-arm64-v1.zip"
URL = f"https://github.com/{REPO}/releases/download/{TAG}/{ASSET}"
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent

# Files the build genuinely needs; used by --check to catch a half-extracted
# tree before Gradle spends two minutes failing.
REQUIRED = [
    "deps/arm64-v8a/include/glib-2.0/glib.h",
    "deps/arm64-v8a/lib/libglib-2.0.so",
    "deps/arm64-v8a/lib/libcfitsio.so",
    "deps/python/site-fixed/numpy",
    "deps/python-extra/tifffile",
    "deps/src",
]


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(url) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        with open(part, "wb") as out:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total:
                    pct = done * 100 // total
                    sys.stdout.write(
                        f"\r  {done / 1048576:7.1f} / {total / 1048576:.1f} MB"
                        f"  {pct:3d}%")
                    sys.stdout.flush()
                else:
                    sys.stdout.write(f"\r  {done / 1048576:7.1f} MB")
                    sys.stdout.flush()
    sys.stdout.write("\n")
    part.replace(target)


def _extract(archive, dest):
    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
        # Entries are stored as deps/...; when --dest points somewhere else,
        # strip the leading component so the layout matches SIRIL_DEPS_ROOT.
        strip = 0
        if dest.resolve() != (ROOT / "deps").resolve():
            if all(n.startswith("deps/") for n in names):
                strip = 1
        total = len(names)
        for i, name in enumerate(names, 1):
            parts = pathlib.PurePosixPath(name).parts[strip:]
            if not parts:
                continue
            out = dest.joinpath(*parts)
            if name.endswith("/"):
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(name) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            if i % 500 == 0 or i == total:
                sys.stdout.write(f"\r  extracted {i}/{total} files")
                sys.stdout.flush()
    sys.stdout.write("\n")


def _check(dest):
    missing = [rel for rel in REQUIRED
               if not (dest / rel[len("deps/"):]).exists()
               and not (ROOT / rel).exists()]
    if missing:
        print("dependency tree looks incomplete:", file=sys.stderr)
        for rel in missing:
            print(f"  missing {rel}", file=sys.stderr)
        return 1
    print(f"dependency tree looks complete: {dest}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="local", default="",
                    help="use a local archive instead of downloading")
    ap.add_argument("--dest", default="",
                    help="extract here (default: <repo>/deps)")
    ap.add_argument("--url", default=URL, help="override the download URL")
    ap.add_argument("--sha256", default="",
                    help="expected SHA-256 (downloaded when omitted)")
    ap.add_argument("--keep", action="store_true",
                    help="keep the downloaded archive")
    ap.add_argument("--check", action="store_true",
                    help="only verify an existing tree")
    args = ap.parse_args()

    dest = pathlib.Path(args.dest).resolve() if args.dest else ROOT / "deps"
    if args.check:
        return _check(dest)

    if dest.exists() and any(dest.iterdir()):
        print(f"{dest} already exists and is not empty; delete it first "
              "or pass --check to verify it", file=sys.stderr)
        return 2

    cache = ROOT / ".deps-cache"
    if args.local:
        archive = pathlib.Path(args.local).resolve()
        if not archive.exists():
            print(f"no such archive: {archive}", file=sys.stderr)
            return 2
    else:
        archive = cache / ASSET
        if archive.exists():
            print(f"using cached {archive}")
        else:
            print(f"downloading {args.url}")
            try:
                _download(args.url, archive)
            except urllib.error.HTTPError as exc:
                print(f"download failed: HTTP {exc.code} for {args.url}",
                      file=sys.stderr)
                return 1
            except urllib.error.URLError as exc:
                print(f"download failed: {exc.reason}", file=sys.stderr)
                return 1
            except (KeyboardInterrupt, OSError) as exc:
                print(f"\ndownload interrupted: {exc}", file=sys.stderr)
                archived = archive.with_suffix(archive.suffix + ".part")
                if archived.exists():
                    print(f"partial file kept at {archived}", file=sys.stderr)
                return 1

    digest = _sha256(archive)
    print(f"sha256 {digest}")
    expected = args.sha256
    if not expected and not args.local:
        try:
            with urllib.request.urlopen(f"{args.url}.sha256") as resp:
                expected = resp.read().decode().split()[0]
        except (urllib.error.URLError, IndexError):
            expected = ""
    if expected and expected.lower() != digest:
        print(f"checksum mismatch: expected {expected}", file=sys.stderr)
        return 1
    if not expected:
        print("no published checksum to compare against", file=sys.stderr)

    print(f"extracting into {dest}")
    _extract(archive, dest)
    if not args.keep and not args.local and archive.exists():
        cache.mkdir(exist_ok=True)
        print(f"archive kept in {cache} (delete it to reclaim space)")
    return _check(dest)


if __name__ == "__main__":
    sys.exit(main())
