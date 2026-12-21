"""Rewrite versioned DT_NEEDED sonames in bundled ELF libraries.

Our native libraries are built without SONAME version suffixes (libssl.so,
libcrypto.so, libz.so, ...), while the Termux Python extension modules were
linked against the versioned names (libssl.so.3, libcrypto.so.3, ...).
Android's dynamic linker does not consult LD_LIBRARY_PATH for names inside
permitted-directory namespaces, so the versioned lookups fail at dlopen time.

This tool patches the DT_NEEDED and DT_SONAME strings in the bundled
libraries so they reference the unversioned soname that actually exists in
jniLibs (or the renamed OpenSSL 4 libraries). The strings live in .dynstr;
replacing "libssl.so.3" with "libssl.so" is shorter, so the remainder is
NUL-padded in place and the string table stays valid.

Usage: python tools/patch_sonames.py [--dry-run]
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
JNI_LIBS = os.path.join(HERE, "..", "android", "app", "src", "main", "jniLibs", "arm64-v8a")

DT_NULL = 0
DT_NEEDED = 1
DT_STRTAB = 5
DT_SONAME = 14
SHT_DYNAMIC = 6
PT_LOAD = 1

# Python 3.14 links OpenSSL 4 while the engine/libcurl link OpenSSL 3; see
# tools/fetch_deps.py PYTHON_RENAMED_LIBS.
RENAMES = {
    "libssl.so.4": "libssl4.so",
    "libcrypto.so.4": "libcrypto4.so",
}


def parse_elf(data):
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return None  # not ELF64 little-endian
    e_shoff, = struct.unpack_from("<Q", data, 0x28)
    e_shentsize, e_shnum = struct.unpack_from("<HH", data, 0x3A)
    e_phoff, = struct.unpack_from("<Q", data, 0x20)
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 0x36)
    sections = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_type, = struct.unpack_from("<I", data, off + 4)
        sh_offset, = struct.unpack_from("<Q", data, off + 0x18)
        sh_size, = struct.unpack_from("<Q", data, off + 0x20)
        sh_link, = struct.unpack_from("<I", data, off + 0x28)
        sh_addr, = struct.unpack_from("<Q", data, off + 0x10)
        sections.append({"type": sh_type, "offset": sh_offset, "size": sh_size,
                         "link": sh_link, "addr": sh_addr})
    segs = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type, = struct.unpack_from("<I", data, off)
        p_offset, = struct.unpack_from("<Q", data, off + 8)
        p_vaddr, = struct.unpack_from("<Q", data, off + 16)
        p_filesz, = struct.unpack_from("<Q", data, off + 32)
        if p_type == PT_LOAD:
            segs.append((p_vaddr, p_offset, p_filesz))
    return sections, segs


def vaddr_to_offset(segs, addr):
    for vaddr, offset, filesz in segs:
        if vaddr <= addr < vaddr + filesz:
            return offset + (addr - vaddr)
    return None


def dynamic_strings(data, sections, segs, tag_wanted):
    """Yield (file_offset_of_string, name) for DT_NEEDED/DT_SONAME entries."""
    for sec in sections:
        if sec["type"] != SHT_DYNAMIC:
            continue
        # For SHT_DYNAMIC, sh_link is the index of the associated string
        # table (.dynstr), and DT_NEEDED/DT_SONAME values are offsets into it.
        str_off = sections[sec["link"]]["offset"]
        count = sec["size"] // 16
        for i in range(count):
            tag, val = struct.unpack_from("<qQ", data, sec["offset"] + i * 16)
            if tag == DT_NULL:
                break
            if tag != tag_wanted:
                continue
            name_off = str_off + val
            end = data.index(b"\x00", name_off)
            yield name_off, data[name_off:end].decode()


def needed_entries(data, sections, segs):
    """Yield (file_offset_of_string, name) for each DT_NEEDED."""
    return dynamic_strings(data, sections, segs, DT_NEEDED)


def _rewrite(data, off, name, available):
    if name in RENAMES and RENAMES[name] in available:
        new = RENAMES[name]
    elif ".so." in name:
        new = name.split(".so.")[0] + ".so"
        if new not in available or new == name:
            return None
    else:
        return None
    raw = name.encode()
    if len(new) > len(raw):
        return None
    data[off:off + len(raw)] = new.encode() + b"\x00" * (len(raw) - len(new))
    return new


def patch_file(path, available, dry_run):
    with open(path, "rb") as f:
        data = bytearray(f.read())
    parsed = parse_elf(data)
    if not parsed:
        return []
    sections, segs = parsed
    changes = []
    for tag in (DT_NEEDED, DT_SONAME):
        for off, name in dynamic_strings(data, sections, segs, tag):
            new = _rewrite(data, off, name, available)
            if new:
                changes.append((name, new))
    if changes and not dry_run:
        with open(path, "wb") as f:
            f.write(data)
    return changes


def main():
    dry = "--dry-run" in sys.argv
    available = {n for n in os.listdir(JNI_LIBS) if n.endswith(".so")}
    total = 0
    for name in sorted(os.listdir(JNI_LIBS)):
        if not name.endswith(".so"):
            continue
        path = os.path.join(JNI_LIBS, name)
        changes = patch_file(path, available, dry)
        if changes:
            total += len(changes)
            print(f"{name}: " + ", ".join(f"{a} -> {b}" for a, b in changes))
    print(f"{'would patch' if dry else 'patched'} {total} DT_NEEDED entries")


if __name__ == "__main__":
    main()
