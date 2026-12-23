"""Offline smoke test for community script GUIs against the PyQt6 shim.

Runs each script's module-level code and widget-tree construction on a desktop
Python, with the shim's socket bridge pointed at a small local server so
``show``/``update``/``tree`` messages can be counted. ``sirilpy`` is the real
bundled package with a disconnected transport, so scripts see exactly the API
surface that ships in the APK.

Usage::

    python tools/gui_probe.py --repo /path/to/siril-scripts
    python tools/gui_probe.py --repo /path/to/siril-scripts --only VeraLux
    python tools/gui_probe.py --repo /path/to/siril-scripts \
        --script VeraLux/VeraLux_Starting_Point.py -v

Verdicts:

``PASS``    reached ``QApplication.exec()``, opened a dialog, or sent ``show``
``DEPS``    asked for a package the runtime does not ship (cv2, matplotlib, ...)
``TK``      tkinter-based script; Tk does not exist on Android
``EXIT``    ran its own logic and stopped (no image/sequence/selection)
``HOSTPY``  uses syntax newer than the host interpreter (runs on device 3.14)
``FAIL``    raised a traceback, i.e. a real shim or packaging gap
``TIMEOUT`` did not finish within ``--timeout`` seconds

Only ``FAIL`` blocks a release; ``DEPS`` is the known dependency wall recorded
in SCRIPT_COMPAT.md.
"""
import argparse
import io
import json
import os
import pathlib
import runpy
import socket
import subprocess
import sys
import tempfile
import threading
import types

HERE = os.path.dirname(os.path.abspath(__file__))
SHIM_ROOT = os.path.abspath(os.path.join(
    HERE, "..", "android", "app", "src", "main", "assets", "pyqt6-shim"))
ASSETS_ROOT = os.path.abspath(os.path.join(
    HERE, "..", "android", "app", "src", "main", "assets"))

# Packages the bundled runtime really provides; everything else the scripts
# ask for is treated as absent, matching the device behaviour. This mirrors
# deps/python/site-fixed (requests and its prerequisites, packaging,
# skywrapped), the Termux site trees (numpy, scipy, onnxruntime, pillow,
# psutil, matplotlib with contourpy/kiwisolver), the repacked manylinux
# wheels (astropy, pyerfa/erfa, PyYAML, astropy-iers-data, astropy-healpix,
# lz4, PyWavelets) and deps/python-extra (the pure-Python helpers built by
# tools/build_python_extra.py, including astroquery and asdf). cv2, torch and
# friends are genuinely absent on Android/ARM64, so they must stay out.
BUNDLED = {
    "pyqt6", "pyside6", "numpy", "scipy", "onnxruntime", "skywrapped", "requests",
    "packaging", "tifffile", "tiffile", "imageio", "send2trash", "pytz",
    "platformdirs", "appdirs", "tzlocal", "exifread",
    "largestinteriorrectangle", "certifi", "idna", "urllib3",
    "charset-normalizer", "charset_normalizer", "pillow", "PIL", "psutil",
    "astropy", "erfa", "pyerfa", "yaml", "pyyaml", "astropy_iers_data",
    "astropy_healpix", "astropy-healpix", "lz4", "pywt", "pywavelets",
    "matplotlib", "contourpy", "kiwisolver", "astroquery", "pyvo", "keyring",
    "beautifulsoup4", "html5lib", "asdf", "asdf-astropy", "gwcs",
    "fonttools", "cycler", "pyparsing", "python-dateutil", "six",
    "watchdog", "qt_themes", "qtpy",
    "astrot3k-common", "smbprotocol", "pyspnego", "cryptography",
}


