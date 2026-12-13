/* POSIX shared memory shim for Android/bionic (shm_open is not implemented).
 * Maps names to regular files under $SIRIL_SHM_DIR so that Siril's Python
 * module IPC keeps working. */
#include <sys/types.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifndef O_NOFOLLOW
#define O_NOFOLLOW 0
#endif

static void shm_build_path(const char *name, char *out, size_t outlen) {
    const char *dir = getenv("SIRIL_SHM_DIR");
    if (!dir || !dir[0])
        dir = getenv("TMPDIR");
    if (!dir || !dir[0])
        dir = "/data/local/tmp";
    /* name must start with '/', strip leading slashes to stay inside dir */
    while (*name == '/')
        name++;
    snprintf(out, outlen, "%s/siril-shm-%s", dir, name);
}

int shm_open(const char *name, int oflag, mode_t mode) {
    char path[1024];
    shm_build_path(name, path, sizeof(path));
    return open(path, oflag | O_NOFOLLOW, mode);
}

int shm_unlink(const char *name) {
    char path[1024];
    shm_build_path(name, path, sizeof(path));
    return unlink(path);
}
