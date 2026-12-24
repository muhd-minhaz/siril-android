"""Download and assemble the native dependencies in ``deps/`` from upstream.

Nothing large is committed to git. Everything the build needs is fetched from
its public source and checked against the SHA-256 published in the package
index:

- Termux aarch64 ``.deb`` packages (glib/gtk3, GSL, FFTW, cfitsio, wcslib,
  cairo, libraw, libtiff, libjpeg, libpng, exiv2, curl, lcms2, X11/xcb, ...)
- the Termux X11 packages (GTK3 and the X extensions it needs)
- the Termux CPython 3.14 build, its extension modules, numpy, scipy,
  onnxruntime, Pillow, psutil and matplotlib (with contourpy/kiwisolver/qhull)
- OpenCV's official Android SDK 4.10.0
- the pure-Python wheels that ship inside the APK
- repacked manylinux wheels (astropy, pyerfa, PyYAML, astropy-healpix, lz4,
  PyWavelets) patched for Android by ``tools/patch_manylinux.py``

Stages
------
``download``  (default) fetch and unpack the packages above into ``deps/``
``assemble``  rebuild ``assets/python-{stdlib,site,pip,extra}.zip`` and the
              Python shared objects in ``jniLibs/arm64-v8a`` from ``deps/``
``native``    print (or run, with ``--run``) the NDK build steps for the
              libraries that must be compiled: glib, cairo and the CMake set

Examples
--------
::

    python tools/fetch_deps.py                  # download everything
    python tools/fetch_deps.py termux x11       # only the C libraries
    python tools/fetch_deps.py --list           # show what would be fetched
    python tools/fetch_deps.py --offline        # use deps/downloads only
    python tools/fetch_deps.py assemble         # zips + jniLibs from deps/
    python tools/fetch_deps.py native --run     # run the build scripts

After a full run, ``python collect_libs.py`` and a Gradle build complete the
APK. See README.md ("Native dependencies") for the toolchain requirements.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
# Tracked control files (lists, indexes, source wheels) always live in the
# checkout; the tree they describe can be redirected with SIRIL_DEPS_ROOT so
# the build scripts, collect_libs.py and CMake all agree on one location.
LISTS = os.path.join(ROOT, "deps")
DEPS = os.path.abspath(os.environ.get("SIRIL_DEPS_ROOT") or LISTS)
CACHE = os.path.join(DEPS, "downloads")
PREFIX = os.path.join(DEPS, "arm64-v8a")
ASSETS = os.path.join(ROOT, "android", "app", "src", "main", "assets")
JNI = os.path.join(ROOT, "android", "app", "src", "main", "jniLibs",
                   "arm64-v8a")

TERMUX_BASE = "https://packages.termux.dev/apt/termux-main"
TERMUX_DIST = TERMUX_BASE + "/dists/stable/main/binary-aarch64"
TERMUX_X11_BASE = "https://packages.termux.dev/apt/termux-x11"
TERMUX_X11_DIST = TERMUX_X11_BASE + "/dists/x11/main/binary-aarch64"
OPENCV_VERSION = "4.10.0"
OPENCV_URL = ("https://github.com/opencv/opencv/releases/download/"
              f"{OPENCV_VERSION}/opencv-{OPENCV_VERSION}-android-sdk.zip")
TERMUX_USR = "data/data/com.termux/files/usr"

# Termux package -> directory name under deps/python, matching the layout the
# packaging step expects. Anything not listed keeps its package name.
PYTHON_DIRS = {
    "python": "py",
    "python-static": "pystatic",
    "python-numpy": "numpy",
    "python-scipy": "scipy",
    "python-onnxruntime": "onnxruntime",
    "python-pillow": "pillow",
    "python-psutil": "psutil",
    "python-contourpy": "contourpy",
    "python-kiwisolver": "kiwisolver",
    "python-cryptography": "cryptography",
    "libc++": "libcxx",
    "libopenblas": "openblas",
}

# Site-package trees extracted from Termux debs, in the order they are merged
# into python-site.zip. These are the compiled modules that have no Android
# wheels on PyPI; the pure-Python helpers come from PyPI below.
TERMUX_SITE_TREES = ["numpy", "scipy", "onnxruntime", "pillow", "psutil",
                     "matplotlib", "contourpy", "kiwisolver",
                     "cryptography"]

# aarch64 manylinux wheels repacked for Android by tools/patch_manylinux.py
# (astropy, pyerfa, PyYAML, ...). Downloaded from deps/wheels-manylinux.txt.
MANYLINUX_SITE = os.path.join(DEPS, "python", "site-manylinux")
MANYLINUX_WHEELS = os.path.join(LISTS, "wheels-manylinux.txt")

# Pure-Python packages required by the Python assets. numpy, scipy,
# onnxruntime, Pillow, psutil and matplotlib come from the Termux debs; the
# rest come from PyPI. skywrapped is the support package of the SkyWrapped
# script; it is a plain py3-none-any wheel.
SITE_PACKAGES = ["requests", "urllib3", "idna", "certifi", "packaging",
                 "charset_normalizer", "skywrapped"]

UA = {"User-Agent": "siril-android-fetch-deps/1.0"}


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def _read_list(path):
    if not os.path.exists(path):
        raise SystemExit(f"missing package list: {path}")
    packages = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.split("#", 1)[0].strip()
            if line:
                packages.append(line)
    return packages


def _parse_index(path):
    """Debian Packages index -> {package: (filename, sha256, size)}."""
    if not os.path.exists(path):
        raise SystemExit(f"missing package index: {path}\n"
                         "fetch it once with --refresh-index")
    entries = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        block = {}
        for raw in fh:
            line = raw.rstrip("\r\n")
            if not line.strip():
                _add_entry(entries, block)
                block = {}
                continue
            if line.startswith(" ") or ":" not in line:
                continue
            key, _, value = line.partition(":")
            block[key.strip()] = value.strip()
        _add_entry(entries, block)
    return entries


def _add_entry(entries, block):
    name = block.get("Package")
    filename = block.get("Filename")
    if not name or not filename:
        return
    size = block.get("Size")
    entries[name] = (filename, block.get("SHA256", ""),
                     int(size) if size and size.isdigit() else None)


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _human(n):
    return f"{n / 1048576:.1f} MB"


def _cache_path(filename):
    """Cache path for an upstream file name.

    Debian versions carry an epoch (``exiv2_2:0.28.9_aarch64.deb``) and
    Windows refuses to create a file with ``:`` in its name, so illegal
    characters are folded to ``_`` in the cache only; the URL keeps the
    original name.
    """
    return os.path.join(CACHE, re.sub(r'[:*?"<>|]', "_", filename))


def _download(url, dest, sha256="", size=None):
    """Fetch ``url`` to ``dest`` unless a verified copy is already there."""
    name = os.path.basename(dest)
    if os.path.exists(dest):
        if size is not None and os.path.getsize(dest) != size:
            print(f"  ! {name}: size mismatch, downloading again")
            os.remove(dest)
        elif sha256 and _sha256(dest) != sha256:
            print(f"  ! {name}: checksum mismatch, downloading again")
            os.remove(dest)
        else:
            print(f"  = {name} (cached)")
            return dest
    if _OFFLINE:
        raise SystemExit(f"--offline but {name} is not in {CACHE}")

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    print(f"  > {name} ({_human(size) if size else 'unknown size'})")
    req = urllib.request.Request(url, headers=UA)
    started = time.time()
    try:
        with urllib.request.urlopen(req) as resp, open(part, "wb") as out:
            total = size or int(resp.headers.get("Content-Length") or 0)
            done = 0
            next_report = 8 << 20
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if done >= next_report:
                    rate = done / max(time.time() - started, 1e-6) / 1048576
                    pct = f" {done * 100 // total:3d}%" if total else ""
                    print(f"    {_human(done)}{pct}  {rate:.1f} MB/s")
                    next_report += 8 << 20
    except urllib.error.HTTPError as exc:
        os.path.exists(part) and os.remove(part)
        raise SystemExit(f"download failed: HTTP {exc.code} for {url}")
    except urllib.error.URLError as exc:
        os.path.exists(part) and os.remove(part)
        raise SystemExit(f"download failed: {exc.reason} for {url}")
    if sha256:
        got = _sha256(part)
        if got != sha256:
            os.remove(part)
            raise SystemExit(f"checksum mismatch for {name}\n"
                             f"  expected {sha256}\n  got      {got}")
    os.replace(part, dest)
    return dest


def _deb_data_tar(deb_path):
    """Return an open TarFile for the data member of a .deb (an ar archive)."""
    with open(deb_path, "rb") as fh:
        if fh.read(8) != b"!<arch>\n":
            raise SystemExit(f"{deb_path} is not a .deb archive")
        while True:
            header = fh.read(60)
            if len(header) < 60:
                break
            name = header[:16].decode("ascii", "replace").strip().rstrip("/")
            size = int(header[48:58].decode("ascii").strip())
            offset = fh.tell()
            if name.startswith("data.tar"):
                fh.seek(offset)
                payload = fh.read(size)
                break
            fh.seek(offset + size + (size & 1))
        else:
            raise SystemExit(f"{deb_path} has no data.tar member")
    import io
    return tarfile.open(fileobj=io.BytesIO(payload))


_PENDING_LINKS = []


def _make_symlink(path, linkname):
    """Create ``path`` -> ``linkname``; queue a copy on unprivileged Windows."""
    if os.path.lexists(path):
        os.remove(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        os.symlink(linkname, path)
        return True
    except (OSError, NotImplementedError):
        _PENDING_LINKS.append((path, linkname))
        return False


def _resolve_links(label=""):
    """Materialise queued symlinks as copies (Windows without Developer Mode).

    A link target can live in a package that is unpacked later, so this is
    called repeatedly and only reports the ones it could resolve.
    """
    pending, _PENDING_LINKS[:] = list(_PENDING_LINKS), []
    resolved = 0
    for path, linkname in pending:
        src = os.path.normpath(os.path.join(os.path.dirname(path), linkname))
        if not os.path.isfile(src):
            _PENDING_LINKS.append((path, linkname))
            continue
        shutil.copy2(src, path)
        resolved += 1
    if resolved:
        print(f"  links: {resolved} symlinks written as copies{label}")
    return resolved


def _extract_deb(deb_path, dest, keep_prefix=False):
    """Unpack a Termux package under ``dest``.

    With ``keep_prefix`` the archive's ``data/data/com.termux/files/usr``
    prefix is preserved (needed by the Python tree, which the packaging step
    reads at that exact path); otherwise only ``lib``, ``include`` and
    ``share`` are kept and the prefix is dropped.
    """
    with _deb_data_tar(deb_path) as tar:
        for member in tar.getmembers():
            if not (member.isfile() or member.issym()):
                continue
            name = member.name
            if name.startswith("./"):
                name = name[2:]
            if not name.startswith(TERMUX_USR + "/"):
                continue
            rel = name[len(TERMUX_USR) + 1:]
            if rel.split("/")[0] not in ("lib", "include", "share"):
                continue
            archive_path = name if keep_prefix else rel
            # tarfile refuses ".." itself; this is belt and braces.
            if os.path.normpath(archive_path).startswith(".."):
                continue
            target = os.path.join(dest, *archive_path.split("/"))
            if member.issym():
                _make_symlink(target, member.linkname)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            src = tar.extractfile(member)
            if src is None:
                continue
            with src, open(target, "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            try:
                os.chmod(target, member.mode & 0o777)
            except OSError:
                pass
    _resolve_links()


# --------------------------------------------------------------------------
# stages
# --------------------------------------------------------------------------
def stage_debs(packages, index_path, base_url, work_dir, label):
    index = _parse_index(index_path)
    downloaded = unpacked = 0
    for pkg in packages:
        entry = index.get(pkg) or index.get(pkg.replace("libc++", "libcxx"))
        if entry is None:
            print(f"  ! {pkg}: not in {os.path.basename(index_path)}, skipped")
            continue
        filename, sha, size = entry
        deb = _cache_path(os.path.basename(filename))
        _download(f"{base_url}/{filename}", deb, sha, size)
        downloaded += 1
        dest = os.path.join(work_dir, f"x-{pkg}")
        stamp = os.path.join(dest, ".unpacked")
        if os.path.exists(stamp) and os.path.getsize(stamp) == size:
            continue
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        os.makedirs(dest)
        _extract_deb(deb, dest)
        with open(stamp, "w", encoding="utf-8") as fh:
            fh.write(str(size))
        unpacked += 1
        print(f"    unpacked {pkg}")
    print(f"  {label}: {downloaded} packages cached, {unpacked} unpacked")


def stage_termux():
    packages = _read_list(os.path.join(LISTS, "packages-termux.txt"))
    print(f"termux: {len(packages)} packages into deps/arm64-v8a")
    stage_debs(packages, os.path.join(LISTS, "termux-Packages.txt"),
               TERMUX_BASE, os.path.join(DEPS, "termux"), "termux")
    # The prefix is the union of lib/, include/ and share/ from every package.
    _collect_prefix(os.path.join(DEPS, "termux"))
    _pin_openssl3_links()


def _pin_openssl3_links():
    """Point unversioned libssl/libcrypto at OpenSSL 3 for engine/libcurl.

    Termux's ``openssl`` package is OpenSSL 4 (libssl.so.4/libcrypto.so.4),
    which the Python 3.14 build needs, while libcurl/libssh2 in the prefix
    were linked against OpenSSL 3 and request OPENSSL_3.* symbol versions.
    Both packages are unpacked side by side, so choose OpenSSL 3 for the
    unversioned names; tools/patch_sonames.py ships OpenSSL 4 as
    libssl4.so/libcrypto4.so for the Python extension modules.
    """
    lib = os.path.join(PREFIX, "lib")
    for name, target in (("libssl.so", "libssl.so.3"),
                         ("libcrypto.so", "libcrypto.so.3")):
        src = os.path.join(lib, target)
        if not os.path.isfile(src):
            raise SystemExit(f"{target} is missing; add openssl3 to "
                             "deps/packages-termux.txt")
        dst = os.path.join(lib, name)
        if os.path.lexists(dst):
            os.remove(dst)
        _make_symlink(dst, target)
    _resolve_links(" (OpenSSL 3)")


def stage_x11():
    packages = _read_list(os.path.join(LISTS, "packages-termux-x11.txt"))
    print(f"x11: {len(packages)} packages into deps/arm64-v8a")
    stage_debs(packages, os.path.join(LISTS, "termux-x11-Packages.txt"),
               TERMUX_X11_BASE, os.path.join(DEPS, "termux-x11"), "x11")
    _collect_prefix(os.path.join(DEPS, "termux-x11"))


def _collect_prefix(src_root):
    """Merge every unpacked package's usr/{lib,include,share} into the prefix."""
    copied = 0
    for entry in sorted(os.listdir(src_root)):
        if not entry.startswith("x-"):
            continue
        pkg_root = os.path.join(src_root, entry)
        for sub in ("lib", "include", "share"):
            src = os.path.join(pkg_root, sub)
            if not os.path.isdir(src):
                continue
            dst = os.path.join(PREFIX, sub)
            os.makedirs(dst, exist_ok=True)
            for dirpath, _, names in os.walk(src):
                rel = os.path.relpath(dirpath, src)
                target_dir = os.path.join(dst, rel) if rel != "." else dst
                os.makedirs(target_dir, exist_ok=True)
                for name in names:
                    s = os.path.join(dirpath, name)
                    d = os.path.join(target_dir, name)
                    if os.path.lexists(d):
                        continue
                    if os.path.islink(s):
                        try:
                            os.symlink(os.readlink(s), d)
                        except (OSError, NotImplementedError):
                            pass
                        continue
                    shutil.copy2(s, d)
                    copied += 1
    print(f"  prefix: {copied} new files in deps/arm64-v8a")


