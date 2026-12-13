import os, subprocess

RE = r"C:\Users\Minhaz\AppData\Local\Android\Sdk\ndk\27.2.12479018\toolchains\llvm\prebuilt\windows-x86_64\bin\llvm-readelf.exe"
JNI = r"E:\Siril Android Port\android\app\src\main\jniLibs\arm64-v8a"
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
