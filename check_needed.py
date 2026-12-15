"""Check that every NEEDED library in jniLibs resolves within the bundle."""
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


RE = _find_tool("llvm-readelf")
SYSTEM = {
 "liblog.so","libandroid.so","libm.so","libdl.so","libc.so","libmediandk.so",
 "libGLESv2.so","libEGL.so","libjnigraphics.so","libc++_shared.so","libz.so",
 "libstdc++.so","libOpenSLES.so","libvulkan.so","libnativewindow.so","libsync.so",
 "libbinder_ndk.so","liblzma.so",
}

present = set(os.listdir(JNI))
missing = {}
for f in sorted(present):
    out = subprocess.run([RE, "-d", os.path.join(JNI, f)], capture_output=True, text=True, errors="ignore").stdout
    for line in out.splitlines():
        if "(NEEDED)" in line:
            n = line.split("[")[1].split("]")[0]
            if n not in present and n not in SYSTEM:
                missing.setdefault(f, []).append(n)

if not missing:
    print("All NEEDED libraries resolve within the bundle (plus platform libs)")
else:
    for f, ns in missing.items():
        print(f, "->", ns)
