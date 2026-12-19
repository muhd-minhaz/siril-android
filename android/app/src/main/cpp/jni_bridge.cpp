#include <jni.h>
#include <string>
#include <cstring>
#include <cstdlib>
#include <clocale>
#include <vector>
#include <cmath>
#include <algorithm>
#include <android/log.h>

#include "config.h"

#include <glib.h>
#include <gsl/gsl_errno.h>
#include <fftw3.h>
#include <libintl.h>
#ifdef HAVE_LIBCURL
#include <curl/curl.h>
#endif

#include "config.h"
#include "git-version.h"

extern "C" {
#include "core/siril.h"
#include "core/command.h"
#include "core/proto.h"
#include "core/initfile.h"
#include "core/siril_log.h"
#include "core/siril_app_dirs.h"
#include "core/siril_language.h"
#include "core/command_line_processor.h"
#include "core/processing.h"
#include "core/OS_utils.h"
#include "core/icc_profile.h"
}
#include "algos/siril_random.h"
extern "C" {
#include "algos/background_extraction.h"
}
extern "C" {
#include "io/conversion.h"
#include "io/sequence.h"
#include "io/image_format_fits.h"
extern "C" {
#include "io/single_image.h"
}
#include "filters/asinh.h"
#include "filters/synthstar.h"
#include "filters/mtf.h"
#include "filters/ght.h"
#include "filters/curve_transform.h"
#include "algos/statistics.h"
#include "core/undo.h"
#include "io/siril_pythonmodule.h"
}

// Prebuilt Termux libraries (libXISF) were compiled against an older libc++
// that exposed __hash_memory. NDK r27's libc++_shared no longer exports it, so
// provide a compatible implementation from libsiril. Only std::hash results are
// affected; the value just has to be deterministic within the process.
extern "C" __attribute__((visibility("default"), used))
size_t siril_hash_memory_shim(const void *ptr, size_t size)
    asm("_ZNSt6__ndk113__hash_memoryEPKvm");
extern "C" size_t siril_hash_memory_shim(const void *ptr, size_t size) {
    const unsigned char *p = static_cast<const unsigned char *>(ptr);
    unsigned long long h = 1469598103934665603ULL;
    for (size_t i = 0; i < size; ++i) {
        h ^= p[i];
        h *= 1099511628211ULL;
    }
    return (size_t)h;
}

#define LOG_TAG "SirilNative"

static JavaVM *g_vm = nullptr;
static jobject g_log_cb = nullptr;
static volatile int g_undo_epoch = 0;
static volatile int g_engine_epoch = 0;
static jmethodID g_log_method = nullptr;
static bool g_initialized = false;
static std::string g_files_dir;
/* 0 = RGB composite, 1..3 = single layer (R/G/B) preview. */
static int g_view_layer = 0;

/* When non-null, Siril log output is also accumulated here so a command's
 * console text can be returned to Kotlin (dialogs such as Statistics). */
static GString *g_capture = nullptr;
static GMutex g_capture_mutex;

static void log_to_java(const char *msg) {
    __android_log_write(ANDROID_LOG_INFO, LOG_TAG, msg);
    if (!g_vm || !g_log_cb || !g_log_method)
        return;
    JNIEnv *env = nullptr;
    bool attached = false;
    jint rc = g_vm->GetEnv((void **)&env, JNI_VERSION_1_6);
    if (rc == JNI_EDETACHED) {
        if (g_vm->AttachCurrentThread(&env, nullptr) != JNI_OK)
            return;
        attached = true;
    } else if (rc != JNI_OK) {
        return;
    }
    jstring jmsg = env->NewStringUTF(msg);
    if (jmsg) {
        env->CallVoidMethod(g_log_cb, g_log_method, jmsg);
        env->DeleteLocalRef(jmsg);
    }
    if (attached)
        g_vm->DetachCurrentThread();
}

/* Called by Siril for every log message. */
extern "C" void gui_log_message(const char *msg, const char *color) {
    (void)color;
    if (!msg)
        return;
    g_mutex_lock(&g_capture_mutex);
    if (g_capture) {
        g_string_append(g_capture, msg);
        size_t len = strlen(msg);
        if (len == 0 || msg[len - 1] != '\n')
            g_string_append_c(g_capture, '\n');
    }
    g_mutex_unlock(&g_capture_mutex);
    log_to_java(msg);
}

static void set_env(const char *name, const std::string &value) {
    g_setenv(name, value.c_str(), TRUE);
}

static void prepare_directories(const std::string &files_dir) {
    std::string home = files_dir;
    std::string tmp = files_dir + "/tmp";
    std::string config = files_dir + "/config";
    std::string data = files_dir + "/data";
    std::string cache = files_dir + "/cache";

    g_mkdir_with_parents(tmp.c_str(), 0700);
    g_mkdir_with_parents(config.c_str(), 0700);
    g_mkdir_with_parents(data.c_str(), 0700);
    g_mkdir_with_parents(cache.c_str(), 0700);

    set_env("HOME", home);
    set_env("TMPDIR", tmp);
    set_env("XDG_CONFIG_HOME", config);
    set_env("XDG_DATA_HOME", data);
    set_env("XDG_CACHE_HOME", cache);
    set_env("SIRIL_SHM_DIR", tmp);
    set_env("FONTCONFIG_PATH", files_dir + "/etc/fonts");
    set_env("GDK_PIXBUF_MODULE_FILE", files_dir + "/etc/loaders.cache");
}

/* Mirrors the headless initialization done by src/main-cli.c. */
static bool siril_init() {
    if (g_initialized)
        return true;

    prepare_directories(g_files_dir);

    com.headless = TRUE;
    com.script = TRUE;

    initialize_siril_directories();

    setlocale(LC_NUMERIC, "C");
    bindtextdomain(PACKAGE, siril_get_locale_dir());
    bind_textdomain_codeset(PACKAGE, "UTF-8");
    textdomain(PACKAGE);

    siril_initialize_rng();

    /* global_initialization, copied from main-cli.c */
    gsl_set_error_handler_off();
    com.star_is_seqdata = FALSE;
    com.stars = NULL;
    com.tilt = NULL;
    com.uniq = NULL;
    com.kernel = NULL;
    com.kernelsize = 0;
    com.kernelchannels = 0;
    memset(&com.selection, 0, sizeof(rectangle));
    memset(com.layers_hist, 0, sizeof(com.layers_hist));
    initialize_default_settings();
#ifdef HAVE_FFTW3F_THREADS
    fftwf_init_threads();
#endif

    initialize_sequence(&com.seq, TRUE);

    if (checkinitfile()) {
        log_to_java("Could not load or create settings file");
        return false;
    }

    if (com.pref.lang)
        language_init(com.pref.lang);

    gchar *version_string = get_siril_version_string();
    gchar *welcome = g_strdup_printf("Welcome to %s\n", version_string);
    log_to_java(welcome);
    g_free(welcome);
    g_free(version_string);

    initialize_converters();

    siril_change_dir(g_files_dir.c_str(), NULL);
    if (com.pref.wd)
        g_free(com.pref.wd);
    com.pref.wd = g_strdup(g_files_dir.c_str());

    init_num_procs();
    initialize_profiles_and_transforms();

#ifdef HAVE_LIBCURL
    curl_global_init(0L);
#endif

    g_initialized = true;
    return true;
}

