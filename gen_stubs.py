import re

funcs = [l.strip() for l in open(r"E:\sirildeps\stub-functions.txt") if l.strip()]
skip = {"gui_log_message", "execute_idle_and_wait_for_it", "queue_redraw_and_wait_for_it", "set_progress_bar_data"}
out = []
out.append('/* Auto-generated headless stubs for GUI-only Siril symbols. */\n')
for f in funcs:
    if f in skip or not re.match(r"^[A-Za-z_]\w*$", f):
        continue
    out.append("long %s() { return 0; }" % f)
open(r"E:\Siril Android Port\android\app\src\main\cpp\gui_stubs.c", "w").write("\n".join(out) + "\n")
print("generated", len(out) - 1)
