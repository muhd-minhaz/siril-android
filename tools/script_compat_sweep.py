"""Static compatibility sweep for the Siril scripts repository (v2).

Adds, over v1:
  * optional-import detection (imports inside try/except ImportError)
  * per-script blocker classification:
      - missing PyQt6 names in our shim
      - third-party modules that have no universal wheel on PyPI (binary-only,
        e.g. astropy/scipy/opencv), which the embedded runtime cannot install
      - environment-hostile calls
  * PyPI metadata check (cached) to decide pure-python vs binary dependency

Outputs a ranked list of "fixable by environment work" scripts so we can
attack failure classes by frequency.

Usage: python tools/script_compat_sweep.py [--workdir DIR] [--json OUT]
"""
import argparse
import ast
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://gitlab.com/api/v4/projects/free-astro%2Fsiril-scripts/repository/tree"
RAW = "https://gitlab.com/free-astro/siril-scripts/-/raw/main/"
SHIM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                    "android", "app", "src", "main", "assets", "pyqt6-shim",
                    "PyQt6", "_shim.py")
STDLIB = set(sys.stdlib_module_names) | {"__future__"}
QT_MODULES = {"PyQt6", "PyQt5", "PySide6", "PySide2", "qtpy"}
QT_SUBMODULES = {"QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtSvg",
                 "QtWebEngineWidgets", "QtWebEngineCore", "QtDBus"}
# local modules shipped inside scripts, never installed
LOCAL_MODULES = {"sirilpy", "tksiril", "tkfilebrowser", "astrot3k_common"}
# module name -> PyPI distribution
DIST_ALIASES = {
    "cv2": "opencv-python", "PIL": "Pillow", "yaml": "PyYAML",
    "skimage": "scikit-image", "sklearn": "scikit-learn",
    "pywt": "PyWavelets", "serial": "pyserial", "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil", "OpenSSL": "pyOpenSSL",
    "google": "google-genai", "mpl_toolkits": "matplotlib",
    "astrot3k_common": "astrot3k-common", "tiffile": "tifffile",
    "exifread": "ExifRead", "qt_themes": "qt-themes",
}
# Packages we already ship or that pip resolves without building.
BUNDLED = {"numpy", "scipy", "onnxruntime", "skywrapped", "tifffile",
           "packaging", "requests", "urllib3", "certifi", "idna",
           "charset_normalizer", "pip"}