static std::string jstr(JNIEnv *env, jstring s) {
    if (!s)
        return std::string();
    const char *c = env->GetStringUTFChars(s, nullptr);
    std::string out = c ? c : "";
    if (c)
        env->ReleaseStringUTFChars(s, c);
    return out;
}

extern "C" {

JNIEXPORT jint JNI_OnLoad(JavaVM *vm, void *) {
    g_vm = vm;
    return JNI_VERSION_1_6;
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_init(JNIEnv *env, jclass, jstring appFilesDir) {
    g_files_dir = jstr(env, appFilesDir);
    if (!siril_init())
        return env->NewStringUTF("Siril initialization failed");
    return nullptr;
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_version(JNIEnv *env, jclass) {
    return env->NewStringUTF("Siril " VERSION);
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_runCommand(JNIEnv *env, jclass, jstring cmd) {
    std::string line = jstr(env, cmd);
    if (!g_initialized)
        return env->NewStringUTF("Siril is not initialized");
    if (gfit.rx >= 1) {
        // Record an undo state before the command runs, so the toolbar Undo
        // button can revert it. (GUI dialogs do this in their Apply callbacks;
        // the headless/CLI path has no such callback.)
        undo_save_state(&gfit, "%s", line.c_str());
        g_undo_epoch++;
        gfit.history = g_slist_append(gfit.history, strdup(line.c_str()));
    }
    int ret = processcommand(line.c_str(), TRUE);
    if (ret == CMD_OK)
        return nullptr;
    gchar *err = g_strdup_printf("%s (code %d)", cmd_err_to_str((cmd_errors)ret), ret);
    jstring out = env->NewStringUTF(err);
    g_free(err);
    return out;
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_loadSequence(JNIEnv *env, jclass, jstring seqPath) {
    std::string path = jstr(env, seqPath);
    if (!g_initialized)
        return env->NewStringUTF("Siril is not initialized");
    if (path.empty())
        return env->NewStringUTF("no sequence selected");
    /* load_seq is marked non-scriptable upstream because scripts may not
     * replace the user's open sequence behind their back. Loading one from
     * the app's UI is the desktop "Open sequence" action, so run it with
     * com.script cleared (com.headless stays TRUE: set_seq skips all GTK
     * updates in that case). */
    if (path.find('"') != std::string::npos)
        return env->NewStringUTF("sequence path contains an unsupported quote");
    std::string line = "load_seq \"" + path + "\"";
    gboolean saved_script = com.script;
    com.script = FALSE;
    int ret = processcommand(line.c_str(), TRUE);
    com.script = saved_script;
    if (ret == CMD_OK)
        return nullptr;
    gchar *err = g_strdup_printf("%s (code %d)", cmd_err_to_str((cmd_errors)ret), ret);
    jstring out = env->NewStringUTF(err);
    g_free(err);
    return out;
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_getCwd(JNIEnv *env, jclass) {
    if (!com.wd)
        return env->NewStringUTF("");
    return env->NewStringUTF(com.wd);
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_getSequenceName(JNIEnv *env, jclass) {
    if (!g_initialized || !sequence_is_loaded() || !com.seq.seqname)
        return nullptr;
    return env->NewStringUTF(com.seq.seqname);
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_runCommandCapture(JNIEnv *env, jclass, jstring cmd) {
    std::string line = jstr(env, cmd);
    if (!g_initialized)
        return env->NewStringUTF("Siril is not initialized");

    g_mutex_lock(&g_capture_mutex);
    if (g_capture)
        g_string_free(g_capture, TRUE);
    g_capture = g_string_new(nullptr);
    g_mutex_unlock(&g_capture_mutex);

    /* tilt/disto are marked non-scriptable in Siril's command table, so
     * processcommand() rejects them when com.script is TRUE. Calling their
     * handlers directly bypasses that check while keeping com.script TRUE —
     * important because tilt runs findstar internally, which deadlocks in
     * headless mode if update_GUI gets enabled by clearing com.script. */
    const bool is_tilt = line.rfind("tilt", 0) == 0;
    const bool is_disto = line.rfind("disto", 0) == 0;
    if (is_tilt || is_disto) {
        std::vector<char> buf(line.begin(), line.end());
        buf.push_back('\0');
        int nb = 0;
        parse_line(buf.data(), (int)line.size(), &nb);
        if (is_tilt) process_tilt(nb);
        else process_disto(nb);
    } else {
        processcommand(line.c_str(), TRUE);
    }

    g_mutex_lock(&g_capture_mutex);
    std::string out = g_capture ? g_capture->str : "";
    if (g_capture) {
        g_string_free(g_capture, TRUE);
        g_capture = nullptr;
    }
    g_mutex_unlock(&g_capture_mutex);

    return env->NewStringUTF(out.c_str());
}

/* Runs Siril's conversion worker on an explicit file list, mirroring the
 * desktop conversion dialog (gui/conversion.c initialize_convert()).  Using
 * the list instead of scanning the working directory keeps already converted
 * sequence frames out of the input set.  Returns 0 on success. */
JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_convertFiles(JNIEnv *env, jclass,
        jobjectArray files, jstring destroot, jint startIndex, jint outputType,
        jboolean debayer, jboolean makeLink) {
    if (!g_initialized)
        return -1;
    if (!com.wd)
        return -2;
    int count = files ? env->GetArrayLength(files) : 0;
    if (count <= 0)
        return -3;

    gchar **list = g_new0(gchar *, count + 1);
    for (int i = 0; i < count; i++) {
        jstring s = (jstring)env->GetObjectArrayElement(files, i);
        list[i] = g_strdup(jstr(env, s).c_str());
        env->DeleteLocalRef(s);
    }

    struct _convert_data *args = g_new0(struct _convert_data, 1);
    args->start = startIndex > 0 ? startIndex : 1;
    args->list = list;
    args->total = count;
    args->input_has_a_seq = FALSE;
    args->input_has_a_film = FALSE;
    args->debayer = debayer;
    args->make_link = makeLink;
    args->output_type = (sequence_type)outputType;
    args->multiple_output = FALSE;
    args->update_GUI = FALSE;
    args->destroot = g_strdup(jstr(env, destroot).c_str());
    gettimeofday(&args->t_start, nullptr);

    if (!start_in_new_thread(convert_thread_worker, args)) {
        g_strfreev(list);
        g_free(args->destroot);
        g_free(args);
        return -4;
    }

    // Same completion wait as processcommand(..., TRUE).
    while (get_thread_run()) {
        if (waiting_for_thread())
            break;
        g_usleep(100000);
        remove_child_from_children((GPid)-2);
    }
    return 0;
}

/* Configure the bundled CPython runtime. Siril's python module spawns the
 * interpreter found in SIRIL_PYTHON_EXE (in the executable native-library
 * directory) and inherits these variables when launching it. */
JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_setScriptPaths(JNIEnv *env, jclass, jobjectArray paths) {
    if (!paths)
        return;
    g_slist_free_full(g_steal_pointer(&com.pref.gui.script_path), g_free);
    jsize n = env->GetArrayLength(paths);
    for (jsize i = 0; i < n; i++) {
        jstring s = (jstring)env->GetObjectArrayElement(paths, i);
        if (!s)
            continue;
        std::string p = jstr(env, s);
        env->DeleteLocalRef(s);
        if (!p.empty())
            com.pref.gui.script_path = g_slist_append(com.pref.gui.script_path, g_strdup(p.c_str()));
    }
}

JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_setStarnetExe(JNIEnv *env, jclass, jstring path) {
    std::string p = jstr(env, path);
    if (com.pref.starnet_exe)
        free(com.pref.starnet_exe);
    com.pref.starnet_exe = strdup(p.c_str());
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_configurePython(JNIEnv *env, jclass,
        jstring filesDir, jstring nativeDir, jint qtPort) {
    if (!g_initialized)
        return env->NewStringUTF("Siril is not initialized");
    std::string fd = jstr(env, filesDir);
    std::string nd = jstr(env, nativeDir);
    std::string home = fd + "/python";
    std::string lib = home + "/lib/python3.14";
    std::string site = lib + "/site-packages";
    std::string shm = fd + "/shm";
    setenv("PYTHONHOME", home.c_str(), 1);
    // python-user holds modules/wheels imported by the user from the Script
    // Manager; it persists across app updates and precedes bundled packages.
    setenv("PYTHONPATH", (fd + "/python-user:" + lib + ":" + lib + "/lib-dynload:" + site).c_str(), 1);
    setenv("PYTHONUNBUFFERED", "1", 1);
    setenv("PYTHONUTF8", "1", 1);
    setenv("VIRTUAL_ENV", home.c_str(), 1);
    setenv("SIRIL_PYTHON_EXE", (nd + "/libpythonlauncher.so").c_str(), 1);
    setenv("SIRIL_QT_PORT", std::to_string(qtPort).c_str(), 1);
    setenv("SIRIL_SHM_DIR", shm.c_str(), 1);
    setenv("TMPDIR", shm.c_str(), 1);
    // Versioned SONAME aliases (libz.so.1, libcrypto.so.3, ...) live in
    // filesDir/pylibs as symlinks into the native-library directory.
    setenv("LD_LIBRARY_PATH", (nd + ":" + fd + "/pylibs").c_str(), 1);
    com.python_version.major_version = 3;
    com.python_version.minor_version = 14;
    com.python_version.micro_version = 10;
    return nullptr;
}

struct PythonLaunch {
    gchar *path;      /* ownership transfers to execute_python_script() */
    gchar **argv;
};

static gpointer python_launch_thread(gpointer data) {
    PythonLaunch *l = (PythonLaunch *)data;
    /* Desktop Siril runs GUI Python scripts with com.script=FALSE (the
     * script's siril.cmd() calls are interactive-context commands, even
     * load_seq, while com.python_script marks the Python session). Our
     * engine boots headless with com.script permanently TRUE, so clear it
     * for the lifetime of a Scripts-menu launch and restore it after.
     * pyscript calls made from inside a script keep CLI mode because they
     * do not go through this helper. */
    gboolean saved_script = com.script;
    com.script = FALSE;
    /* sync=TRUE waits for the script process in this helper thread, like
     * command.c's process_pyscript(), so cleanup does not depend on a GLib
     * main loop (the Android port is headless). */
    execute_python_script(l->path, TRUE, TRUE, l->argv, FALSE, FALSE, FALSE);
    com.script = saved_script;
    if (l->argv)
        g_strfreev(l->argv);
    g_free(l);
    return nullptr;
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_runPythonScript(JNIEnv *env, jclass,
        jstring path, jstring args) {
    if (!g_initialized)
        return env->NewStringUTF("Siril is not initialized");
    std::string p = jstr(env, path);
    std::string a = args ? jstr(env, args) : "";
    gchar **argv = nullptr;
    gint argc = 0;
    GError *error = nullptr;
    if (!a.empty() && !g_shell_parse_argv(a.c_str(), &argc, &argv, &error)) {
        std::string msg = error ? error->message : "invalid script arguments";
        if (error)
            g_error_free(error);
        return env->NewStringUTF(msg.c_str());
    }
    PythonLaunch *launch = g_new0(PythonLaunch, 1);
    launch->path = g_strdup(p.c_str());
    launch->argv = argv;
    /* Scripts launched from the app's Scripts menu (or the Scripts dialog)
     * must behave like desktop Siril's script_menu.c: from_cli=FALSE so
     * sirilpy's is_cli() is false and GUI-mode scripts open their window
     * instead of running in argparse/CLI mode. */
    GThread *thread = g_thread_new("script-python", python_launch_thread, launch);
    if (!thread) {
        if (argv)
            g_strfreev(argv);
        g_free(launch->path);
        g_free(launch);
        return env->NewStringUTF("failed to start Python script thread");
    }
    g_thread_unref(thread);
    return nullptr;
}

JNIEXPORT jstring JNICALL
Java_org_siril_android_NativeBridge_runScript(JNIEnv *env, jclass, jstring path) {
    std::string p = jstr(env, path);
    if (!g_initialized)
        return env->NewStringUTF("Siril is not initialized");

    GError *error = nullptr;
    GFile *file = g_file_new_for_path(p.c_str());
    GInputStream *stream = (GInputStream *)g_file_read(file, nullptr, &error);
    g_object_unref(file);
    if (!stream) {
        std::string msg = error ? error->message : "cannot open script";
        if (error)
            g_error_free(error);
        jstring out = env->NewStringUTF(msg.c_str());
        return out;
    }
    gpointer ret = execute_script(stream);
    // execute_script() takes ownership of the stream and unrefs it.
    if (ret)
        return env->NewStringUTF("Script execution failed");
    return nullptr;
}

JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_cancel(JNIEnv *, jclass) {
    if (g_initialized)
        stop_processing_thread();
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_getUndoEpoch(JNIEnv *, jclass) {
    return g_undo_epoch;
}

/* Called by the engine's Python command handler after each iface.cmd(). */
extern "C" void android_mark_engine_changed(void) {
    g_engine_epoch++;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_getEngineEpoch(JNIEnv *, jclass) {
    return g_engine_epoch;
}

/* Builds an ARGB preview of the currently loaded image, downsampled to fit
 * within maxW x maxH. The returned array is [width, height, pixels...]. */
static jobject build_preview(JNIEnv *env, jint maxW, jint maxH) {
    if (!g_initialized || gfit.rx < 1 || gfit.ry < 1)
        return nullptr;
    if (gfit.type == DATA_USHORT && !gfit.data)
        return nullptr;
    if (gfit.type == DATA_FLOAT && !gfit.fdata)
        return nullptr;

    const int layers = (gfit.naxes[2] >= 3) ? 3 : 1;
    if (maxW < 1) maxW = 1024;
    if (maxH < 1) maxH = 1024;

    const int rx = (int)gfit.rx, ry = (int)gfit.ry;
    int step = (int)std::ceil(std::max((double)rx / maxW, (double)ry / maxH));
    if (step < 1) step = 1;
    const int w = (rx + step - 1) / step;
    const int h = (ry + step - 1) / step;

    // Siril stores FITS rows bottom-to-top (row 0 is the bottom of the image),
    // while the screen draws row 0 at the top. Flip here so the preview is
    // upright; all UI overlays use top-based image coordinates.
    auto sample = [&](int layer, int x, int y) -> float {
        size_t idx = (size_t)(ry - 1 - y) * rx + x;
        if (gfit.type == DATA_USHORT) {
            const WORD *p = (gfit.pdata[layer] != nullptr) ? gfit.pdata[layer] : gfit.data;
            return p ? (float)p[idx] / 65535.0f : 0.0f;
        }
        if (gfit.type == DATA_FLOAT) {
            const float *p = (gfit.fpdata[layer] != nullptr) ? gfit.fpdata[layer] : gfit.fdata;
            return p ? p[idx] : 0.0f;
        }
        return 0.0f;
    };

    const bool single_layer = (layers == 3 && g_view_layer >= 1 && g_view_layer <= 3);
    const int first_layer = single_layer ? (g_view_layer - 1) : 0;
    const int last_layer = single_layer ? (g_view_layer - 1) : (layers - 1);

    // First pass: find the value range of the downsampled image (only the
    // selected channel when viewing a single layer).
    float vmin = 1e30f, vmax = -1e30f;
    for (int y = 0; y < ry; y += step) {
        for (int x = 0; x < rx; x += step) {
            for (int l = first_layer; l <= last_layer; l++) {
                float v = sample(l, x, y);
                if (v < vmin) vmin = v;
                if (v > vmax) vmax = v;
            }
        }
    }
    if (!(vmax > vmin)) {
        vmin = 0.0f;
        vmax = 1.0f;
    }
    const float scale = 1.0f / (vmax - vmin);
    // Siril's STF display mode is its autostretch: compute the MTF balance
    // from the image and apply it to preview pixels only.
    struct mtf_params stf_params = { 0 };
    bool has_stf = gui.rendering_mode == STF_DISPLAY &&
        find_linked_midtones_balance_default(&gfit, &stf_params) == 0;
    // Apply Siril's display (rendering) mode to the preview pixels only. This
    // mirrors make_index_for_current_display() in gui/image_display.c.
    // `f` is already normalised to the image's own [vmin, vmax] range above,
    // so display curves must work on the full 0..65535 domain here. Using
    // (vmax - vmin) as delta would divide by the range a second time and
    // saturate 8-bit images whose data is stored as 0..255.
    const double delta = 65535.0;
    // `absolute` is the pixel's real normalised value. Desktop Siril builds
    // the display LUT from that value; only the non-STF curves are defined on
    // the re-normalised [vmin, vmax] range used by the preview renderer.
    auto remap = [&](float f, float absolute) -> float {
        if (!(delta > 0.0)) return f;
        double i = (double)f * 65535.0;
        double val = i * (255.0 / delta);
        switch (gui.rendering_mode) {
            case LOG_DISPLAY: {
                double slope = fabs(255.0 / log(delta * 0.1));
                val = i < 10.0 ? 0.0 : log(i / 10.0) * slope;
                break;
            }
            case SQRT_DISPLAY:
                val = sqrt(i) * (255.0 / sqrt(delta));
                break;
            case SQUARED_DISPLAY:
                val = (i * i) * (255.0 / (delta * delta));
                break;
            case ASINH_DISPLAY:
                val = asinh(i / 1000.0) * (255.0 / asinh(delta * 0.001));
                break;
            case STF_DISPLAY: {
                // MTF parameters come from image statistics in the absolute
                // 0..1 domain, so they must be evaluated on the raw sample,
                // not on the preview's min/max-rescaled value. Using the
                // rescaled value crushed all shadow detail after a background
                // extraction changed the image's value range.
                double x = std::min(1.0, std::max(0.0, (double)absolute));
                val = has_stf ? (double)MTFp((float)x, stf_params) * 255.0
                              : 255.0 * x * x * (3.0 - 2.0 * x);
                break;
            }
            case HISTEQ_DISPLAY:
                val = sqrt(std::min(1.0, std::max(0.0, (double)f))) * 255.0;
                break;
            default:
                break;
        }
        return (float)std::min(1.0, std::max(0.0, val / 255.0));
    };

    std::vector<jint> buf((size_t)2 + (size_t)w * h);
    buf[0] = w;
    buf[1] = h;

    for (int j = 0; j < h; j++) {
        int y = j * step;
        for (int i = 0; i < w; i++) {
            int x = i * step;
            int r, g, b;
            if (single_layer) {
                float raw = sample(first_layer, x, y);
                float f = (raw - vmin) * scale;
                r = g = b = (int)(remap(f, raw) * 255.0f + 0.5f);
            } else if (layers == 3) {
                float ar = sample(0, x, y), ag = sample(1, x, y), ab = sample(2, x, y);
                float fr = (ar - vmin) * scale;
                float fg = (ag - vmin) * scale;
                float fb = (ab - vmin) * scale;
                r = (int)(remap(fr, ar) * 255.0f + 0.5f);
                g = (int)(remap(fg, ag) * 255.0f + 0.5f);
                b = (int)(remap(fb, ab) * 255.0f + 0.5f);
            } else {
                float raw = sample(0, x, y);
                float f = (raw - vmin) * scale;
                r = g = b = (int)(remap(f, raw) * 255.0f + 0.5f);
            }
            buf[2 + (size_t)j * w + i] = (jint)(0xFF000000u | ((unsigned)r << 16) | ((unsigned)g << 8) | (unsigned)b);
        }
    }

    jintArray arr = env->NewIntArray((jsize)buf.size());
    if (!arr)
        return nullptr;
    env->SetIntArrayRegion(arr, 0, (jsize)buf.size(), buf.data());
    return arr;
}

JNIEXPORT jobject JNICALL
Java_org_siril_android_NativeBridge_getPreview(JNIEnv *env, jclass, jint maxW, jint maxH) {
    return build_preview(env, maxW, maxH);
}

JNIEXPORT jintArray JNICALL
Java_org_siril_android_NativeBridge_getHistogram(JNIEnv *env, jclass) {
    if (!g_initialized || gfit.rx < 1 || gfit.ry < 1)
        return nullptr;
    std::vector<jint> h((size_t)3 * 256, 0);
    const int layers = (gfit.naxes[2] >= 3) ? 3 : 1;
    const size_t n = (size_t)gfit.rx * gfit.ry;
    const size_t step = std::max<size_t>(1, n / 200000);
    for (size_t i = 0; i < n; i += step) {
        for (int l = 0; l < layers; l++) {
            double v = 0.0;
            if (gfit.type == DATA_USHORT) {
                const WORD *p = (gfit.pdata[l] != nullptr) ? gfit.pdata[l] : gfit.data;
                if (p) v = (double)p[i] / 65535.0;
            } else if (gfit.type == DATA_FLOAT) {
                const float *p = (gfit.fpdata[l] != nullptr) ? gfit.fpdata[l] : gfit.fdata;
                if (p) v = (double)p[i];
            }
            int bin = (int)(v * 255.0 + 0.5);
            if (bin < 0) bin = 0;
            if (bin > 255) bin = 255;
            h[(size_t)l * 256 + bin]++;
        }
    }
    jintArray arr = env->NewIntArray((jsize)h.size());
    if (arr) env->SetIntArrayRegion(arr, 0, (jsize)h.size(), h.data());
    return arr;
}

/* Exact desktop transfer curves for the stretch dialogs. Both use the same
 * functions Siril's GTK histogram dialog uses to draw its orange curve. */
JNIEXPORT jfloatArray JNICALL
Java_org_siril_android_NativeBridge_ghtCurve(JNIEnv *env, jclass, jint type,
        jfloat B, jfloat D, jfloat LP, jfloat SP, jfloat HP, jfloat BP, jint n) {
    if (n < 2) return nullptr;
    ght_compute_params c;
    memset(&c, 0, sizeof(c));
    GHTsetup(&c, B, D, LP, SP, HP, type);
    std::vector<float> v((size_t)n);
    for (int i = 0; i < n; i++) {
        float x = (float)i / (n - 1);
        float y = GHT(x, B, D, LP, SP, HP, BP, type, &c);
        v[i] = std::isfinite(y) ? y : x;
    }
    jfloatArray arr = env->NewFloatArray(n);
    if (arr) env->SetFloatArrayRegion(arr, 0, n, v.data());
    return arr;
}

JNIEXPORT jfloatArray JNICALL
Java_org_siril_android_NativeBridge_mtfCurve(JNIEnv *env, jclass,
        jfloat m, jfloat lo, jfloat hi, jint n) {
    if (n < 2) return nullptr;
    std::vector<float> v((size_t)n);
    for (int i = 0; i < n; i++) {
        float x = (float)i / (n - 1);
        float y = MTF(x, m, lo, hi);
        v[i] = std::isfinite(y) ? y : x;
    }
    jfloatArray arr = env->NewFloatArray(n);
    if (arr) env->SetFloatArrayRegion(arr, 0, n, v.data());
    return arr;
}

JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_setDisplayMode(JNIEnv *, jclass, jint mode) {
    if (!g_initialized) return;
    int m = mode;
    if (m < LINEAR_DISPLAY || m > HISTEQ_DISPLAY) m = LINEAR_DISPLAY;
    gui.rendering_mode = (display_mode)m;
    invalidate_stats_from_fit(&gfit);
}

JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_setViewLayer(JNIEnv *, jclass, jint layer) {
    g_view_layer = std::max(0, std::min(3, layer));
}

/* Star finder preferences used by findstar / psf / tilt / seqpsf. */
JNIEXPORT jfloatArray JNICALL
Java_org_siril_android_NativeBridge_getStarFinderSettings(JNIEnv *env, jclass) {
    if (!g_initialized) return nullptr;
    const auto &s = com.pref.starfinder_conf;
    float v[12] = {
        (float)s.radius, (float)s.sigma, (float)s.roundness,
        (float)s.focal_length, (float)s.pixel_size_x, (float)s.convergence,
        s.relax_checks ? 1.f : 0.f, (float)s.profile,
        (float)s.min_beta, (float)s.min_A, (float)s.max_A, (float)s.max_r
    };
    jfloatArray arr = env->NewFloatArray(12);
    if (arr) env->SetFloatArrayRegion(arr, 0, 12, v);
    return arr;
}

JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_setStarFinderSettings(JNIEnv *env, jclass, jfloatArray arr) {
    if (!g_initialized || !arr || env->GetArrayLength(arr) < 12) return;
    float v[12];
    env->GetFloatArrayRegion(arr, 0, 12, v);
    auto &s = com.pref.starfinder_conf;
    s.radius = (int)v[0];
    s.sigma = v[1];
    s.roundness = v[2];
    s.focal_length = v[3];
    s.pixel_size_x = v[4];
    s.convergence = (int)v[5];
    s.relax_checks = v[6] != 0.f;
    s.profile = (starprofile)(int)v[7];
    s.min_beta = v[8];
    s.min_A = v[9];
    s.max_A = v[10];
    s.max_r = v[11];
}

/* process_crop() prefers com.selection over its x/y/w/h arguments when a
 * selection is set, so clear it before running an explicit crop command. */
JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_clearSelection(JNIEnv *, jclass) {
    if (!g_initialized) return;
    memset(&com.selection, 0, sizeof(rectangle));
}

/* Sets the current selection rectangle used by commands such as `psf`,
 * `bg` and `profile`.  Values are clamped to the loaded image. */
JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_setSelection(JNIEnv *, jclass,
        jint x, jint y, jint w, jint h) {
    if (!g_initialized || gfit.rx < 1 || gfit.ry < 1) return;
    int ix = std::max(0, std::min((int)x, (int)gfit.rx - 1));
    int iy = std::max(0, std::min((int)y, (int)gfit.ry - 1));
    int iw = std::max(1, std::min((int)w, (int)gfit.rx - ix));
    int ih = std::max(1, std::min((int)h, (int)gfit.ry - iy));
    com.selection.x = ix;
    com.selection.y = iy;
    com.selection.w = iw;
    com.selection.h = ih;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_getImageWidth(JNIEnv *, jclass) {
    return g_initialized ? (jint)gfit.rx : 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_getImageHeight(JNIEnv *, jclass) {
    return g_initialized ? (jint)gfit.ry : 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_getImageLayers(JNIEnv *, jclass) {
    if (!g_initialized)
        return 0;
    return (gfit.naxes[2] >= 3) ? 3 : 1;
}

/* Camera information shown by the Information dialog (file_information_dialog.ui).
 * Returns {focal length, pixel size X, pixel size Y, binning X, binning Y,
 * binning_update} taken from the image keywords, falling back to the
 * preferences exactly like set_GUI_CAMERA(). */
JNIEXPORT jfloatArray JNICALL
Java_org_siril_android_NativeBridge_getCameraInfo(JNIEnv *env, jclass) {
    if (!g_initialized)
        return nullptr;
    float fl = gfit.keywords.focal_length > 0.0
        ? (float)gfit.keywords.focal_length
        : (float)com.pref.starfinder_conf.focal_length;
    float px = gfit.keywords.pixel_size_x > 0.0
        ? gfit.keywords.pixel_size_x
        : (float)com.pref.starfinder_conf.pixel_size_x;
    float py = gfit.keywords.pixel_size_y > 0.0
        ? gfit.keywords.pixel_size_y
        : (float)com.pref.starfinder_conf.pixel_size_x;
    if (py <= 0.0f)
        py = px;
    jfloat values[6] = {
        fl, px, py,
        (jfloat)gfit.keywords.binning_x,
        (jfloat)gfit.keywords.binning_y,
        com.pref.binning_update ? 1.0f : 0.0f
    };
    jfloatArray arr = env->NewFloatArray(6);
    if (!arr)
        return nullptr;
    env->SetFloatArrayRegion(arr, 0, 6, values);
    return arr;
}

/* Mirrors on_focal_entry_changed / on_pitchX/Y_entry_changed /
 * on_combobinning_changed / on_toggleButtonUnbinned_toggled: the values live in
 * the image keywords, so they are written to the FITS file on save. */
JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_setCameraInfo(JNIEnv *, jclass, jfloat focal,
        jfloat pixelX, jfloat pixelY, jint binX, jint binY, jboolean binningUpdate) {
    if (!g_initialized)
        return;
    gfit.keywords.focal_length = focal;
    gfit.keywords.pixel_size_x = pixelX;
    gfit.keywords.pixel_size_y = pixelY;
    gfit.keywords.binning_x = (unsigned int)(binX > 0 ? binX : 1);
    gfit.keywords.binning_y = (unsigned int)(binY > 0 ? binY : 1);
    com.pref.binning_update = binningUpdate ? TRUE : FALSE;
}

/* "Save as default values" from the Information dialog. */
JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_saveCameraDefaults(JNIEnv *, jclass) {
    if (!g_initialized)
        return;
    com.pref.starfinder_conf.focal_length = gfit.keywords.focal_length;
    com.pref.starfinder_conf.pixel_size_x = gfit.keywords.pixel_size_x;
    char buf[256];
    snprintf(buf, sizeof(buf),
        "Saved focal length %.2f and pixel size %.2f as default values",
        gfit.keywords.focal_length, gfit.keywords.pixel_size_x);
    gui_log_message(buf, nullptr);
}

/* "Clear" from the Information dialog: clear_sampling_setting_box(). */
JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_clearCameraInfo(JNIEnv *, jclass) {
    if (!g_initialized)
        return;
    gfit.keywords.focal_length = 0.0;
    gfit.keywords.pixel_size_x = 0.0f;
    gfit.keywords.pixel_size_y = 0.0f;
    gfit.keywords.binning_x = 1;
    gfit.keywords.binning_y = 1;
}

JNIEXPORT void JNICALL
Java_org_siril_android_NativeBridge_setLogCallback(JNIEnv *env, jclass, jobject cb) {    if (g_log_cb) {
        env->DeleteGlobalRef(g_log_cb);
        g_log_cb = nullptr;
    }
    g_log_method = nullptr;
    if (cb) {
        g_log_cb = env->NewGlobalRef(cb);
        jclass cls = env->GetObjectClass(cb);
        g_log_method = env->GetMethodID(cls, "onLog", "(Ljava/lang/String;)V");
        env->DeleteLocalRef(cls);
    }
}

/* ---------------------------------------------------------------------------
 * Non-destructive interactive previews (stretching dialogs).
 *
 * The desktop asinh dialog keeps a backup copy of the image, restores it on
 * every slider change and re-applies the transform, so dragging a slider never
 * compounds the stretch. The same scheme is used here: the engine keeps a
 * backup fits while a dialog is open, and every update rewrites the image data
 * from that backup before applying the transform.
 * ------------------------------------------------------------------------- */

static fits g_preview_backup = {};
static gboolean g_preview_saved = FALSE;
static guint g_preview_history_len = 0;

/* Preview commands append to gfit.history; they must not leak into the undo
 * history of the committed image, so the list is cut back to its original
 * length every time the backup is restored. */
static void trim_preview_history() {
    if (!g_preview_saved)
        return;
    while (gfit.history && g_slist_length(gfit.history) > g_preview_history_len) {
        GSList *last = g_slist_last(gfit.history);
        g_free(last->data);
        gfit.history = g_slist_delete_link(gfit.history, last);
    }
}

static void restore_preview_data() {
    if (!g_preview_saved)
        return;
    size_t depth = g_preview_backup.naxes[2] > 0 ? (size_t)g_preview_backup.naxes[2] : 1;
    size_t n = (size_t)g_preview_backup.naxes[0] * (size_t)g_preview_backup.naxes[1] * depth;
    if (g_preview_backup.type == DATA_USHORT && gfit.data && g_preview_backup.data)
        memcpy(gfit.data, g_preview_backup.data, n * sizeof(WORD));
    else if (g_preview_backup.type == DATA_FLOAT && gfit.fdata && g_preview_backup.fdata)
        memcpy(gfit.fdata, g_preview_backup.fdata, n * sizeof(float));
    trim_preview_history();
}

/* Desktop Siril's AutoStretch button in the histogram dialog: compute the
 * MTF balance from the original image (the preview backup while a dialog is
 * open), so the sliders can be set to the same values Apply will use. */
JNIEXPORT jfloatArray JNICALL
Java_org_siril_android_NativeBridge_autostretchParams(JNIEnv *env, jclass) {
    if (!g_initialized)
        return nullptr;
    struct mtf_params p;
    fits *src = g_preview_saved ? &g_preview_backup : &gfit;
    if (find_linked_midtones_balance_default(src, &p) != 0)
        return nullptr;
    float v[3] = { p.shadows, p.midtones, p.highlights };
    jfloatArray arr = env->NewFloatArray(3);
    if (arr) env->SetFloatArrayRegion(arr, 0, 3, v);
    return arr;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_beginPreview(JNIEnv *, jclass) {
    if (!g_initialized || gfit.rx < 1)
        return -1;
    if (g_preview_saved) {
        // A previous session was left open (for example the dialog was
        // destroyed by an orientation change): discard its effect first.
        restore_preview_data();
        clearfits(&g_preview_backup);
        g_preview_saved = FALSE;
        invalidate_stats_from_fit(&gfit);
    }
    memset(&g_preview_backup, 0, sizeof(fits));
    if (copyfits(&gfit, &g_preview_backup, CP_ALLOC | CP_COPYA | CP_FORMAT, -1))
        return -2;
    g_preview_saved = TRUE;
    g_preview_history_len = g_slist_length(gfit.history);
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_updateAsinhPreview(JNIEnv *, jclass,
        jfloat stretch, jfloat blackPoint, jboolean human, jint clipMode) {
    if (!g_preview_saved)
        return -1;
    restore_preview_data();
    int ret = command_asinh(&gfit, stretch, blackPoint, human ? TRUE : FALSE,
                            (clip_mode_t)clipMode);
    if (ret)
        return -3;
    invalidate_stats_from_fit(&gfit);
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_endPreview(JNIEnv *, jclass, jboolean keep) {
    if (!g_preview_saved)
        return 0;
    if (!keep) {
        restore_preview_data();
        invalidate_stats_from_fit(&gfit);
    }
    clearfits(&g_preview_backup);
    g_preview_saved = FALSE;
    return 0;
}

/* Restores the original pixels but keeps the backup alive, so a dialog can
 * switch its "Preview" checkbox off and back on without losing the session. */
JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_restorePreview(JNIEnv *, jclass) {
    if (!g_preview_saved)
        return -1;
    restore_preview_data();
    invalidate_stats_from_fit(&gfit);
    return 0;
}

/* Live MTF (Histogram Transformation) preview. */
JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_updateMtfPreview(JNIEnv *, jclass,
        jfloat shadows, jfloat midtones, jfloat highlights,
        jboolean red, jboolean green, jboolean blue) {
    if (!g_preview_saved)
        return -1;
    restore_preview_data();
    struct mtf_params params;
    params.shadows = shadows;
    params.midtones = midtones;
    params.highlights = highlights;
    params.do_red = red ? TRUE : FALSE;
    params.do_green = green ? TRUE : FALSE;
    params.do_blue = blue ? TRUE : FALSE;
    apply_linked_mtf_to_fits(&gfit, &gfit, params, TRUE);
    invalidate_stats_from_fit(&gfit);
    return 0;
}

/* Live Generalised Hyperbolic Stretch preview. stretchType follows ght.h:
 * 0 normal, 1 inverse, 2 modified asinh, 3 inverse modified asinh, 4 linear.
 * colourModel: 0 independent, 1 human luminance, 2 even luminance, 3 saturation. */
JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_updateGhtPreview(JNIEnv *, jclass,
        jfloat B, jfloat D, jfloat LP, jfloat SP, jfloat HP, jfloat BP,
        jint stretchType, jint colourModel, jint clipMode,
        jboolean red, jboolean green, jboolean blue) {
    if (!g_preview_saved)
        return -1;
    restore_preview_data();
    struct ght_params params;
    memset(&params, 0, sizeof(params));
    params.B = B;
    params.D = D;
    params.LP = LP;
    params.SP = SP;
    params.HP = HP;
    params.BP = BP;
    params.stretchtype = stretchType;
    params.payne_colourstretchmodel = colourModel;
    params.clip_mode = (clip_mode_t)clipMode;
    params.do_red = red ? TRUE : FALSE;
    params.do_green = green ? TRUE : FALSE;
    params.do_blue = blue ? TRUE : FALSE;
    if (colourModel == COL_SAT)
        apply_sat_ght_to_fits(&gfit, &params, TRUE);
    else
        apply_linked_ght_to_fits(&gfit, &gfit, &params, TRUE);
    invalidate_stats_from_fit(&gfit);
    return 0;
}

/* Builds the GList<point*> expected by apply_curve(). */
static GList *curve_points_from_arrays(JNIEnv *env, jdoubleArray xs, jdoubleArray ys) {
    jsize n = env->GetArrayLength(xs);
    if (n < 2 || n > MAX_POINTS || env->GetArrayLength(ys) != n)
        return nullptr;
    std::vector<double> xv((size_t)n), yv((size_t)n);
    env->GetDoubleArrayRegion(xs, 0, n, xv.data());
    env->GetDoubleArrayRegion(ys, 0, n, yv.data());
    GList *points = nullptr;
    for (jsize i = 0; i < n; i++) {
        point *p = g_new(point, 1);
        p->x = xv[(size_t)i];
        p->y = yv[(size_t)i];
        points = g_list_append(points, p);
    }
    return points;
}

static int apply_curve_arrays(JNIEnv *env, jdoubleArray xs, jdoubleArray ys,
        jint algorithm, jboolean red, jboolean green, jboolean blue) {
    GList *points = curve_points_from_arrays(env, xs, ys);
    if (!points)
        return -2;
    struct curve_params params;
    params.points = points;
    params.algorithm = (enum curve_algorithm)algorithm;
    params.do_channel[0] = red ? TRUE : FALSE;
    params.do_channel[1] = green ? TRUE : FALSE;
    params.do_channel[2] = blue ? TRUE : FALSE;
    apply_curve(&gfit, &gfit, params, TRUE);
    g_list_free_full(points, g_free);
    invalidate_stats_from_fit(&gfit);
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_updateCurvePreview(JNIEnv *env, jclass,
        jdoubleArray xs, jdoubleArray ys, jint algorithm,
        jboolean red, jboolean green, jboolean blue) {
    if (!g_preview_saved)
        return -1;
    restore_preview_data();
    return apply_curve_arrays(env, xs, ys, algorithm, red, green, blue);
}

/* Commits a curve transformation on the already-restored image, recording an
 * undo state first like the desktop Apply button. */
JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_applyCurve(JNIEnv *env, jclass,
        jdoubleArray xs, jdoubleArray ys, jint algorithm,
        jboolean red, jboolean green, jboolean blue) {
    if (!g_initialized || gfit.rx < 1)
        return -1;
    undo_save_state(&gfit, "Curves transformation");
    int ret = apply_curve_arrays(env, xs, ys, algorithm, red, green, blue);
    if (ret == 0) {
        gfit.history = g_slist_append(gfit.history, strdup("Curves transformation"));
    }
    return ret;
}

/* Undo / redo through the engine history. Siril has no "undo" command line
 * keyword, so the toolbar buttons call this directly. */
static int undo_redo_image(int dir) {
    if (!g_initialized || gfit.rx < 1)
        return -1;
    if (undo_display_data(dir) != 0)
        return -2;
    invalidate_stats_from_fit(&gfit);
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_undoImage(JNIEnv *, jclass) {
    return undo_redo_image(UNDO);
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_redoImage(JNIEnv *, jclass) {
    return undo_redo_image(REDO);
}

/* Generic live preview for dialogs whose effect is a plain Siril command
 * (saturation, green noise removal, CLAHE, unpurple, ...). The backup is
 * restored before every call so the effect never compounds. */
JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_updatePreviewCommand(JNIEnv *env, jclass, jstring cmd) {
    if (!g_preview_saved)
        return -1;
    restore_preview_data();
    std::string line = jstr(env, cmd);
    processcommand(line.c_str(), TRUE);
    invalidate_stats_from_fit(&gfit);
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_generateBackgroundSamples(JNIEnv *, jclass, jint samples, jdouble tolerance) {
    return generate_background_samples(samples, tolerance);
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_getBackgroundSampleCount(JNIEnv *, jclass) {
    if (!com.grad_samples)
        return 0;
    return (jint)g_slist_length(com.grad_samples);
}

JNIEXPORT jintArray JNICALL
Java_org_siril_android_NativeBridge_getBackgroundSamples(JNIEnv *env, jclass) {
    if (!com.grad_samples)
        return nullptr;
    int n = (int)g_slist_length(com.grad_samples);
    jintArray arr = env->NewIntArray((jsize)(n * 2));
    if (!arr)
        return nullptr;
    jint *buf = env->GetIntArrayElements(arr, nullptr);
    int i = 0;
    for (GSList *l = com.grad_samples; l; l = l->next) {
        background_sample *s = (background_sample *)l->data;
        buf[i * 2] = (jint)s->position.x;
        buf[i * 2 + 1] = (jint)s->position.y;
        i++;
    }
    env->ReleaseIntArrayElements(arr, buf, 0);
    return arr;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_addBackgroundSample(JNIEnv *, jclass, jint x, jint y) {
    if (!single_image_is_loaded())
        return -1;
    point pt = { (double)x, (double)y };
    GSList *new_list = add_background_sample(com.grad_samples, &gfit, pt);
    if (new_list == com.grad_samples && com.grad_samples != nullptr) {
        // no change (sample already present) — still accept
    }
    com.grad_samples = new_list;
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_removeBackgroundSample(JNIEnv *, jclass, jint x, jint y) {
    if (!com.grad_samples)
        return -1;
    point pt = { (double)x, (double)y };
    GSList *new_list = remove_background_sample(com.grad_samples, &gfit, pt);
    com.grad_samples = new_list;
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_recomposeStars(JNIEnv *env, jclass, jstring path) {
    if (!single_image_is_loaded()) return -1;
    const char *p = env->GetStringUTFChars(path, nullptr);
    if (!p) return -1;
    fits star = { 0 };
    int ret = readfits(p, &star, NULL, gfit.type == DATA_FLOAT);
    env->ReleaseStringUTFChars(path, p);
    if (ret) {
        siril_log_message(_("Star recomposition: cannot read the star image.\n"));
        return -2;
    }
    if (star.rx != gfit.rx || star.ry != gfit.ry || star.naxes[2] != gfit.naxes[2]) {
        siril_log_message(_("Star recomposition: images must have the same size and layers.\n"));
        clearfits(&star);
        return -3;
    }
    const size_t n = (size_t)gfit.rx * gfit.ry * (gfit.naxes[2] > 1 ? 3 : 1);
    if (gfit.type == DATA_USHORT && star.type == DATA_USHORT) {
        for (size_t i = 0; i < n; i++) {
            double bg = gfit.data[i] / 65535.0;
            double st = star.data[i] / 65535.0;
            gfit.data[i] = (WORD)( (bg + st - bg * st) * 65535.0 + 0.5 );
        }
    } else if (gfit.type == DATA_FLOAT && star.type == DATA_FLOAT) {
        for (size_t i = 0; i < n; i++) {
            float bg = gfit.fdata[i], st = star.fdata[i];
            gfit.fdata[i] = bg + st - bg * st;
        }
    } else {
        siril_log_message(_("Star recomposition: unsupported image format combination.\n"));
        clearfits(&star);
        return -4;
    }
    clearfits(&star);
    invalidate_stats_from_fit(&gfit);
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_desaturateStars(JNIEnv *, jclass) {
    if (!single_image_is_loaded())
        return -1;
    fix_saturated_stars(nullptr);
    invalidate_stats_from_fit(&gfit);
    return 0;
}

JNIEXPORT jint JNICALL
Java_org_siril_android_NativeBridge_clearBackgroundSamples(JNIEnv *, jclass) {
    sample_mutex_lock();
    free_background_sample_list(com.grad_samples);
    com.grad_samples = nullptr;
    sample_mutex_unlock();
    return 0;
}

} // extern "C"