def stage_python():
    packages = _read_list(os.path.join(LISTS, "packages-python.txt"))
    # The CPython, numpy and extension-module packages come from the same
    # Termux main repository as the C libraries, so one index covers both.
    index_path = os.path.join(LISTS, "termux-Packages.txt")
    index = _parse_index(index_path)
    print(f"python: {len(packages)} packages into deps/python")
    for pkg in packages:
        entry = index.get(pkg)
        if entry is None:
            print(f"  ! {pkg}: not in termux-Packages.txt, skipped")
            continue
        filename, sha, size = entry
        deb = _cache_path(os.path.basename(filename))
        _download(f"{TERMUX_BASE}/{filename}", deb, sha, size)
        dest = os.path.join(DEPS, "python", PYTHON_DIRS.get(pkg, pkg))
        stamp = os.path.join(dest, ".unpacked")
        if os.path.exists(stamp) and os.path.getsize(stamp) == size:
            continue
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        os.makedirs(dest)
        _extract_deb(deb, dest, keep_prefix=True)
        with open(stamp, "w", encoding="utf-8") as fh:
            fh.write(str(size))
        print(f"    unpacked {pkg} -> {os.path.basename(dest)}")
    stage_site()
    stage_manylinux_site()


def stage_site():
    """Assemble deps/python/site-fixed: the pure-Python helpers from PyPI.

    numpy, scipy, onnxruntime, Pillow, psutil and matplotlib are compiled, so
    they are taken straight from their Termux packages (TERMUX_SITE_TREES)
    when ``assemble_site`` builds ``python-site.zip``. This directory only
    holds the wheels that ``sirilpy`` and the community scripts import before
    they can talk to the app.
    """
    site = os.path.join(DEPS, "python", "site-fixed")
    os.makedirs(site, exist_ok=True)

    wheels = _pip_download(SITE_PACKAGES, universal=True)
    unpacked = 0
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as zf:
            for info in zf.infolist():
                if info.filename.endswith("/"):
                    continue
                target = os.path.join(site, *info.filename.split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
                unpacked += 1
        print(f"    {os.path.basename(wheel)}")
    print(f"site: {unpacked} files from {len(wheels)} wheels -> "
          "deps/python/site-fixed")


def _extract_pure_yaml(archive, site):
    """Unpack PyYAML's pure-Python tree (lib/yaml) from its sdist.

    PyPI has no py3-none-any wheel for PyYAML: every published wheel contains
    the compiled ``_yaml`` extension. Astropy only needs the pure-Python API,
    so the sdist's ``lib/yaml`` modules are enough.
    """
    with tarfile.open(archive, "r:gz") as tf:
        members = tf.getmembers()
        top = members[0].name.split("/", 1)[0]
        for member in members:
            parts = member.name.split("/")
            if len(parts) < 4 or parts[0] != top or parts[1] != "lib" \
                    or parts[2] != "yaml" or not member.isfile():
                continue
            target = os.path.join(site, "yaml", *parts[3:])
            os.makedirs(os.path.dirname(target), exist_ok=True)
            source = tf.extractfile(member)
            with source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
        pkg_info = next((m for m in members if m.name.endswith("/PKG-INFO")),
                        None)
        version = "6.0.5"
        if pkg_info is not None:
            with tf.extractfile(pkg_info) as fh:
                metadata = fh.read()
            match = re.search(rb"^Version:\s*(\S+)", metadata, re.M)
            if match:
                version = match.group(1).decode()
            info_dir = os.path.join(site, f"pyyaml-{version}.dist-info")
            os.makedirs(info_dir, exist_ok=True)
            with open(os.path.join(info_dir, "METADATA"), "wb") as fh:
                fh.write(metadata)
            with open(os.path.join(info_dir, "WHEEL"), "w") as fh:
                fh.write("Wheel-Version: 1.0\nGenerator: siril-android\n"
                         "Root-Is-Purelib: true\nTag: py3-none-any\n")


def stage_manylinux_site():
    """Download and unpack the Android-repacked manylinux wheels.

    The objects stay glibc-linked here; ``assemble_site`` runs
    tools/patch_manylinux.py over the tree before it enters python-site.zip.
    """
    entries = []
    for line in _read_list(MANYLINUX_WHEELS):
        parts = line.split()
        if len(parts) != 2:
            raise SystemExit(f"bad line in {MANYLINUX_WHEELS}: {line}")
        entries.append(tuple(parts))
    print(f"manylinux: {len(entries)} wheels -> deps/python/site-manylinux")
    marker = "\n".join(sha for _, sha in entries)
    stamp = os.path.join(MANYLINUX_SITE, ".unpacked")
    if os.path.exists(stamp):
        with open(stamp, encoding="utf-8") as fh:
            if fh.read() == marker:
                print("  = already unpacked")
                return
    if os.path.isdir(MANYLINUX_SITE):
        shutil.rmtree(MANYLINUX_SITE)
    os.makedirs(MANYLINUX_SITE)

    for url, sha in entries:
        name = os.path.basename(url)
        archive = _download(url, _cache_path(name), sha)
        if name.endswith(".whl"):
            with zipfile.ZipFile(archive) as zf:
                for info in zf.infolist():
                    if info.filename.endswith("/") \
                            or "__pycache__" in info.filename:
                        continue
                    target = os.path.join(
                        MANYLINUX_SITE, *info.filename.split("/"))
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with zf.open(info) as src, open(target, "wb") as out:
                        shutil.copyfileobj(src, out, 1 << 20)
        elif name.endswith((".tar.gz", ".tgz")):
            _extract_pure_yaml(archive, MANYLINUX_SITE)
        else:
            raise SystemExit(f"unsupported manylinux archive: {name}")
        print(f"    {name}")
    with open(stamp, "w", encoding="utf-8") as fh:
        fh.write(marker)


def _pip_download(packages, universal=False, dest=None):
    """Download wheels with pip and return the local paths.

    ``universal`` restricts pip to ``*-none-any`` wheels, which is what ARM64
    needs for packages that also publish host-compiled wheels.
    """
    dest = dest or os.path.join(CACHE, "wheels")
    os.makedirs(dest, exist_ok=True)
    before = {n for n in os.listdir(dest) if n.endswith(".whl")}
    cmd = [sys.executable, "-m", "pip", "download", "--no-deps",
           "--only-binary", ":all:", "--dest", dest]
    if universal:
        cmd += ["--platform", "any", "--python-version", "3.14",
                "--implementation", "py", "--abi", "none"]
    cmd += packages
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stdout[-3000:])
        print(result.stderr[-3000:], file=sys.stderr)
        raise SystemExit(f"pip download failed for: {', '.join(packages)}")
    got = {n for n in os.listdir(dest) if n.endswith(".whl")}
    return [os.path.join(dest, n) for n in sorted(got)]