def _install_sirilpy(tmpdir):
    """Load the bundled sirilpy and replace its transport with no-ops.

    The probe uses the real package rather than a hand-written mock: scripts
    then see exactly the enums, models and helper functions that ship in the
    APK, so a missing name is a genuine packaging gap. Only the connection and
    image-transfer methods are swapped, because no Siril process exists here.
    """
    import importlib.util

    import numpy as np

    pkg = os.path.join(ASSETS_ROOT, "python-sirilpy")
    if os.name == "nt":
        for name in ("win32file", "win32event", "pywintypes", "winerror"):
            sys.modules.setdefault(name, types.ModuleType(name))

    if "sirilpy" not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            "sirilpy", os.path.join(pkg, "__init__.py"),
            submodule_search_locations=[pkg])
        module = importlib.util.module_from_spec(spec)
        sys.modules["sirilpy"] = module
        spec.loader.exec_module(module)
    s = sys.modules["sirilpy"]

    missing_path = os.path.join(tmpdir, "probe_missing.txt")
    image_path = os.path.join(tmpdir, "test.fit")

    # Scripts that inspect the currently loaded image (GPS_Measure and
    # friends) open sirilpy.get_image_filename() directly. Give them a real
    # tiny FITS file with a couple of bright stars instead of a dead path.
    def _write_test_fits(path):
        import struct
        w = h = 64
        yy, xx = np.mgrid[0:h, 0:w]
        data = np.full((h, w), 0.05, dtype=np.float32)
        for cx, cy, amp, sig in ((20, 20, 5.0, 1.8), (43, 38, 3.0, 1.5),
                                 (30, 49, 2.0, 1.3)):
            data += (amp * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2)
                                  / (2.0 * sig ** 2))).astype(np.float32)
        cards = [
            "SIMPLE  =                    T",
            "BITPIX  =                  -32",
            "NAXIS   =                    2",
            f"NAXIS1  = {w:20d}",
            f"NAXIS2  = {h:20d}",
            "BUNIT   = 'ADU     '",
            "END",
        ]
        header = "".join(c.ljust(80) for c in cards).encode("ascii")
        header += b" " * ((-len(header)) % 2880)
        payload = np.ascontiguousarray(data, dtype=">f4").tobytes()
        payload += b"\x00" * ((-len(payload)) % 2880)
        with open(path, "wb") as fh:
            fh.write(header + payload)

    _write_test_fits(image_path)

    def _note_missing(name):
        with open(missing_path, "a", encoding="utf-8") as fh:
            fh.write(str(name) + "\n")

    def _fake_stats():
        st = s.ImageStats()
        st.mean = 0.2
        st.median = 0.15
        st.sigma = 0.05
        st.min = 0.0
        st.max = 1.0
        st.mad = 0.02
        st.sqrtbwmv = 0.02
        st.location = 0.15
        st.scale = 0.02
        st.normValue = 1.0
        return st

    def _fake_image(width=256, height=256, channels=3):
        fit = s.FFit()
        ramp = np.linspace(0.04, 0.85, channels * height * width,
                           dtype=np.float32)
        fit.data = ramp.reshape(channels, height, width)
        fit.header = "SIMPLE  = T\nEND\n"
        fit.keywords.filter = "L"
        fit.keywords.object = "M31"
        fit.keywords.instrume = "CAM"
        fit.keywords.telescop = "SCOPE"
        fit.keywords.focal_length = 500.0
        fit.keywords.pixel_size_x = 3.76
        fit.keywords.pixel_size_y = 3.76
        fit.stats = [_fake_stats() for _ in range(channels)]
        return fit

    class ProbeInterface(s.SirilInterface):
        """SirilInterface with a disconnected transport and canned data."""

        def __init__(self, *a, **k):
            self._is_connected = True
            self._image = _fake_image()

        # -- lifecycle ----------------------------------------------------
        def connect(self):
            self._is_connected = True
            return True

        def disconnect(self):
            self._is_connected = False

        def connected(self):
            return True

        def debug(self):
            return False

        def is_cli(self):
            return False

        def is_headless(self):
            return False

        # -- transport: every inherited method funnels through these ------
        def _send_command(self, *a, **k):
            return None, None

        def _recv_exact(self, *a, **k):
            return None

        def _execute_command(self, *a, **k):
            return False

        def _request_data(self, *a, **k):
            return None

        def _request_shm(self, *a, **k):
            return None

        def _map_shared_memory(self, *a, **k):
            return None

        def _claim_thread(self):
            pass

        def _release_thread(self):
            pass

        def _get_bundle_path(self):
            return tmpdir

        # -- images -------------------------------------------------------
        def is_image_loaded(self):
            return True

        def is_sequence_loaded(self):
            return False

        def get_image_filename(self):
            return image_path

        def get_image_shape(self):
            return self._image.naxes

        def get_image(self, with_pixels=True, preview=False):
            return self._image

        def get_image_pixeldata(self, shape=None, preview=False,
                                linked=False):
            return self._image.data

        def set_image_pixeldata(self, *a, **k):
            return True

        def get_image_fits_header(self, return_as="str"):
            return self._image.header

        def get_image_keywords(self):
            return self._image.keywords

        def get_image_stats(self, channel=0):
            return _fake_stats()

        def get_image_stars(self, channel=None):
            return []

        def get_image_history(self):
            return []

        def get_image_iccprofile(self):
            return None

        def get_image_bgsamples(self):
            return []

        def set_image_bgsamples(self, *a, **k):
            return True

        def clear_image_bgsamples(self):
            return True

        def get_siril_selection(self):
            return None

        def set_siril_selection(self, *a, **k):
            return True

        def get_seq_frame_count(self):
            return 0

        def get_seq(self):
            return None

        def create_new_seq(self, *a, **k):
            return False

        def get_siril_active_vport(self, *a, **k):
            return None

        # -- paths --------------------------------------------------------
        def get_siril_wd(self):
            return tmpdir

        def get_siril_workingdir(self):
            return tmpdir

        def get_siril_configdir(self):
            return tmpdir

        def get_siril_userdatadir(self):
            return tmpdir

        def get_siril_systemdatadir(self):
            return tmpdir

        def get_user_configdir(self):
            return tmpdir

        def get_bundle_path(self):
            return tmpdir

        # -- logging, dialogs, progress -----------------------------------
        def log(self, *a, **k):
            return True

        def cmd(self, *a, **k):
            return True

        def update_progress(self, *a, **k):
            return True

        def reset_progress(self):
            return True

        def error_messagebox(self, *a, **k):
            return True

        def info_messagebox(self, *a, **k):
            return True

        def warning_messagebox(self, *a, **k):
            return True

        def confirm_messagebox(self, *a, **k):
            return True

        def undo_save_state(self, *a, **k):
            return True

        def xy_plot(self, *a, **k):
            return True

        def save_image_file(self, *a, **k):
            return True

        def image_lock(self):
            outer = self

            class _CM:
                def __enter__(self):
                    return outer

                def __exit__(self, *exc):
                    return False

            return _CM()

        # -- packaging ----------------------------------------------------
        def check_module_version(self, *a, **k):
            return True

        def ensure_installed(self, *pkgs, **k):
            wanted = []
            for p in pkgs:
                if isinstance(p, (list, tuple)):
                    wanted.extend(p)
                else:
                    wanted.append(p)
            for p in wanted:
                name = str(p).split(">=")[0].split("==")[0].split("<")[0]
                name = name.split("!=")[0].strip()
                if name.lower() not in BUNDLED:
                    _note_missing(p)
                    raise RuntimeError(f"MISSING_PACKAGE {p}")

        def __getattr__(self, name):
            if name.startswith("_"):
                raise AttributeError(name)
            return lambda *a, **k: None

    def _probe_ensure_installed(*pkgs, **k):
        return ProbeInterface().ensure_installed(*pkgs, **k)

    s.SirilInterface = ProbeInterface
    s.check_module_version = lambda *a, **k: True
    s.ensure_installed = _probe_ensure_installed

    for mod_name in ("sirilpy.utility", "sirilpy.models", "sirilpy.enums"):
        mod = sys.modules.get(mod_name)
        if mod is None:
            continue
        if hasattr(mod, "ensure_installed"):
            mod.ensure_installed = _probe_ensure_installed
        if hasattr(mod, "check_module_version"):
            mod.check_module_version = lambda *a, **k: True


