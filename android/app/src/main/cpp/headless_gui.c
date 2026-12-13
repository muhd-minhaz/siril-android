/* Headless replacements for the few GUI functions that have real logic.
 * Everything else is stubbed in gui_stubs.c. */
#ifdef HAVE_CONFIG_H
#include <config.h>
#endif

#include "core/siril.h"
#include "gui/progress_and_log.h"
#include "gui/utils.h"
#include "gui/image_interactions.h"
#include "gui/image_display.h"

/* Global state normally defined in main.c / gui files */
cominfo com;
guiinfo gui;
fits gfit;
mouse_status_enum mouse_status;

/* Siril schedules several "idle" callbacks to finish a processing step and
 * waits for them. With no GTK main loop we simply run the callback inline. */
void execute_idle_and_wait_for_it(gboolean (*idle)(gpointer), gpointer arg) {
	if (idle)
		idle(arg);
}

void queue_redraw_and_wait_for_it(remap_type doremap) {
	(void)doremap;
}

void set_progress_bar_data(const char *text, double progress) {
	(void)text;
	(void)progress;
}