def stage_opencv():
    print(f"opencv: Android SDK {OPENCV_VERSION} -> deps/opencv")
    zip_path = _download(OPENCV_URL, os.path.join(CACHE,
                                                  os.path.basename(OPENCV_URL)))
    dest = os.path.join(DEPS, "opencv", f"OpenCV-android-sdk")
    stamp = os.path.join(dest, ".unpacked")
    if os.path.exists(stamp):
        print("  = already unpacked")
        return
    wanted = ("sdk/native/jni/", "sdk/native/libs/arm64-v8a/",
              "sdk/native/staticlibs/arm64-v8a/",
              "sdk/native/3rdparty/libs/arm64-v8a/")
    count = 0
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename
            if not name.startswith("OpenCV-android-sdk/"):
                continue
            rel = name[len("OpenCV-android-sdk/"):]
            if not rel.startswith(wanted) or rel.endswith("/"):
                continue
            target = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            count += 1
            if count % 200 == 0:
                print(f"    {count} files")
    with open(os.path.join(dest, ".unpacked"), "w") as fh:
        fh.write(OPENCV_VERSION)
    print(f"  unpacked {count} arm64-v8a files")


def stage_wheels():
    """Download the pure-Python wheels the APK ships (deps/pure-wheels)."""
    dest = os.path.join(LISTS, "pure-wheels")
    os.makedirs(dest, exist_ok=True)
    def dist(name):
        if name.endswith(".whl"):
            name = name.split("-", 1)[0]
        return re.sub(r"[-_.]+", "-", name).lower()

    packages = {}
    for name in sorted(os.listdir(dest)):
        if name.endswith(".whl"):
            packages[dist(name)] = name
    wanted = ["pytz", "tifffile", "platformdirs", "appdirs", "tzlocal",
              "send2trash", "exifread", "largestinteriorrectangle", "imageio",
              "fonttools", "cycler", "pyparsing", "python-dateutil", "six",
              "astroquery", "pyvo", "keyring", "beautifulsoup4", "soupsieve",
              "html5lib", "webencodings", "jaraco.classes",
              "jaraco.functools", "jaraco.context", "more-itertools",
              "typing-extensions", "asdf", "asdf-standard", "asdf-astropy",
              "asdf-coordinates-schemas", "asdf-transform-schemas",
              "asdf-wcs-schemas", "gwcs", "jmespath", "semantic-version",
              "attrs", "watchdog", "qt-themes", "qtpy", "astrot3k-common",
              "smbprotocol", "pyspnego", "pycparser"]
    missing = [w for w in wanted if dist(w) not in packages]
    if not missing:
        print(f"wheels: all {len(wanted)} present in deps/pure-wheels")
        return
    print(f"wheels: downloading {', '.join(missing)} from PyPI")
    _pip_download(missing, universal=True, dest=dest)


