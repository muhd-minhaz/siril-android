"""Patch manylinux aarch64 CPython wheels so Android's linker can load them.

PyPI publishes aarch64 manylinux wheels for packages such as astropy and
pyerfa, but those objects are linked against glibc: they request
``libc.so.6``/``libpthread.so.0``, carry ``GLIBC_*`` symbol versions and do
not depend on the interpreter's shared library. Android's bionic libc has
different names and no glibc symbol versions, so a plain copy fails with
``cannot locate symbol`` at import time.

This script rewrites each shared object in place:

* DT_NEEDED becomes ``libc.so`` (plus ``libpython3.14.so`` and ``libpy.so``,
  the small glibc compatibility library built by ``fetch_deps.py assemble``).
* ``.gnu.version`` entries are cleared to "global, unversioned" and the
  glibc version-requirement tables are neutralised.
* The new strings normally reuse the bytes of the old DT_NEEDED and
  ``GLIBC_*`` strings, so no section or segment moves and the file size is
  unchanged. When a wheel has too little room in ``.dynstr``, the whole
  string table is appended in a new read-only PT_LOAD segment (reusing the
  PT_NOTE program header, which the loader does not need) and DT_STRTAB/
  DT_STRSZ are updated. Extending the last PT_LOAD instead would map the
  non-allocated section headers over .bss and corrupt zero-initialised
  globals.
* cp314 wheels name their extensions ``*-linux-gnu.so``; those are renamed
  to ``*-linux-android.so`` so CPython's Android import machinery finds them.

Usage: python tools/patch_manylinux.py [site-packages tree]
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.join(HERE, "..", "deps", "python", "site-manylinux")

DT_NEEDED = 1
DT_STRTAB = 5
DT_STRSZ = 10
DT_VERNEED = 0x6FFFFFFE
DT_VERNEEDNUM = 0x6FFFFFFF
PT_LOAD = 1
PT_NOTE = 4
SHT_STRTAB = 3
SHT_DYNAMIC = 6
SHT_DYNSYM = 11
SHT_GNU_VERSYM = 0x6FFFFFFF
VERSION_PREFIXES = (b"GLIBC_", b"GLIBCXX_", b"CXXABI_")


def _cstr(data, offset):
    return data[offset:data.index(b"\0", offset)]


def _android_name(name):
    """Map a glibc DT_NEEDED name to the equivalent Android name."""
    if name.startswith("libpthread.") or name.startswith("librt."):
        return None
    if name.startswith("libc.so"):
        return "libc.so"
    if name.startswith("libdl.so"):
        return "libdl.so"
    if name.startswith("libm.so"):
        return "libm.so"
    return name


def _sections(data):
    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize, e_shnum = struct.unpack_from("<HH", data, 0x3A)
    result = []
    for index in range(e_shnum):
        offset = e_shoff + index * e_shentsize
        result.append(struct.unpack_from("<IIQQQQIIQQ", data, offset))
    return result


def _programs(data):
    e_phoff = struct.unpack_from("<Q", data, 0x20)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 0x36)
    result = []
    for index in range(e_phnum):
        offset = e_phoff + index * e_phentsize
        result.append((index, struct.unpack_from("<IIQQQQQQ", data, offset)))
    return e_phoff, e_phentsize, result


def _align_up(value, align):
    return (value + align - 1) & ~(align - 1)


def _append_dynstr(data, dynstr_index, new_dynstr):
    """Append a replacement string table as a new read-only PT_LOAD.

    Extending the last PT_LOAD's p_filesz would map the file tail (section
    headers, symbol tables) over the virtual range of .bss, corrupting
    zero-initialised globals. Reuse the PT_NOTE slot (the build-id note is
    not needed by the loader) and place the new segment after every existing
    loadable range.

    Returns the new virtual address of the table.
    """
    phoff, phentsize, programs = _programs(data)
    loads = [(index, ph) for index, ph in programs if ph[0] == PT_LOAD]
    if not loads:
        raise SystemExit("ELF has no PT_LOAD segment")
    note = next(((index, ph) for index, ph in programs if ph[0] == PT_NOTE),
                None)
    if note is None:
        raise SystemExit("ELF has no PT_NOTE slot for a new PT_LOAD")
    page = 0x1000
    max_end = max(ph[3] + ph[6] for _, ph in loads)
    new_vaddr = _align_up(max_end, page)
    append_off = _align_up(len(data), page)
    data.extend(b"\0" * (append_off - len(data)))
    data.extend(new_dynstr)
    index, _ = note
    struct.pack_into("<IIQQQQQQ", data, phoff + index * phentsize,
                     PT_LOAD, 4, append_off, new_vaddr, new_vaddr,
                     len(new_dynstr), len(new_dynstr), page)
    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", data, 0x3A)[0]
    sh_off = e_shoff + dynstr_index * e_shentsize
    struct.pack_into("<Q", data, sh_off + 16, new_vaddr)       # sh_addr
    struct.pack_into("<Q", data, sh_off + 24, append_off)      # sh_offset
    struct.pack_into("<Q", data, sh_off + 32, len(new_dynstr))  # sh_size
    return new_vaddr


def patch_elf(path):
    """Patch one ELF file. Returns (DT_NEEDED names, cleared versions)."""
    with open(path, "rb") as fh:
        data = bytearray(fh.read())
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return None
    sections = _sections(data)
    dynamic = next((s for s in sections if s[1] == SHT_DYNAMIC), None)
    if dynamic is None:
        return None
    dynstr = sections[dynamic[6]]
    dynsym = next((s for s in sections if s[1] == SHT_DYNSYM), None)
    versym = next((s for s in sections if s[1] == SHT_GNU_VERSYM), None)
    if dynsym is None:
        return None

    str_offset, str_size = dynstr[4], dynstr[5]
    strtab = bytes(data[str_offset:str_offset + str_size])
    dyn_offset, dyn_size = dynamic[4], dynamic[5]
    count = dyn_size // 16
    entries = [list(struct.unpack_from("<QQ", data, dyn_offset + i * 16))
               for i in range(count)]
    used = 0
    for tag, _ in entries:
        if tag == 0:
            break
        used += 1
    needed = [(i, value) for i, (tag, value) in enumerate(entries[:used])
              if tag == DT_NEEDED]
    old_names = [_cstr(strtab, value) for _, value in needed]

    # Already patched by an earlier assemble run.
    if b"libpy.so" in old_names and entries:
        verneed = next((v for t, v in entries[:used] if t == DT_VERNEED), 1)
        if verneed == 0:
            return None

    targets = []
    for name in old_names:
        mapped = _android_name(name.decode())
        if mapped and mapped not in targets:
            targets.append(mapped)
    for extra in ("libpython3.14.so", "libpy.so"):
        if extra not in targets:
            targets.append(extra)

    # Bytes we may overwrite: the old DT_NEEDED strings and the GLIBC_*
    # version names (unreferenced once the version tables are disabled).
    free = [[value, value + len(name) + 1]
            for (_, value), name in zip(needed, old_names)]
    position = 0
    while True:
        end = strtab.find(b"\0", position)
        if end < 0:
            break
        start = position
        position = end + 1
        if strtab[start:end].startswith(VERSION_PREFIXES):
            free.append([start, end + 1])
    free.sort()
    merged = []
    for start, end in free:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    free = merged

    placements = {}
    relocated = False
    for name in sorted(targets, key=len, reverse=True):
        blob = name.encode() + b"\0"
        fit = None
        for index, (start, end) in enumerate(free):
            if end - start >= len(blob) and (
                    fit is None or end - start < free[fit][1] - free[fit][0]):
                fit = index
        if fit is None:
            relocated = True
            break
        start, end = free[fit]
        placements[name] = start
        data[str_offset + start:str_offset + start + len(blob)] = blob
        if start + len(blob) == end:
            free.pop(fit)
        else:
            free[fit][0] = start + len(blob)

    if relocated:
        new_dynstr = bytearray(strtab)
        placements = {}
        for name in targets:
            placements[name] = len(new_dynstr)
            new_dynstr.extend(name.encode() + b"\0")
        new_vaddr = _append_dynstr(data, dynamic[6], bytes(new_dynstr))
        for entry in entries:
            if entry[0] == DT_STRTAB:
                entry[1] = new_vaddr
            elif entry[0] == DT_STRSZ:
                entry[1] = len(new_dynstr)

    slots = [index for index, _ in needed]
    next_slot = used
    while len(slots) < len(targets):
        if entries[next_slot][0] != 0:
            raise SystemExit(f"{path}: no free .dynamic entry for DT_NEEDED")
        slots.append(next_slot)
        next_slot += 1
    for index, name in zip(slots, targets):
        entries[index][0] = DT_NEEDED
        entries[index][1] = placements[name]
    for index in range(next_slot, count):
        entries[index][0] = 0
        entries[index][1] = 0
    for index in range(used):
        if entries[index][0] in (DT_VERNEED, DT_VERNEEDNUM):
            entries[index][1] = 0
    for index, (tag, value) in enumerate(entries):
        struct.pack_into("<QQ", data, dyn_offset + index * 16, tag, value)

    cleared = 0
    if versym is not None:
        version_offset, version_size = versym[4], versym[5]
        symbol_offset, symbol_size = dynsym[4], dynsym[5]
        for index in range(min(symbol_size // 24, version_size // 2)):
            bind = data[symbol_offset + index * 24 + 4] >> 4
            want = 1 if bind else 0
            current = struct.unpack_from(
                "<H", data, version_offset + index * 2)[0]
            if current != want:
                struct.pack_into("<H", data,
                                 version_offset + index * 2, want)
                cleared += 1

    with open(path, "wb") as fh:
        fh.write(data)
    return [name.decode() for name in old_names], cleared


def _rename_android_extension(path):
    """Rename a manylinux extension module to the Android EXT_SUFFIX.

    CPython on Android only looks for ``-linux-android.so``, ``.abi3.so`` and
    plain ``.so``. abi3 wheels already use ``.abi3.so``, but cp314 wheels
    carry ``-linux-gnu.so`` and would otherwise be invisible to the importer.
    Returns the (possibly renamed) path.
    """
    if not path.endswith("-linux-gnu.so"):
        return path
    target = path[:-len("-linux-gnu.so")] + "-linux-android.so"
    os.replace(path, target)
    return target


def patch_tree(root):
    """Patch every shared object below ``root``; returns (files, entries)."""
    files = entries = 0
    for dirpath, _, names in os.walk(root):
        for name in sorted(names):
            if not name.endswith(".so"):
                continue
            path = _rename_android_extension(os.path.join(dirpath, name))
            result = patch_elf(path)
            if result:
                files += 1
                entries += result[1]
    return files, entries


def main():
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ROOT)
    if not os.path.isdir(root):
        raise SystemExit(f"no such directory: {root}")
    files, entries = patch_tree(root)
    print(f"patched {files} shared objects ({entries} version entries) "
          f"under {root}")


if __name__ == "__main__":
    main()
