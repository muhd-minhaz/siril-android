"""Strip ELF shared-object version suffixes in SONAME and DT_NEEDED entries.

Android's APK native-library merger drops versioned suffixes from file names,
which breaks loading of libraries whose SONAME/NEEDED still contain them.
This tool rewrites the strings in place (new names are always shorter) and
renames the library files to their unversioned form.
"""
import os, re, struct, sys, shutil

DT_NEEDED = 1
DT_SONAME = 14

ver_re = re.compile(r"^(.*\.so)(?:\.\d[\d.]*)$")

def unversion(name):
    m = ver_re.match(name)
    return m.group(1) if m else name

def patch_elf(path):
    data = bytearray(open(path, "rb").read())
    if data[:4] != b"\x7fELF" or data[4] != 2:
        return False
    e_shoff, = struct.unpack_from("<Q", data, 0x28)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 0x3A)
    sections = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link, sh_info, sh_addralign, sh_entsize = \
            struct.unpack_from("<IIQQQQIIQQ", data, off)
        sections.append(dict(name=sh_name, type=sh_type, offset=sh_offset,
                             size=sh_size, link=sh_link, entsize=sh_entsize))
    dyn = next((s for s in sections if s["type"] == 6), None)
    if not dyn:
        return False
    dynstr = sections[dyn["link"]]
    str_off, str_size = dynstr["offset"], dynstr["size"]
    changed = False
    ent = 16
    for pos in range(dyn["offset"], dyn["offset"] + dyn["size"], ent):
        tag, val = struct.unpack_from("<qQ", data, pos)
        if tag in (DT_NEEDED, DT_SONAME):
            start = str_off + val
            end = data.find(b"\0", start)
            if end < 0:
                continue
            old = data[start:end].decode("utf-8", "replace")
            new = unversion(old)
            if new != old:
                if len(new) > len(old):
                    raise RuntimeError("cannot grow string: %s -> %s" % (old, new))
                data[start:start + len(old)] = new.encode() + b"\0" * (len(old) - len(new))
                changed = True
    if changed:
        open(path, "wb").write(data)
    return changed

def soname(path):
    data = open(path, "rb").read()
    # very small helper: find DT_SONAME via patch routines is overkill; not needed

def group_files(libdir):
    groups = {}
    for f in os.listdir(libdir):
        p = os.path.join(libdir, f)
        if not os.path.isfile(p):
            continue
        m = re.match(r"^(.+\.so)(?:\.\d[\d.]*)?$", f)
        if not m:
            continue
        groups.setdefault(m.group(1), []).append(p)
    return groups

def process_dir(libdir, verbose=True):
    renamed = 0
    for base, paths in group_files(libdir).items():
        # pick the largest real file as the payload
        payload = max(paths, key=lambda p: os.path.getsize(p))
        changed = patch_elf(payload)
        target = os.path.join(libdir, base)
        if os.path.abspath(payload) != os.path.abspath(target):
            if os.path.exists(target):
                os.remove(target)
            os.replace(payload, target)
            renamed += 1
        # remove leftover versioned siblings
        for p in paths:
            if os.path.abspath(p) != os.path.abspath(target) and os.path.exists(p):
                os.remove(p)
    if verbose:
        print("processed %s: %d renamed" % (libdir, renamed))

if __name__ == "__main__":
    for d in sys.argv[1:]:
        process_dir(d)