def stage_pipwheel():
    """Ensure deps/python/pipwheel holds the pip wheel shipped as pip.zip."""
    dest = os.path.join(DEPS, "python", "pipwheel")
    os.makedirs(dest, exist_ok=True)
    if any(n.startswith("pip-") and n.endswith(".whl")
           for n in os.listdir(dest)):
        print("pipwheel: pip wheel already in deps/python/pipwheel")
        return
    print("pipwheel: downloading pip from PyPI")
    _pip_download(["pip"], universal=True, dest=dest)


# --------------------------------------------------------------------------
# assemble the APK-side assets from deps/
# --------------------------------------------------------------------------
STDLIB_SKIP_DIRS = {"site-packages", "lib-dynload", "dist-packages",
                    "__pycache__", "test", "tests", "idlelib", "tkinter",
                    "turtledemo", "ensurepip", "venv", "idle_test"}
STDLIB_SKIP_PREFIX = ("config-",)


def _py_tree_root(*parts):
    return os.path.join(DEPS, "python", *parts, TERMUX_USR, "lib", "python3.14")


def _write_zip(out_path, entries):
    """entries: iterable of (abs path, archive name). Returns file count."""
    tmp = out_path + ".tmp"
    count = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path, name in entries:
            z.write(path, name)
            count += 1
    os.replace(tmp, out_path)
    print(f"  {os.path.basename(out_path)}: {count} files, "
          f"{_human(os.path.getsize(out_path))}")
    return count


def _walk_files(root, skip_dirs, skip_prefix=(), suffix_skip=(".pyc", ".a",
                                                             ".so", ".o")):
    for dirpath, dirnames, names in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        parts = [] if rel == "." else rel.split(os.sep)
        if any(p in skip_dirs or p.startswith(skip_prefix) for p in parts):
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames
                       if d not in skip_dirs
                       and not d.startswith(skip_prefix)]
        for name in names:
            if name.endswith(suffix_skip):
                continue
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                continue
            yield full


def assemble_stdlib():
    root = _py_tree_root("py")
    if not os.path.isdir(root):
        raise SystemExit("deps/python/py is missing; run the download stage "
                         "first")
    entries = []
    for path in _walk_files(root, STDLIB_SKIP_DIRS, STDLIB_SKIP_PREFIX):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        entries.append((path, rel))
    return _write_zip(os.path.join(ASSETS, "python-stdlib.zip"), entries)


