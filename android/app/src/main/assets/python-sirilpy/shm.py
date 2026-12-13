# Copyright (C) 2005-2011 Francois Meyer (dulle at free.fr)
# Copyright (C) 2012-2026 team free-astro
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared-memory wrapper.

Android's bionic libc has a non-functional shm_open()/mmap() POSIX shared
memory namespace, so the native port implements shm_open() as a regular file
under $SIRIL_SHM_DIR named "siril-shm-<name>". Python's
multiprocessing.shared_memory cannot see those files; use file-backed mmap
with the identical naming scheme instead.
"""
import os
import mmap
import ctypes

class _SharedMemoryInfo(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t),
        ("data_type", ctypes.c_int),
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("channels", ctypes.c_int),
        ("shm_name", ctypes.c_char * 256)
    ]

    def __len__(self):
        return ctypes.sizeof(self)


class SharedMemoryWrapper:
    def __init__(self, name: str, size: int):
        self.name = name.lstrip('/')
        self.size = size
        self._shm = None
        self._fd = None
        self._created = False
        shmdir = os.getenv('SIRIL_SHM_DIR') or os.getenv('TMPDIR') or '/data/local/tmp'
        self._path = os.path.join(shmdir, 'siril-shm-' + self.name)
        try:
            self._fd = os.open(self._path, os.O_CREAT | os.O_RDWR, 0o600)
            if os.fstat(self._fd).st_size < size:
                os.ftruncate(self._fd, size)
            self._shm = mmap.mmap(self._fd, size, access=mmap.ACCESS_WRITE)
        except Exception:
            if self._fd is not None:
                os.close(self._fd)
                self._fd = None
            raise

    @property
    def buf(self):
        return memoryview(self._shm)[:self.size]

    def close(self):
        if self._shm is not None:
            try:
                self._shm.close()
            except Exception:
                pass
            self._shm = None
        if self._fd is not None:
            try:
                os.close(self._fd)
            except Exception:
                pass
            self._fd = None

    def unlink(self):
        try:
            os.unlink(self._path)
        except Exception:
            pass
