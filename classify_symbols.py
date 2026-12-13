import os, re, sys

root = r"E:\Siril Android Port\siril\src"
missing = [l.strip() for l in open(r"E:\sirildeps\missing-symbols.txt") if l.strip()]
headers = []
for dp, dn, fn in os.walk(root):
    for f in fn:
        if f.endswith(".h"):
            headers.append(os.path.join(dp, f))

text = {}
for h in headers:
    try:
        text[h] = open(h, encoding="utf-8", errors="replace").read()
    except Exception:
        pass

variables = []
functions = []
for sym in missing:
    found_var = False
    found_func = False
    for h, t in text.items():
        # extern declaration of variable
        if re.search(r"extern\s+[A-Za-z_][\w \t\*]*\b" + re.escape(sym) + r"\s*(\[|;)", t):
            found_var = True
        # function declaration / definition
        if re.search(r"\b" + re.escape(sym) + r"\s*\([^;{]*\)\s*[;{]", t):
            found_func = True
    if found_var and not found_func:
        variables.append(sym)
    else:
        functions.append(sym)

print("VARIABLES (%d):" % len(variables))
for v in variables: print("  " + v)
print("FUNCTIONS (%d)" % len(functions))
open(r"E:\sirildeps\stub-functions.txt", "w").write("\n".join(functions))
