package org.siril.android

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.core.view.ViewCompat
import androidx.compose.ui.Modifier
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import org.siril.android.ui.SirilMainScreen
import java.io.File
import java.io.FileOutputStream
import java.util.zip.ZipInputStream

/** Tracks the soft keyboard so docked panels can give it room. */
object ImeState {
    var visible by mutableStateOf(false)
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        copyAssets()
        enterImmersiveMode()
        ViewCompat.setOnApplyWindowInsetsListener(window.decorView) { v, insets ->
            ImeState.visible = insets.isVisible(WindowInsetsCompat.Type.ime())
            ViewCompat.onApplyWindowInsets(v, insets)
        }

        // Test hooks: adb shell am start ... --es cmd "version"
        val startCmd = if (savedInstanceState == null) intent?.getStringExtra("cmd") else null
        val startScript = if (savedInstanceState == null) intent?.getStringExtra("script") else null

        setContent {
            MaterialTheme(colorScheme = SirilDarkColors) {
                Surface(Modifier.fillMaxSize()) {
                    val scope = rememberCoroutineScope()
                    val controller = remember { SirilController(applicationContext, scope) }
                    SirilMainScreen(controller, startCmd, startScript)
                }
            }
        }
    }

    /**
     * Full-screen desktop-like workspace: the status bar and the navigation
     * bar / gesture hint are hidden. A swipe from an edge reveals them
     * transiently, matching how a maximised Siril window uses the whole screen.
     */
    private fun enterImmersiveMode() {
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val controller = WindowInsetsControllerCompat(window, window.decorView)
        controller.hide(WindowInsetsCompat.Type.systemBars())
        controller.systemBarsBehavior =
            WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        // Rotating or returning from a dialog can restore the bars; hide again.
        if (hasFocus) {
            val controller = WindowInsetsControllerCompat(window, window.decorView)
            controller.hide(WindowInsetsCompat.Type.systemBars())
        }
    }

    /** Copies an asset directory tree to [dest]. */    private fun copyAssetTree(assetDir: String, dest: File) {
        val children = assets.list(assetDir) ?: return
        if (children.isEmpty()) {
            // It's a file, not a directory.
            dest.parentFile?.mkdirs()
            if (dest.exists() || dest.isFile) dest.delete()
            assets.open(assetDir).use { input ->
                dest.outputStream().use { output -> input.copyTo(output) }
            }
            return
        }
        dest.mkdirs()
        for (child in children) {
            copyAssetTree("$assetDir/$child", File(dest, child))
        }
    }

    /** AAPT2 drops asset directories whose names start with '_' (numpy's
     *  _core, _utils, ...), so site-packages is shipped as a ZIP and expanded
     *  at runtime instead. */
    private fun unzipAsset(assetName: String, dest: File) {
        dest.mkdirs()
        assets.open(assetName).use { raw ->
            ZipInputStream(raw).use { zip ->
                var entry = zip.nextEntry
                while (entry != null) {
                    val target = File(dest, entry.name)
                    if (entry.isDirectory) {
                        target.mkdirs()
                    } else {
                        target.parentFile?.mkdirs()
                        if (target.exists()) target.delete()
                        FileOutputStream(target).use { out -> zip.copyTo(out) }
                    }
                    zip.closeEntry()
                    entry = zip.nextEntry
                }
            }
        }
    }

    /** First 8 hex digits of SHA-1, matching tools/fetch_deps.py's naming for
     *  extension modules whose basename is used by two subpackages. */
    private fun sha1Hex(text: String): String {
        val digest = java.security.MessageDigest.getInstance("SHA-1")
            .digest(text.toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it.toInt() and 0xFF) }
    }

    private fun copyAssets() {
        val marker = File(filesDir, ".assets_v2")
        if (!marker.exists()) {
            copyAssetTree("siril-data", filesDir)
            copyAssetTree("siril-scripts", File(filesDir, "scripts"))
            marker.createNewFile()
        }
        // Python assets are unpacked once. Extension symlinks, however, must
        // be rebuilt whenever an app update changes nativeLibraryDir, or the
        // interpreter sees dangling links and cannot import _posixsubprocess.
        val pyMarker = File(filesDir, ".python_v40")
        if (!pyMarker.exists()) {
            val root = File(filesDir, "python")
            root.deleteRecursively()
            File(filesDir, ".python_v1").delete()
            unzipAsset("python-stdlib.zip", File(root, "lib/python3.14"))
            copyAssetTree("python-sirilpy", File(root, "lib/python3.14/site-packages/sirilpy"))
            unzipAsset("python-site.zip", File(root, "lib/python3.14/site-packages"))
            // PyQt6 compatibility shim: lets unmodified Qt scripts render in
            // our own Compose GUI instead of a real Qt desktop window.
            copyAssetTree("pyqt6-shim", File(root, "lib/python3.14/site-packages"))
            // pip is shipped zipped: AAPT2 drops '_'-prefixed dirs such as
            // pip/_internal, which would leave a broken pip.
            unzipAsset("python-pip.zip", File(root, "lib/python3.14/site-packages"))
            File(filesDir, "shm").mkdirs()
            pyMarker.createNewFile()
        }
        // Pure-python packages used by community scripts (tifffile, pytz,
        // platformdirs, ...) are pre-seeded into the user site directory,
        // which survives asset refreshes. This avoids a network install on
        // first run and keeps scripts working offline.
        val extraMarker = File(filesDir, ".python_extra_v2")
        if (!extraMarker.exists()) {
            unzipAsset("python-extra.zip", File(filesDir, "python-user"))
            extraMarker.createNewFile()
        }
        val nativeDir = applicationInfo.nativeLibraryDir
        // Rebuild on every launch: nativeLibraryDir changes on each install
        // and stale symlinks silently break numpy/subprocess imports.
        val root = File(filesDir, "python")
        val sitePkgs = File(root, "lib/python3.14/site-packages")
        val modules = sitePkgs.walkTopDown()
            // A stale symlink is not a "file" (its target is gone), so match
            // on the name alone or it would never be replaced.
            .filter { !it.isDirectory && it.name.endsWith(".so") }
            .toList()
        val nameCounts = modules.groupingBy { it.name }.eachCount()
        modules.forEach { f ->
            // jniLibs is flat, so a basename used by two subpackages (scipy's
            // optimize/_zeros and optimize/cython_optimize/_zeros) carries a
            // hash of its path; tools/fetch_deps.py writes the same name.
            val name = if ((nameCounts[f.name] ?: 0) > 1) {
                "libpy_" + sha1Hex(
                    f.relativeTo(sitePkgs).invariantSeparatorsPath
                ).take(8) + "__" + f.name
            } else {
                "libpy_${f.name}"
            }
            f.delete()
            try {
                android.system.Os.symlink("$nativeDir/$name", f.absolutePath)
            } catch (_: Exception) {
            }
        }
        val dyn = File(root, "lib/python3.14/lib-dynload")
        dyn.mkdirs()
        dyn.listFiles()?.forEach { it.delete() }
        // Every libpy_* is linked into lib-dynload because that directory is
        // where CPython looks for stdlib extensions; site-packages modules that
        // were hashed (libpy_<sha1>__name.so) are skipped, they are linked in
        // place next to their .py file.
        val hashed = Regex("^libpy_[0-9a-f]{8}__")
        File(nativeDir).listFiles { f -> f.name.startsWith("libpy_") && f.name.endsWith(".so") }
            ?.filter { !hashed.containsMatchIn(it.name) }
            ?.forEach { f ->
                val link = File(dyn, f.name.removePrefix("libpy_"))
                try {
                    android.system.Os.symlink(f.absolutePath, link.absolutePath)
                } catch (_: Exception) {
                }
            }

        // Termux extension modules link against versioned SONAMEs while our
        // native libraries are unversioned.
        val pyLibs = File(filesDir, "pylibs")
        pyLibs.mkdirs()
        mapOf(
            "libz.so.1" to "libz_soname.so",
            "libbz2.so.1.0" to "libbz2.so",
            "libcrypto.so.3" to "libcrypto.so",
            "libexpat.so.1" to "libexpat.so",
            "liblzma.so.5" to "liblzma.so",
            "libssl.so.3" to "libssl.so",
            "libzstd.so.1" to "libzstd.so",
            "libncursesw.so.6" to "libncursesw.so",
            "libreadline.so.8" to "libreadline_soname.so"
        ).forEach { (alias, real) ->
            val link = File(pyLibs, alias)
            link.delete()
            try {
                android.system.Os.symlink("$nativeDir/$real", link.absolutePath)
            } catch (_: Exception) {
            }
        }
    }
}

/** Approximates Adwaita dark, the theme Siril uses by default on Linux. */
val SirilDarkColors = darkColorScheme(
    primary = androidx.compose.ui.graphics.Color(0xFF3584E4),
    secondary = androidx.compose.ui.graphics.Color(0xFF62A0EA),
    background = androidx.compose.ui.graphics.Color(0xFF1E1E1E),
    surface = androidx.compose.ui.graphics.Color(0xFF242424),
    surfaceVariant = androidx.compose.ui.graphics.Color(0xFF2E2E2E),
    onBackground = androidx.compose.ui.graphics.Color(0xFFF6F6F6),
    onSurface = androidx.compose.ui.graphics.Color(0xFFF6F6F6),
    onSurfaceVariant = androidx.compose.ui.graphics.Color(0xFFC0C0C0)
)
