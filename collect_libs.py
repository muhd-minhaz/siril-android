"""Copy every native library libsiril.so needs into the APK's jniLibs folder.

Paths are resolved from environment variables so the helper works on any
machine, and default to the checkout itself:

    SIRIL_DEPS_ROOT  default <repo>/deps             (Termux/OpenCV prefix)
    ANDROID_HOME     default %LOCALAPPDATA%\\Android\\Sdk  (for llvm-readelf)
    SIRIL_ABI        default arm64-v8a

Run it after building libsiril.so and before `gradlew assembleDebug`.
"""
import glob
import os
import subprocess
import shutil
import sys

PROJECT = os.path.dirname(os.path.abspath(__file__))

DEPS_ROOT = os.environ.get("SIRIL_DEPS_ROOT", os.path.join(PROJECT, "deps"))
ABI = os.environ.get("SIRIL_ABI", "arm64-v8a")

SDK = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") \
    or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk")
NDK = os.environ.get("ANDROID_NDK_HOME") or os.environ.get("ANDROID_NDK_ROOT") \
    or os.path.join(SDK, "ndk", "27.2.12479018")


def find_readelf(ndk):
    """Pick the NDK's llvm-readelf for this host (windows/linux/darwin)."""
    exe = "llvm-readelf.exe" if os.name == "nt" else "llvm-readelf"
    pattern = os.path.join(ndk, "toolchains", "llvm", "prebuilt", "*", "bin", exe)
    found = sorted(glob.glob(pattern))
    if found:
        return found[0]
    return os.path.join(ndk, "toolchains", "llvm", "prebuilt",
                        "windows-x86_64" if os.name == "nt" else "linux-x86_64",
                        "bin", exe)


def find_ndk_libomp(ndk):
    """The aarch64 OpenMP runtime shipped with the NDK's clang.

    libsiril.so links it (the engine is compiled with -fopenmp), but it is
    not part of the Termux prefix fetched into deps/.
    """
    pattern = os.path.join(ndk, "toolchains", "llvm", "prebuilt", "*", "lib",
                           "clang", "*", "lib", "linux", "aarch64", "libomp.so")
    found = sorted(glob.glob(pattern))
    return found[-1] if found else ""


READELF = find_readelf(NDK)

PREFIX_LIB = os.path.join(DEPS_ROOT, ABI, "lib")
OUT = os.path.join(PROJECT, "android", "app", "src", "main",
                   "jniLibs", ABI)
SIRIL = os.path.join(DEPS_ROOT, "build-siril", "libsiril.so")

SYSTEM = {
    "liblog.so", "libandroid.so", "libm.so", "libdl.so", "libc.so",
    "libmediandk.so", "libGLESv2.so", "libEGL.so", "libjnigraphics.so",
    "libc++_shared.so",
}


def readelf(path):
    out = subprocess.run([READELF, "-d", path], capture_output=True,
                         text=True, errors="ignore").stdout
    needed, soname = [], None
    for line in out.splitlines():
        if "(NEEDED)" in line:
            needed.append(line.split("[")[1].split("]")[0])
        if "(SONAME)" in line:
            soname = line.split("[")[1].split("]")[0]
    return needed, soname


if not os.path.isfile(SIRIL):
    sys.exit("libsiril.so not found at %s (set SIRIL_DEPS_ROOT)" % SIRIL)

# map soname and filename -> path
by_name = {}
for f in os.listdir(PREFIX_LIB):
    p = os.path.join(PREFIX_LIB, f)
    if not os.path.isfile(p):
        continue
    by_name.setdefault(f, p)
    n, s = readelf(p)
    if s:
        by_name.setdefault(s, p)
    by_name.setdefault(os.path.basename(os.path.realpath(p)), p)

# libomp.so comes from the NDK, not the Termux prefix.
ndk_omp = find_ndk_libomp(NDK)
if ndk_omp:
    by_name.setdefault("libomp.so", ndk_omp)

os.makedirs(OUT, exist_ok=True)
queue = [(n, SIRIL) for n in readelf(SIRIL)[0]]
seen = set()
copied = {}

while queue:
    name, parent = queue.pop(0)
    if name in SYSTEM or name in seen:
        continue
    seen.add(name)
    src = by_name.get(name)
    if not src:
        print("MISSING:", name, "(needed by", os.path.basename(parent) + ")")
        continue
    needed, soname = readelf(src)
    out_name = soname or name
    copied[out_name] = src
    for n in needed:
        queue.append((n, src))

for name, src in sorted(copied.items()):
    shutil.copy2(src, os.path.join(OUT, name))
print("copied %d libraries" % len(copied))
for n in sorted(copied):
    print(" ", n)
