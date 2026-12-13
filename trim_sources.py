import re
p=r"C:\Users\Minhaz\Documents\Default Project\tools\siril_src\siril-1.4.5\src\meson.build"
s=open(p).read()
start=s.index("src_files = [")
end=s.index("]", start)
block=s[start:end]
files=re.findall(r"'([^']+)'", block)
out=[]
for f in files:
    if f.startswith("gui/"): continue
    if f=="livestacking/gui.c": continue
    if f.startswith("tests/"): continue
    out.append(f)
print(len(files), len(out))
open(r"E:\Siril Android Port\SIRIL_SOURCES.txt","w").write("\n".join(out))