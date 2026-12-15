"""Write SIRIL_SOURCES.txt: the non-GUI source list from siril's meson.build."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
p = (sys.argv[1] if len(sys.argv) > 1
     else os.path.join(ROOT, "siril", "src", "meson.build"))
s = open(p).read()
start = s.index("src_files = [")
end = s.index("]", start)
block = s[start:end]
files = re.findall(r"'([^']+)'", block)
out = []
for f in files:
    if f.startswith("gui/"):
        continue
    if f == "livestacking/gui.c":
        continue
    if f.startswith("tests/"):
        continue
    out.append(f)
print(len(files), len(out))
open(os.path.join(ROOT, "SIRIL_SOURCES.txt"), "w").write("\n".join(out))
