/*
 * Android Python launcher for Siril.
 *
 * Siril runs Python scripts by spawning its bundled interpreter
 * (`find_venv_python_exe()` honours `SIRIL_PYTHON_EXE`). The interpreter has to
 * be a real executable file, but Android only extracts `lib*.so` from an APK's
 * `lib/<abi>/` directory and app data is mounted noexec, so it is shipped as
 * `libpythonlauncher.so` in `nativeLibraryDir`.
 *
 * The launcher does not link against libpython: it resolves
 * `libpython3.14.so` at run time (DL_LIBRARY_PATH already contains the native
 * library directory and `filesDir/pylibs`) and hands argv to CPython's
 * `Py_BytesMain`, which is exactly what the stock `python3.14` binary does.
 *
 * Built by `python tools/fetch_deps.py assemble` with the NDK clang; the file
 * name must stay `libpythonlauncher.so` to match jni_bridge.cpp.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

typedef int (*py_bytes_main_fn)(int, char **);

/* Next to the launcher itself (nativeLibraryDir) is the fallback when the
 * dynamic loader cannot find the soname through LD_LIBRARY_PATH. */
static void *open_python_library(void) {
    void *handle = dlopen("libpython3.14.so", RTLD_NOW | RTLD_GLOBAL);
    if (handle)
        return handle;

    char exe[PATH_MAX];
    ssize_t len = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (len <= 0)
        return NULL;
    exe[len] = '\0';

    char *slash = strrchr(exe, '/');
    if (!slash)
        return NULL;
    *slash = '\0';

    char path[PATH_MAX];
    if (snprintf(path, sizeof(path), "%s/libpython3.14.so", exe) >=
        (int)sizeof(path))
        return NULL;
    return dlopen(path, RTLD_NOW | RTLD_GLOBAL);
}

int main(int argc, char **argv) {
    void *handle = open_python_library();
    if (!handle) {
        fprintf(stderr, "python launcher: libpython3.14.so: %s\n", dlerror());
        return 127;
    }
    py_bytes_main_fn entry = (py_bytes_main_fn)dlsym(handle, "Py_BytesMain");
    if (!entry)
        entry = (py_bytes_main_fn)dlsym(handle, "Py_Main");
    if (!entry) {
        fprintf(stderr, "python launcher: Py_BytesMain not found\n");
        return 126;
    }
    return entry(argc, argv);
}
