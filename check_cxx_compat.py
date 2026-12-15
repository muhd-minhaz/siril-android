"""Check that C++ symbols used by jniLibs exist in the NDK's libc++_shared."""
import glob
import os
import subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
ABI = os.environ.get("SIRIL_ABI", "arm64-v8a")
JNI = os.path.join(ROOT, "android", "app", "src", "main", "jniLibs", ABI)


def _find_ndk():
    sdk = (os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
           or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"))
    return (os.environ.get("ANDROID_NDK_HOME") or os.environ.get("ANDROID_NDK_ROOT")
            or os.path.join(sdk, "ndk", "27.2.12479018"))


def _find_tool(name):
    exe = name + (".exe" if os.name == "nt" else "")
    hits = sorted(glob.glob(os.path.join(_find_ndk(), "toolchains", "llvm",
                                         "prebuilt", "*", "bin", exe)))
    return hits[0] if hits else exe


NM = _find_tool("llvm-nm")
_cxx = glob.glob(os.path.join(_find_ndk(), "toolchains", "llvm", "prebuilt", "*",
                              "sysroot", "usr", "lib", "aarch64-linux-android",
                              "libc++_shared.so"))
NDK_CXX = _cxx[0] if _cxx else "libc++_shared.so"


def defined(path):
    out = subprocess.run([NM, "-D", "--defined-only", path], capture_output=True, text=True, errors="ignore").stdout
    return {l.split()[-1] for l in out.splitlines() if l.strip()}


def undefined(path):
    out = subprocess.run([NM, "-D", "--undefined-only", path], capture_output=True, text=True, errors="ignore").stdout
    return {l.split()[-1] for l in out.splitlines() if l.strip()}


have = defined(NDK_CXX)
missing = {}
for f in os.listdir(JNI):
    if not f.endswith(".so"):
        continue
    need = undefined(os.path.join(JNI, f))
    lib = {s for s in need if s.startswith("_ZNSt") or s.startswith("_ZSt") or s.startswith("_ZTSt") or s.startswith("_ZTVNSt")}
    miss = lib - have
    if miss:
        missing[f] = miss

if not missing:
    print("No missing C++ symbols against NDK libc++_shared")
for f, m in missing.items():
    print("==", f, len(m))
    for s in sorted(m)[:10]:
        print("  ", s)
