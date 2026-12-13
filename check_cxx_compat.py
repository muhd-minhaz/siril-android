import os, subprocess

NM = r"C:\Users\Minhaz\AppData\Local\Android\Sdk\ndk\27.2.12479018\toolchains\llvm\prebuilt\windows-x86_64\bin\llvm-nm.exe"
NDK_CXX = r"C:\Users\Minhaz\AppData\Local\Android\Sdk\ndk\27.2.12479018\toolchains\llvm\prebuilt\windows-x86_64\sysroot\usr\lib\aarch64-linux-android\libc++_shared.so"
JNI = r"E:\Siril Android Port\android\app\src\main\jniLibs\arm64-v8a"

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