def _run_single(script_path, port, tmpdir, verbose):
    """Child process: run one script with the shim wired to a counting server."""
    os.environ["SIRIL_QT_PORT"] = str(port)
    os.environ["SIRIL_SHM_DIR"] = tmpdir
    os.environ["TMPDIR"] = tmpdir
    # Scripts launched by Siril's Scripts menu inherit the socket path and check
    # it to distinguish "inside Siril" from a standalone launch (e.g. AstroT3k).
    os.environ["MY_SOCKET"] = os.path.join(tmpdir, "probe.sock")
    sys.path.insert(0, SHIM_ROOT)
    # Pure-Python packages the APK pre-seeds into the user site directory
    # (tifffile fallback, pytz, platformdirs, ...). They live under deps/ in a
    # checkout, so put that on the path too or the probe reports a false wall.
    extra = os.path.abspath(os.path.join(HERE, "..", "deps", "python-extra"))
    if os.path.isdir(extra):
        sys.path.insert(1, extra)

    import PyQt6.QtWidgets as QtW
    import PyQt6._shim as shim

    def probe_exec(self):
        self.processEvents()
        print(f"__REACHED_EXEC__ windows={len(shim._toplevel)}")

    QtW.QApplication.exec = probe_exec
    QtW.QApplication.exec_ = probe_exec

    def probe_dialog_exec(self):
        if not getattr(self, "_probe_once", False):
            self._probe_once = True
            print(f"__REACHED_DIALOG__ {self._props.get('title', '')!r}")
        return 0

    QtW.QDialog.exec = probe_dialog_exec
    QtW.QDialog.exec_ = probe_dialog_exec
    QtW.QMessageBox.information = staticmethod(
        lambda *a, **k: QtW.QMessageBox.Ok)
    QtW.QMessageBox.warning = staticmethod(lambda *a, **k: QtW.QMessageBox.Ok)
    QtW.QMessageBox.critical = staticmethod(lambda *a, **k: QtW.QMessageBox.Ok)
    QtW.QMessageBox.question = staticmethod(lambda *a, **k: QtW.QMessageBox.No)
    QtW.QMessageBox.exec = lambda self: QtW.QMessageBox.No
    QtW.QMessageBox.exec_ = lambda self: QtW.QMessageBox.No

    if not verbose:
        sys.stdout = io.StringIO()

    _install_sirilpy(tmpdir)
    sys.argv = [script_path]
    try:
        runpy.run_path(script_path, run_name="__main__")
    finally:
        sys.stdout = sys.__stdout__