def load_shim_names():
    names = set()
    tree = ast.parse(open(SHIM, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    # these are submodules of the PyQt6 package in our shim
    names |= QT_SUBMODULES
    names |= {"pyqtSignal", "pyqtSlot", "QtCore", "QtGui", "QtWidgets"}
    return names


def fetch_tree():
    entries, page = [], 1
    while True:
        url = f"{API}?ref=main&recursive=true&per_page=100&page={page}"
        with urllib.request.urlopen(url, timeout=60) as r:
            batch = json.load(r)
        if not batch:
            break
        entries.extend(batch)
        page += 1
    return entries


def download_repo(workdir, refresh=False):
    os.makedirs(workdir, exist_ok=True)
    entries = fetch_tree()
    files = [e["path"] for e in entries if e["type"] == "blob"]
    root = os.path.join(workdir, "repo")
    todo = [p for p in files if refresh or not os.path.exists(os.path.join(root, p))]
    print(f"repository files: {len(files)} (downloading {len(todo)})")
    for i, path in enumerate(todo, 1):
        dest = os.path.join(root, path)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with urllib.request.urlopen(RAW + path.replace(" ", "%20"), timeout=60) as r:
            data = r.read()
        with open(dest, "wb") as f:
            f.write(data)
    return root, files


def parent_map(tree):
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    return parents


def is_optional(node, parents):
    p = parents.get(node)
    while p is not None:
        if isinstance(p, ast.Try):
            for h in p.handlers:
                t = h.type
                if t is None:
                    return True
                names = ([t] if isinstance(t, ast.Name) else
                         [n for n in getattr(t, "elts", []) if isinstance(n, ast.Name)])
                if any(n.id in ("ImportError", "ModuleNotFoundError", "Exception",
                                "BaseException") for n in names):
                    return True
        if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # imports inside a function are lazy/optional by nature
            return True
        p = parents.get(p)
    return False


def analyze(path, src, shim):
    rec = {"path": path, "qt_missing": [], "optional_qt_missing": [],
           "required_third_party": [], "optional_third_party": [],
           "pip_requests": [], "risky": [], "features": [], "error": None}
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        rec["error"] = f"SyntaxError: {e}"
        return rec
    parents = parent_map(tree)

    def add(key, value):
        if value and value not in rec[key]:
            rec[key].append(value)

    for node in ast.walk(tree):
        optional = is_optional(node, parents)
        if isinstance(node, ast.Import):
            for a in node.names:
                top = a.name.split(".")[0]
                if top in QT_MODULES:
                    rec.setdefault("qt_imports", {}).setdefault(top, [])
                    rec["qt_imports"][top].append(a.name)
                elif top in STDLIB or top in LOCAL_MODULES or top in BUNDLED:
                    pass
                else:
                    add("optional_third_party" if optional else "required_third_party", top)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            top = mod.split(".")[0]
            if top in QT_MODULES:
                names = rec.setdefault("qt_imports", {}).setdefault(top, [])
                for a in node.names:
                    names.append(a.name)
                    if a.name == "QFileDialog":
                        add("features", "QFileDialog")
                    if a.name in ("QTableWidget", "QTreeWidget", "QListWidget"):
                        add("features", a.name)
                    if a.name in ("QGraphicsView", "QGraphicsScene", "QPainter"):
                        add("features", a.name)
            elif top in STDLIB or top in LOCAL_MODULES or top in BUNDLED:
                pass
            elif top in QT_SUBMODULES:
                pass
            else:
                add("optional_third_party" if optional else "required_third_party", top)
            for a in node.names:
                if a.name == "QFileDialog":
                    add("features", "QFileDialog")
                if a.name in ("paintEvent",):
                    add("features", "paintEvent")
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            seg = ast.get_source_segment(src, node) or ""
            if name in ("system", "popen", "Popen", "check_output", "check_call",
                        "call", "run") and ("subprocess" in seg or "os.system" in seg
                                            or "os.popen" in seg):
                add("risky", "subprocess:" + name)
            if name == "ensure_installed":
                args = []
                for a in node.args:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        args.append(a.value)
                    elif isinstance(a, (ast.List, ast.Tuple)):
                        for e in a.elts:
                            if isinstance(e, ast.Constant) and isinstance(e.value, str):
                                args.append(e.value)
                for a in args:
                    add("pip_requests", a)
                    if a not in ("PyQt6",):
                        add("optional_third_party" if optional else "required_third_party", a)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in ("paintEvent", "drawBackground", "drawForeground"):
                add("features", "paintEvent")

    for mod, names in rec.get("qt_imports", {}).items():
        for n in names:
            if n in ("*",) or n in QT_SUBMODULES:
                continue
            if n not in shim:
                add("qt_missing", n)
    return rec


def pypi_universal(dist, cache):
    if dist in cache:
        return cache[dist]
    url = f"https://pypi.org/pypi/{dist}/json"
    result = "unknown"
    try:
        with urllib.request.urlopen(url, timeout=25) as r:
            data = json.load(r)
        files = data.get("urls") or []
        if any(f["filename"].endswith("py3-none-any.whl") or
               f["filename"].endswith("py2.py3-none-any.whl") for f in files):
            result = "pure"
        elif any(f["filename"].endswith(".whl") for f in files):
            result = "binary"
        elif files:
            result = "sdist"
    except urllib.error.HTTPError:
        result = "notfound"
    except Exception:
        result = "unknown"
    cache[dist] = result
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=os.path.join(os.environ.get("TEMP", "."),
                                                      "siril-script-sweep"))
    ap.add_argument("--json", default=None)
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()

    root, files = download_repo(args.workdir, args.refresh)
    shim = load_shim_names()
    scripts = [f for f in files if f.endswith(".py")]
    recs = []
    for path in scripts:
        with open(os.path.join(root, path), encoding="utf-8", errors="replace") as f:
            src = f.read()
        recs.append(analyze(path, src, shim))

    cache_path = os.path.join(args.workdir, "pypi_cache.json")
    cache = {}
    if os.path.exists(cache_path):
        cache = json.load(open(cache_path))
    needed = {}
    for r in recs:
        for m in r["required_third_party"]:
            needed.setdefault(m, 0)
            needed[m] += 1
    for m in sorted(needed, key=lambda x: -needed[x]):
        dist = DIST_ALIASES.get(m, m)
        kind = pypi_universal(dist, cache)
        r = {"dist": dist, "kind": kind}
        cache[m] = kind
        needed[m] = (needed[m], kind, dist)
    json.dump({k: (v if isinstance(v, str) else v) for k, v in cache.items() if isinstance(v, str)},
              open(cache_path, "w"), indent=1)

    # classify scripts
    installable, blocked, clean = [], [], []
    for r in recs:
        kind_by_mod = {}
        for m in r["required_third_party"]:
            kind_by_mod[m] = cache.get(m, "unknown")
        binary = [m for m, k in kind_by_mod.items() if k not in ("pure",)]
        blockers = []
        if r["qt_missing"]:
            blockers.append("qt:" + ",".join(sorted(r["qt_missing"])))
        if binary:
            blockers.append("deps:" + ",".join(sorted(binary)))
        if r["risky"]:
            blockers.append("subprocess")
        r["blockers"] = blockers
        if blockers:
            blocked.append(r)
        else:
            clean.append(r)

    print(f"\n## summary\nscripts: {len(recs)}   clean: {len(clean)}   with blockers: {len(blocked)}")
    print("\n## missing PyQt6 names (required)")
    miss = {}
    for r in recs:
        for n in r["qt_missing"]:
            miss.setdefault(n, []).append(r["path"])
    for n in sorted(miss, key=lambda x: -len(miss[x])):
        print(f"{len(miss[n]):4d}  {n}")
    print("\n## required third-party deps (PyPI kind)")
    for m, (cnt, kind, dist) in sorted(needed.items(), key=lambda kv: -kv[1][0]):
        print(f"{cnt:4d}  {m:22s} {dist:24s} {kind}")
    print("\n## scripts with no hard blockers")
    for r in clean:
        print("  ", r["path"])

    if args.json:
        json.dump({"scripts": recs, "missing": miss,
                   "deps": {m: list(v) for m, v in needed.items()}},
                  open(args.json, "w", encoding="utf-8"), indent=1)
        print("\nwrote", args.json)


if __name__ == "__main__":
    main()