SITE_SKIP_DIRS = {"__pycache__", "tests"}
# Compiled modules stay in the archive: MainActivity replaces every
# site-packages .so with a symlink into jniLibs, so the file (and its path)
# has to exist before the interpreter can import it.
SITE_SUFFIX_SKIP = (".pyc", ".a", ".o")


def _site_tree(name):
    """site-packages directory of an extracted Termux Python package."""
    return os.path.join(_py_tree_root(name), "site-packages")


def _site_roots():
    """Trees merged into python-site.zip, in merge order.

    The Termux packages come first so their copies win over anything left in
    site-fixed from an older tree, then the repacked manylinux wheels.
    """
    roots = [_site_tree(name) for name in TERMUX_SITE_TREES]
    roots.append(MANYLINUX_SITE)
    roots.append(os.path.join(DEPS, "python", "site-fixed"))
    return [r for r in roots if os.path.isdir(r)]


def assemble_site():
    if os.path.isdir(MANYLINUX_SITE):
        from patch_manylinux import patch_tree
        patched, versions = patch_tree(MANYLINUX_SITE)
        if patched:
            print(f"  manylinux: patched {patched} shared objects "
                  f"({versions} glibc version entries cleared)")
    seen = set()
    entries = []
    for root in _site_roots():
        # astropy imports ``astropy.tests.runner`` from its __init__, so the
        # repacked wheels must keep their tests directories. Termux's numpy and
        # scipy test suites are huge and never imported at runtime.
        skip_dirs = ({"__pycache__"} if root == MANYLINUX_SITE
                     else SITE_SKIP_DIRS)
        for path in _walk_files(root, skip_dirs,
                                suffix_skip=SITE_SUFFIX_SKIP):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if rel in seen:
                continue
            seen.add(rel)
            entries.append((path, rel))
    if not entries:
        raise SystemExit("no site-packages content found; run the download "
                         "stage first")
    return _write_zip(os.path.join(ASSETS, "python-site.zip"), entries)


def assemble_pip():
    wheel = None
    wheel_dir = os.path.join(DEPS, "python", "pipwheel")
    if os.path.isdir(wheel_dir):
        for name in sorted(os.listdir(wheel_dir)):
            if name.startswith("pip-") and name.endswith(".whl"):
                wheel = os.path.join(wheel_dir, name)
    if wheel is None:
        raise SystemExit("deps/python/pipwheel has no pip wheel; run "
                         "`python tools/fetch_deps.py python` first")
    tmp = os.path.join(ASSETS, "python-pip.zip.tmp")
    with zipfile.ZipFile(wheel) as src, \
            zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED,
                            compresslevel=9) as out:
        for info in src.infolist():
            if info.filename.endswith("/"):
                continue
            with src.open(info) as fh:
                data = fh.read()
            out.writestr(info.filename, data)
    os.replace(tmp, os.path.join(ASSETS, "python-pip.zip"))
    print(f"  python-pip.zip: from {os.path.basename(wheel)}")


def _site_so_files():
    """(path, path relative to its site-packages tree) of compiled modules.

    Symlinks are skipped: onnxruntime ships ``capi/libonnxruntime.so`` as a
    link to the Termux prefix, which does not exist on the device (the module
    itself is monolithic, so nothing needs that link).
    """
    for name in TERMUX_SITE_TREES + [None]:
        root = MANYLINUX_SITE if name is None else _site_tree(name)
        if not os.path.isdir(root):
            continue
        for dirpath, _, names in os.walk(root):
            for entry in names:
                path = os.path.join(dirpath, entry)
                if entry.endswith(".so") and not os.path.islink(path):
                    rel = os.path.relpath(path, root).replace(os.sep, "/")
                    yield path, rel


def _module_link_name(rel, duplicates):
    """jniLibs name MainActivity links a site-packages module to.

    numpy's module basenames are unique, but scipy ships the same basename in
    two subpackages (``optimize/_zeros`` and
    ``optimize/cython_optimize/_zeros``) and jniLibs is flat, so colliding
    names carry a hash of their path. MainActivity computes the same string.
    The hash goes in the middle: Android's packaging step only takes files
    whose name ends in ``.so``.
    """
    base = rel.rsplit("/", 1)[-1]
    if base not in duplicates:
        return "libpy_" + base
    return "libpy_%s__%s" % (hashlib.sha1(rel.encode()).hexdigest()[:8], base)


def _elf_needed(path):
    """DT_NEEDED entries of a native library, without needing the NDK."""
    from patch_sonames import needed_entries, parse_elf
    with open(path, "rb") as fh:
        data = fh.read()
    parsed = parse_elf(data)
    if not parsed:
        return []
    sections, segs = parsed
    return [name for _, name in needed_entries(data, sections, segs)]


# Provided by Android itself; bundling our own copy would shadow the platform
# one (libc++_shared.so is the exception: nothing guarantees it is installed,
# so the Termux copy is shipped).
SYSTEM_LIBS = {"libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
               "libmediandk.so", "libGLESv2.so", "libEGL.so",
               "libjnigraphics.so", "libstdc++.so"}

# Termux's Python 3.14 links OpenSSL 4 (libssl.so.4 / libcrypto.so.4), while
# the engine and libcurl link OpenSSL 3 (libssl.so / libcrypto.so). Android's
# linker enforces ELF symbol versions (OPENSSL_3.0.0 vs OPENSSL_4.0.0), so the
# two generations cannot share one filename. Ship OpenSSL 4 under these names
# and let tools/patch_sonames.py point _ssl/_hashlib at them.
PYTHON_RENAMED_LIBS = {
    "libssl.so.4": "libssl4.so",
    "libcrypto.so.4": "libcrypto4.so",
}

# Stdlib extensions that cannot load on Android: Termux's ncurses ships no
# libpanelw, so curses.panel stays an ImportError instead of failing the whole
# packaging step.
OPTIONAL_MODULES = {"_curses_panel"}


def _provider_index():
    """basename -> path for every native library the Python side can use.

    The native prefix comes first, then each extracted Termux Python package
    (py, numpy, openblas, libcxx, scipy, onnxruntime, ...), then the compiled
    modules inside the site-packages trees, which one extension module can
    require by plain name.
    """
    index = {}
    dirs = [os.path.join(PREFIX, "lib")]
    py = os.path.join(DEPS, "python")
    if os.path.isdir(py):
        for name in sorted(os.listdir(py)):
            lib = os.path.join(py, name, TERMUX_USR, "lib")
            if os.path.isdir(lib):
                dirs.append(lib)
    for directory in dirs:
        if not os.path.isdir(directory):
            continue
        for entry in sorted(os.listdir(directory)):
            path = os.path.join(directory, entry)
            if os.path.isfile(path) and ".so" in entry:
                index.setdefault(entry, path)
    for path, _rel in _site_so_files():
        index.setdefault(os.path.basename(path), path)
    return index