def _server():
    """Counting JSON server: stands in for QtGuiServer without a device."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(8)
    port = sock.getsockname()[1]
    messages = []

    def accept():
        while True:
            try:
                conn, _ = sock.accept()
            except OSError:
                return
            threading.Thread(target=read, args=(conn,), daemon=True).start()

    def read(conn):
        buf = b""
        while True:
            try:
                chunk = conn.recv(65536)
            except Exception:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8", "replace"))
                except Exception:
                    continue
                messages.append(obj)
                if obj.get("t") == "filedialog":
                    reply = {"t": "filedialog_result",
                             "requestId": obj.get("requestId"), "paths": []}
                    try:
                        conn.sendall((json.dumps(reply) + "\n").encode())
                    except Exception:
                        pass
        conn.close()

    threading.Thread(target=accept, daemon=True).start()
    return sock, port, messages


def _last_line(text):
    for line in reversed(text.splitlines()):
        if line.strip():
            return line.strip()[:120]
    return ""


def _classify(returncode, stdout, messages, missing):
    if "__REACHED_EXEC__" in stdout or "__REACHED_DIALOG__" in stdout:
        return "PASS", ""
    if any(m.get("t") == "show" for m in messages):
        return "PASS", ""
    if missing:
        return "DEPS", missing[0]
    for line in stdout.splitlines():
        if "MISSING_PACKAGE" in line:
            return "DEPS", line.strip()[:120]
        if "No module named" in line:
            return "DEPS", line.strip()[:120]
    if "SyntaxError" in stdout:
        return "HOSTPY", _last_line(stdout)
    if returncode == 0 or "Traceback (most recent call last)" not in stdout:
        # The script ran its own checks and stopped (no image, no sequence,
        # no scripts directory). Not a shim problem.
        return "EXIT", _last_line(stdout)
    return "FAIL", _last_line(stdout)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True,
                    help="siril-scripts checkout to test")
    ap.add_argument("--only", default="",
                    help="substring filter on the relative script path")
    ap.add_argument("--script", default="",
                    help="run a single script (path relative to --repo)")
    ap.add_argument("--timeout", type=int, default=20,
                    help="seconds per script (default 20)")
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="show the script's own stdout")
    args = ap.parse_args()

    try:
        import numpy  # noqa: F401
    except ImportError:
        print("this probe needs numpy: run it with a Python that has it "
              f"(for example `py -3.14 tools/gui_probe.py ...`); "
              f"current interpreter is {sys.executable}", file=sys.stderr)
        return 2

    import importlib.util

    # pyqt6 is the shim itself (added to sys.path in the child), tiffile is
    # a generated fallback from deps/python-extra, and several distributions
    # use a different import name.
    import_names = {
        "pillow": "PIL", "pyerfa": "erfa", "pywavelets": "pywt",
        "pyside6": "PySide6",
        "pyyaml": "yaml", "python-dateutil": "dateutil",
        "beautifulsoup4": "bs4", "fonttools": "fontTools",
        "pyspnego": "spnego", "astrot3k-common": "astrot3k_common",
    }
    host_checked = {
        import_names.get(n, n.replace("-", "_")) for n in BUNDLED
    } - {"pyqt6", "tiffile"}
    absent = sorted(name for name in host_checked
                    if importlib.util.find_spec(name) is None)
    if absent:
        print("host Python is missing packages the APK bundles: "
              + ", ".join(absent)
              + "\ninstall them with: "
              + f'{sys.executable} -m pip install ' + " ".join(absent)
              + "\n(see tools/probe-requirements.txt)", file=sys.stderr)
        return 2

    repo = pathlib.Path(args.repo)
    if args.script:
        scripts = [args.script]
    else:
        scripts = sorted(str(p.relative_to(repo)).replace("\\", "/")
                         for p in repo.rglob("*.py"))
        if args.only:
            scripts = [s for s in scripts if args.only.lower() in s.lower()]
    if not scripts:
        print("no scripts matched", file=sys.stderr)
        return 2

    sock, port, messages = _server()
    counts = {}
    with tempfile.TemporaryDirectory() as tmpdir:
        missing_path = os.path.join(tmpdir, "probe_missing.txt")
        for rel in scripts:
            messages.clear()
            pathlib.Path(missing_path).write_text("", encoding="utf-8")
            # Tk-only scripts cannot run on Android at all (there is no Tk, and
            # sirilpy documents tksiril as desktop-only). Report them instead of
            # burning the timeout on a mainloop() that never returns.
            try:
                head = (repo / rel).read_text(encoding="utf-8",
                                               errors="ignore")
            except OSError:
                head = ""
            if ("import tkinter" in head or "from tkinter" in head) \
                    and "PyQt6" not in head:
                verdict, reason = "TK", "uses tkinter, not PyQt6"
                counts[verdict] = counts.get(verdict, 0) + 1
                print(f"{verdict:9s} {rel}   <- {reason}")
                continue
            try:
                proc = subprocess.run(
                    [sys.executable, os.path.abspath(__file__), "--child",
                     str(repo / rel), str(port), tmpdir] +
                    (["-v"] if args.verbose else []),
                    capture_output=True, text=True, timeout=args.timeout)
                out = (proc.stdout or "") + (proc.stderr or "")
                rc = proc.returncode
            except subprocess.TimeoutExpired as exc:
                out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
                verdict, reason = "TIMEOUT", ""
                counts[verdict] = counts.get(verdict, 0) + 1
                print(f"{verdict:9s} {rel}")
                continue
            try:
                missing = [l.strip() for l in
                           pathlib.Path(missing_path).read_text(
                               encoding="utf-8").splitlines() if l.strip()]
            except OSError:
                missing = []
            verdict, reason = _classify(rc, out, messages, missing)
            counts[verdict] = counts.get(verdict, 0) + 1
            print(f"{verdict:9s} {rel}" + (f"   <- {reason}" if reason else ""))
            if verdict == "FAIL" and args.verbose:
                print(out)

    sock.close()
    summary = ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
    print(f"\n{len(scripts)} scripts: {summary}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        _run_single(sys.argv[2], int(sys.argv[3]), sys.argv[4],
                    "-v" in sys.argv)
    else:
        sys.exit(main())
