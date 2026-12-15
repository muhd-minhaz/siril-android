"""Regenerate android/app/src/main/cpp/gui_stubs.c from deps/stub-functions.txt."""
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
DEPS = os.environ.get("SIRIL_DEPS_ROOT", os.path.join(ROOT, "deps"))

funcs = [l.strip() for l in open(os.path.join(DEPS, "stub-functions.txt")) if l.strip()]
skip = {"gui_log_message", "execute_idle_and_wait_for_it", "queue_redraw_and_wait_for_it", "set_progress_bar_data"}
out = []
out.append('/* Auto-generated headless stubs for GUI-only Siril symbols. */\n')
for f in funcs:
    if f in skip or not re.match(r"^[A-Za-z_]\w*$", f):
        continue
    out.append("long %s() { return 0; }" % f)
dest = os.path.join(ROOT, "android", "app", "src", "main", "cpp", "gui_stubs.c")
open(dest, "w").write("\n".join(out) + "\n")
print("generated", len(out) - 1)