def _bundle_python_libs(modules):
    """Copy the non-system DT_NEEDED closure of the extension modules.

    numpy links libopenblas, scipy and onnxruntime pull in their own
    libraries; none of them is part of libsiril's closure, so collect_libs.py
    never sees them and a fresh clone would ship modules that cannot dlopen.
    Versioned requests (libz.so.1) fall back to the unversioned library that
    tools/patch_sonames.py rewrites them to.
    """
    index = _provider_index()
    queue = []
    for module in modules:
        queue += [(name, os.path.basename(module))
                  for name in _elf_needed(module)]
    seen, copied, missing = set(), {}, []
    while queue:
        name, parent = queue.pop(0)
        if name in SYSTEM_LIBS or name in seen:
            continue
        if name == "libpy.so":
            # glibc compatibility shim, compiled straight into jniLibs by
            # build_glibc_compat() for the repacked manylinux wheels.
            continue
        seen.add(name)
        src = index.get(name)
        target = name
        if name in PYTHON_RENAMED_LIBS:
            target = PYTHON_RENAMED_LIBS[name]
        elif ".so." in name:
            # tools/patch_sonames.py rewrites versioned requests to the
            # unversioned library, which is the name that ends up in jniLibs
            # (Android only packages files whose name ends in ".so").
            base = name.split(".so.")[0] + ".so"
            if index.get(base) is not None:
                target, src = base, index[base]
        if src is None:
            if parent.split(".cpython-")[0] in OPTIONAL_MODULES:
                continue
            missing.append(f"{name} (needed by {parent})")
            continue
        if target in copied:
            continue
        copied[target] = src
        queue += [(n, target) for n in _elf_needed(src)]
    if missing:
        raise SystemExit("unresolved DT_NEEDED for the Python extension "
                         "modules:\n  " + "\n  ".join(sorted(missing)) +
                         "\nadd the Termux package that provides them to "
                         "deps/packages-*.txt")
    for target, src in sorted(copied.items()):
        shutil.copy2(src, os.path.join(JNI, target))
    print(f"  jniLibs: {len(copied)} libraries for the extension modules")
    return copied


def _ndk_clang():
    ndk_root = _ndk_root()
    if not ndk_root:
        raise SystemExit("NDK not found; set ANDROID_NDK_HOME or "
                         "ANDROID_HOME (see README.md)")
    host = "windows-x86_64" if os.name == "nt" else (
        "darwin-x86_64" if sys.platform == "darwin" else "linux-x86_64")
    clang = os.path.join(ndk_root, "toolchains", "llvm", "prebuilt", host,
                         "bin", "clang.exe" if os.name == "nt" else "clang")
    if not os.path.isfile(clang):
        raise SystemExit(f"the NDK at {ndk_root} has no clang for {host}")
    return clang


def build_python_launcher():
    """Compile the interpreter Siril spawns for `pyscript`.

    Siril starts Python as a child process and Android only extracts `lib*.so`
    from the APK (app data is mounted noexec), so the launcher is an executable
    ELF that happens to be named `libpythonlauncher.so` (jni_bridge.cpp points
    SIRIL_PYTHON_EXE at it). It dlopens libpython3.14.so at run time, which is
    why it needs no NDK python headers.
    """
    clang = _ndk_clang()
    source = os.path.join(ROOT, "android", "app", "src", "main", "cpp",
                          "python_launcher.c")
    target = os.path.join(JNI, "libpythonlauncher.so")
    result = subprocess.run([clang, "--target=aarch64-linux-android29",
                             "-O2", "-fPIE", "-pie", "-o", target, source])
    if result.returncode != 0:
        raise SystemExit("failed to build the Python launcher")
    print(f"  jniLibs: libpythonlauncher.so "
          f"({os.path.getsize(target)} bytes)")


def build_glibc_compat():
    """Compile libpy.so, the glibc shim used by the manylinux wheels.

    Repacked wheels list libpy.so in DT_NEEDED (see tools/patch_manylinux.py),
    so the symbols resolve even though bionic does not expose a dlopen'd
    library's globals to later extension modules.
    """
    clang = _ndk_clang()
    source = os.path.join(ROOT, "android", "app", "src", "main", "cpp",
                          "glibc_compat.c")
    target = os.path.join(JNI, "libpy.so")
    result = subprocess.run(
        [clang, "--target=aarch64-linux-android29", "-O2", "-fPIC", "-shared",
         "-Wl,-soname,libpy.so", "-o", target, source])
    if result.returncode != 0:
        raise SystemExit("failed to build the glibc compatibility library")
    print(f"  jniLibs: libpy.so ({os.path.getsize(target)} bytes)")


def assemble_jnilibs():
    """Copy libpython3.14.so and rename extension modules to libpy_*.so.

    Android only packages files called lib*.so from jniLibs, and the Python
    loader in MainActivity symlinks libpy_x.so back to x.so inside the import
    path; the same rename applies to every compiled module in site-packages.
    """
    python_so = os.path.join(DEPS, "python", "py", TERMUX_USR, "lib",
                             "libpython3.14.so")
    if not os.path.isfile(python_so):
        raise SystemExit("deps/python/py has no libpython3.14.so; run the "
                         "download stage first")
    os.makedirs(JNI, exist_ok=True)
    shutil.copy2(python_so, os.path.join(JNI, "libpython3.14.so"))
    build_python_launcher()
    build_glibc_compat()

    sources = []
    dynload = os.path.join(_py_tree_root("py"), "lib-dynload")
    if os.path.isdir(dynload):
        # _curses_panel cannot load: nothing in the Termux package set ships
        # libpanelw.so.6.
        sources += [os.path.join(dynload, n) for n in os.listdir(dynload)
                    if n.endswith(".so")
                    and n.split(".cpython-")[0] not in OPTIONAL_MODULES]
    # MainActivity maps every module to libpy_<basename>.so, so basenames that
    # appear in more than one subpackage get a path hash (see
    # _module_link_name).
    site_modules = sorted(_site_so_files(), key=lambda item: item[1])
    duplicates = {}
    for _, rel in site_modules:
        base = rel.rsplit("/", 1)[-1]
        duplicates[base] = duplicates.get(base, 0) + 1
    duplicates = {b for b, n in duplicates.items() if n > 1}

    copied = 0
    for src in sources:
        target = os.path.join(JNI, "libpy_" + os.path.basename(src))
        shutil.copy2(src, target)
        copied += 1
    for path, rel in site_modules:
        target = os.path.join(JNI, _module_link_name(rel, duplicates))
        shutil.copy2(path, target)
        copied += 1
        sources.append(path)
    print(f"  jniLibs: libpython3.14.so + {copied} libpy_*.so")
    _bundle_python_libs(sources)
    print("  next: python tools/patch_sonames.py  (unversioned DT_NEEDED)")


def stage_assemble():
    print("assemble: APK assets and jniLibs from deps/")
    assemble_stdlib()
    assemble_site()
    assemble_pip()
    assemble_jnilibs()
    subprocess.run([sys.executable,
                    os.path.join(HERE, "build_python_extra.py")], check=True)


# --------------------------------------------------------------------------
# native build steps
# --------------------------------------------------------------------------
NATIVE_STEPS = [
    ("glib", "bash deps/build_glib.sh",
     "GLib 2.80.5 (patched: no mount/selinux, no bsymbolic)"),
    ("cairo", "bash deps/build_cairo.sh",
     "pixman 0.44.2 + cairo 1.18.2 (pixman backend only)"),
    ("cmake libs", "powershell -File deps/build_cmake_libs.ps1",
     "libpng, expat, libtiff, libjpeg-turbo, lcms2, fftw, GSL, cfitsio, "
     "wcslib, libraw, exiv2, ... via the NDK CMake toolchain"),
    ("siril", "engine", "libsiril.so into <deps>/build-siril (needed by "
     "collect_libs.py)"),
]


def _siril_build_dir():
    return os.path.join(DEPS, "build-siril")


def _find_sdk_tool(names):
    """Locate cmake/ninja on PATH or in the Android SDK's cmake packages."""
    for name in names:
        found = shutil.which(name)
        if found:
            return os.path.dirname(found), found
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get(
        "ANDROID_SDK_ROOT") or os.path.join(
            os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk")
    root = os.path.join(sdk, "cmake")
    if os.path.isdir(root):
        for version in sorted(os.listdir(root), reverse=True):
            bin_dir = os.path.join(root, version, "bin")
            for name in names:
                exe = os.path.join(bin_dir, name + (".exe"
                                                    if os.name == "nt" else ""))
                if os.path.isfile(exe):
                    return bin_dir, exe
    return "", ""


def _ndk_root():
    """Locate the NDK shared by the engine and launcher builds."""
    ndk = os.environ.get("ANDROID_NDK_HOME") or os.environ.get(
        "ANDROID_NDK_ROOT") or ""
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get(
        "ANDROID_SDK_ROOT") or ""
    candidates = [ndk,
                  os.path.join(sdk, "ndk", "27.2.12479018") if sdk else "",
                  os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android",
                               "Sdk", "ndk", "27.2.12479018")]
    return next((c for c in candidates
                 if c and os.path.isfile(os.path.join(
                     c, "build", "cmake", "android.toolchain.cmake"))), "")


def build_engine():
    """Configure and build libsiril.so with the NDK, out of tree."""
    ndk_root = _ndk_root()
    if not ndk_root:
        raise SystemExit("NDK not found; set ANDROID_NDK_HOME or "
                         "ANDROID_HOME (see README.md)")
    bin_dir, cmake = _find_sdk_tool(["cmake"])
    if not cmake:
        raise SystemExit("cmake is not on PATH and not in the Android SDK")
    _, ninja = _find_sdk_tool(["ninja"])
    build = _siril_build_dir()
    os.makedirs(build, exist_ok=True)
    src = os.path.join(ROOT, "android", "app", "src", "main", "cpp")
    configure = [cmake, "-S", src, "-B", build, "-G", "Ninja",
                 "-DCMAKE_TOOLCHAIN_FILE=" + os.path.join(
                     ndk_root, "build", "cmake", "android.toolchain.cmake"),
                 "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-29",
                 "-DCMAKE_BUILD_TYPE=Release",
                 "-DSIRIL_DEPS_ROOT=" + DEPS]
    if ninja:
        configure.append("-DCMAKE_MAKE_PROGRAM=" + ninja)
    elif not shutil.which("ninja"):
        raise SystemExit("ninja is not on PATH and not in the Android SDK")
    print("  " + " ".join(configure))
    result = subprocess.run(configure)
    if result.returncode != 0:
        raise SystemExit("engine configure failed")
    result = subprocess.run([cmake, "--build", build])
    if result.returncode != 0:
        raise SystemExit("engine build failed")
    so = os.path.join(build, "libsiril.so")
    if not os.path.isfile(so):
        raise SystemExit(f"build finished but {so} is missing")
    print(f"  {so} ({_human(os.path.getsize(so))})")


def _find_bash():
    """Locate the POSIX shell used by the native build steps.

    Git Bash is preferred over WSL. `C:\\Windows\\System32\\bash.exe` is the WSL
    stub: it sits on every PATH, so `shutil.which("bash")` finds it even when no
    distro is installed, and its `/mnt/...` path translation breaks the
    meson/NDK steps. A per-user Git (PortableGit unpacked to
    `%LOCALAPPDATA%\\Programs\\Git`, the only option for standard users who
    cannot elevate) is checked last because it is not on PATH by default.
    """
    for guess in (os.path.join(os.environ.get("ProgramFiles", ""), "Git", "bin",
                               "bash.exe"),
                  os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Git",
                               "bin", "bash.exe"),
                  os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                               "Git", "bin", "bash.exe")):
        if guess and os.path.isfile(guess):
            return guess
    return shutil.which("bash") or ""


def stage_native(run=False):
    print("native: libraries that must be compiled with the NDK")
    for name, cmd, note in NATIVE_STEPS:
        print(f"\n  {name}: {note}\n    {cmd}")
    print("\n  These need a POSIX shell with meson+cmake (Git Bash/WSL on "
          "Windows) and NDK 27.2.12479018; deps/env.sh and deps/env.ps1 "
          "resolve the paths from ANDROID_HOME and SIRIL_DEPS_ROOT.")
    if not run:
        print("  re-run with `--run` to execute them in order.")
        return
    for name, cmd, _ in NATIVE_STEPS:
        print(f"\n== {name}: {cmd}")
        if cmd == "engine":
            build_engine()
            continue
        if cmd.startswith("bash "):
            shell = _find_bash()
            if not shell:
                raise SystemExit("bash not found; install Git Bash (Windows) "
                                 "or run this on Linux/macOS")
            argv = [shell, cmd.split(" ", 1)[1]]
        else:
            argv = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", cmd.split(" ", 2)[-1]]
        result = subprocess.run(argv, cwd=ROOT)
        if result.returncode != 0:
            raise SystemExit(f"{name} failed (exit {result.returncode})")


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------
# Files the build genuinely needs. --check walks these so a half-finished
# download is caught in a second instead of inside a 15-minute Gradle build.
REQUIRED = [
    "arm64-v8a/include/glib-2.0/glib.h",
    "arm64-v8a/include/gtk-3.0/gtk/gtk.h",
    "arm64-v8a/include/gsl/gsl_math.h",
    "arm64-v8a/lib/libglib-2.0.so",
    "arm64-v8a/lib/libcfitsio.so",
    "arm64-v8a/lib/libraw.so",
    "arm64-v8a/lib/libwcs.so",
    "arm64-v8a/lib/libgtk-3.so",
    "opencv/OpenCV-android-sdk/sdk/native/jni/OpenCVConfig.cmake",
    "python/py/data/data/com.termux/files/usr/lib/libpython3.14.so",
    "python/numpy/data/data/com.termux/files/usr/lib/python3.14/site-packages/numpy",
    "python/scipy/data/data/com.termux/files/usr/lib/python3.14/site-packages/scipy",
    "python/onnxruntime/data/data/com.termux/files/usr/lib/python3.14/"
    "site-packages/onnxruntime",
    "python/pillow/data/data/com.termux/files/usr/lib/python3.14/"
    "site-packages/PIL",
    "python/psutil/data/data/com.termux/files/usr/lib/python3.14/"
    "site-packages/psutil",
    "python/matplotlib/data/data/com.termux/files/usr/lib/python3.14/"
    "site-packages/matplotlib",
    "python/contourpy/data/data/com.termux/files/usr/lib/python3.14/"
    "site-packages/contourpy",
    "python/kiwisolver/data/data/com.termux/files/usr/lib/python3.14/"
    "site-packages/kiwisolver",
    "arm64-v8a/lib/libqhull_r.so",
    "python/site-fixed/requests",
    "python/site-manylinux/astropy",
    "python/site-manylinux/erfa",
    "python/site-manylinux/astropy_iers_data",
    "python/site-manylinux/astropy_healpix",
    "python/site-manylinux/lz4",
    "python/site-manylinux/pywt",
    "python/site-manylinux/yaml",
    "pure-wheels/tifffile-2026.3.3-py3-none-any.whl",
]


def check_tree():
    missing = [rel for rel in REQUIRED
               if not os.path.exists(os.path.join(DEPS, *rel.split("/")))]
    libs = os.path.join(DEPS, "arm64-v8a", "lib")
    found = len([n for n in os.listdir(libs) if n.endswith(".so")]) \
        if os.path.isdir(libs) else 0
    engine = os.path.join(DEPS, "build-siril", "libsiril.so")
    print(f"dependency root: {DEPS}")
    print(f"libraries      : {found} .so in arm64-v8a/lib")
    print(f"engine         : "
          f"{'libsiril.so present' if os.path.isfile(engine) else 'not built yet'}")
    if missing:
        print(f"incomplete: {len(missing)} path(s) missing", file=sys.stderr)
        for rel in missing:
            print(f"  missing {rel}", file=sys.stderr)
        print("\nrun: python tools/fetch_deps.py --all", file=sys.stderr)
        return 1
    print("dependency tree looks complete")
    return 0


STAGES = {
    "termux": stage_termux,
    "x11": stage_x11,
    "python": stage_python,
    "manylinux": stage_manylinux_site,
    "opencv": stage_opencv,
    "wheels": stage_wheels,
    "pipwheel": stage_pipwheel,
    "assemble": stage_assemble,
}


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="stages: " + ", ".join(list(STAGES) + ["native"]))
    ap.add_argument("stages", nargs="*", default=[],
                    help="termux, x11, python, opencv, wheels, assemble, "
                         "native (default: all download stages)")
    ap.add_argument("--all", action="store_true",
                    help="every stage including assemble")
    ap.add_argument("--list", action="store_true",
                    help="print the packages that would be fetched")
    ap.add_argument("--offline", action="store_true",
                    help="fail instead of downloading (use deps/downloads)")
    ap.add_argument("--refresh-index", action="store_true",
                    help="re-download the Termux package indexes and exit")
    ap.add_argument("--no-refresh", action="store_true",
                    help="use the checked-in indexes instead of the live ones")
    ap.add_argument("--run", action="store_true",
                    help="with the native stage: execute the build scripts")
    ap.add_argument("--check", action="store_true",
                    help="verify an existing dependency tree and exit")
    args = ap.parse_args()

    if args.check:
        return check_tree()

    if args.list:
        print("termux packages:",
              len(_read_list(os.path.join(LISTS, "packages-termux.txt"))))
        for pkg in _read_list(os.path.join(LISTS, "packages-termux.txt")):
            print("  ", pkg)
        print("x11 packages:")
        for pkg in _read_list(os.path.join(LISTS, "packages-termux-x11.txt")):
            print("  ", pkg)
        print("python packages:")
        for pkg in _read_list(os.path.join(LISTS, "packages-python.txt")):
            print("  ", pkg)
        print("manylinux wheels:")
        for line in _read_list(MANYLINUX_WHEELS):
            print("  ", line.split()[0].rsplit("/", 1)[-1])
        print("opencv:", OPENCV_URL)
        return 0

    if args.refresh_index:
        _refresh_indexes()
        return 0

    stages = args.stages or (["termux", "x11", "python", "opencv", "wheels",
                              "pipwheel"]
                             + (["assemble"] if args.all else []))
    if "all" in stages:
        stages = ["termux", "x11", "python", "opencv", "wheels", "pipwheel",
                  "assemble"]

    global _OFFLINE
    _OFFLINE = args.offline

    fetch = {s for s in stages if s in ("termux", "x11", "python")}
    if fetch and not args.offline and not args.no_refresh:
        _refresh_indexes(only=fetch)

    for name in stages:
        if name == "native":
            stage_native(run=args.run)
            continue
        fn = STAGES.get(name)
        if fn is None:
            raise SystemExit(f"unknown stage: {name} "
                             f"(known: {', '.join(list(STAGES) + ['native'])})")
        fn()
    return 0


_OFFLINE = False


def _refresh_indexes(only=None):
    """Pull the current Termux package indexes into deps/.

    The repository keeps only the newest version of every package, so the
    checked-in indexes are a fallback: downloading always refreshes them
    first, otherwise a perfectly valid package name resolves to a file that
    upstream has already pruned (HTTP 404).
    """
    print("refreshing Termux package indexes")
    names = set(only) if only else {"termux", "x11", "python"}
    targets = []
    if names & {"termux", "python"}:
        # One main-repo index serves both the C library and Python stages.
        targets.append((TERMUX_DIST,
                        [os.path.join(LISTS, "termux-Packages.txt")]))
    if "x11" in names:
        targets.append((TERMUX_X11_DIST,
                        [os.path.join(LISTS, "termux-x11-Packages.txt")]))
    for base, dests in targets:
        data = _fetch_index(base)
        for dest in dests:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, dest)
            print(f"  {os.path.basename(dest):26s} {_human(len(data))}")


def _fetch_index(base):
    """Download Packages.gz (falling back to the plain file) and decompress."""
    for name, opener in (("Packages.gz", "gz"), ("Packages", None)):
        url = f"{base}/{name}"
        req = urllib.request.Request(url, headers=UA)
        try:
            with urllib.request.urlopen(req) as resp:
                data = resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            raise SystemExit(f"index refresh failed: HTTP {exc.code} {url}")
        except urllib.error.URLError as exc:
            raise SystemExit(f"index refresh failed: {exc.reason} {url}")
        if opener == "gz":
            import gzip
            data = gzip.decompress(data)
        return data
    raise SystemExit(f"no package index found under {base}")


if __name__ == "__main__":
    sys.exit(main())
