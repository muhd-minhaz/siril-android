package org.siril.android.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateCentroid
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Redo
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Code
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.ViewSidebar
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.runtime.setValue
import org.siril.android.NativeBridge
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.siril.android.SirilController
import java.io.File

private val imageTabs = listOf("Red", "Green", "Blue", "RGB")
private val viewModeLabels = listOf(
    "Linear", "Log", "Sqrt", "Squared", "Asinh", "AutoStretch (STF)", "HistEq"
)

/** Panels that show a full histogram of their own; the mini preview overlay
 *  is hidden while one of them is open. */
private val stretchPanels = setOf(
    "win.asinh-processing", "win.histo-processing",
    "win.payne-processing", "win.curves-processing"
)

/** Builds one Siril menu page per script folder, so scripts downloaded from
 *  the repository stay grouped by developer exactly like the desktop menu. */
private fun buildScriptPages(
    kind: String,
    files: List<File>,
    base: File
): Map<String, List<SirilMenuItem>> {
    val rel = files.map { it.relativeTo(base).path.replace(File.separatorChar, '/') }
    val folders = mutableSetOf<String>()
    rel.forEach { p ->
        val parts = p.split('/')
        for (i in 1 until parts.size) folders.add(parts.take(i).joinToString("/"))
    }
    folders.add("")
    fun pageId(f: String) = if (f.isEmpty()) kind else "$kind:$f"
    return folders.associate { folder ->
        val items = mutableListOf<SirilMenuItem>()
        if (folder.isEmpty()) {
            items += SirilMenuItem("Scripts", page = "main")
        } else {
            val parent = if (folder.contains('/')) folder.substringBeforeLast('/') else ""
            items += SirilMenuItem(
                label = if (parent.isEmpty()) "Scripts" else folder.substringAfterLast('/'),
                page = pageId(parent)
            )
        }
        val children = folders.filter { f ->
            f != folder && f.startsWith(folder) &&
                (if (folder.isEmpty()) !f.contains('/')
                else f.substring(folder.length + 1).let { it.isNotEmpty() && !it.contains('/') })
        }.sorted()
        items += children.map { SirilMenuItem(it.substringAfterLast('/'), page = pageId(it)) }
        items += rel.filter { p -> p.substringBeforeLast('/', "") == folder }.map { p ->
            val f = File(base, p)
            SirilMenuItem(
                label = f.nameWithoutExtension,
                action = (if (kind == "py") "python:" else "script:") + f.absolutePath
            )
        }
        pageId(folder) to items
    }
}

/** Dialogs that operate on the loaded image and therefore need one. */
private val postImageActions = setOf(
    "win.asinh-processing", "win.histo-processing", "win.payne-processing",
    "win.curves-processing", "win.pixel-math", "win.saturation-processing",
    "win.remove-green-processing", "win.background-extr-processing",
    "win.clahe-processing", "win.fix-banding-processing",
    "win.unpurple-processing", "win.resample-processing",
    "win.binning-processing", "win.rotation-processing",
    "win.rgradient-processing", "win.denoise-processing",
    "win.epf-processing", "win.deconvolution-processing",
    "win.medianfilter-processing", "win.split-channel-processing",
    "win.ccm-processing", "win.fft-processing", "win.split-cfa-processing",
    "win.evaluate-noise", "win.show-tilt", "win.show-disto", "win.dyn-psf",
    "win.ccd-inspector", "win.icc-tool", "win.wavelets-processing",
    "win.split-wavelets-processing", "win.cut-profile"
)

/**
 * Siril's main window rebuilt in Compose.
 *
 * Landscape matches the desktop layout from siril.ui: image notebook on the
 * left, the control-centre notebook (Conversion … Console plus the command
 * entry) docked on the right, then the sequence bar and display toolbar.
 * Portrait splits the same area in two: the image notebook on top and, below
 * it, the right-hand pane (control centre or docked processing dialog) with
 * the sequence bar and display toolbar. The header is identical in both.
 */
@Composable
fun SirilMainScreen(
    controller: SirilController,
    startCmd: String?,
    startScript: String?
) {
    val context = LocalContext.current
    val configuration = LocalConfiguration.current
    val isLandscape = configuration.orientation == Configuration.ORIENTATION_LANDSCAPE

    val menus = remember { SirilMenus.load(context) }
    var scriptsVersion by remember { mutableIntStateOf(0) }
    val scripts = remember(scriptsVersion) { scriptFiles(controller) }
    val onScriptsChanged: () -> Unit = { scriptsVersion++ }

    var panelOpen by remember { mutableStateOf(true) }
    var rightTab by remember { mutableIntStateOf(6) } // open on Console, like the desktop
    var imageTab by remember { mutableIntStateOf(3) }
    var aboutOpen by remember { mutableStateOf(false) }
    var focusScriptsInPrefs by remember { mutableStateOf(false) }
    var showLayerTabs by remember {
        mutableStateOf(context.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
            .getBoolean("show_layer_tabs", false))
    }
    var showMiniHistogram by remember {
        mutableStateOf(context.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
            .getBoolean("show_mini_histogram", false))
    }
    var statisticsOpen by remember { mutableStateOf(false) }
    var fitsHeaderOpen by remember { mutableStateOf(false) }
    var imageInfoOpen by remember { mutableStateOf(false) }
    var postDialog by remember { mutableStateOf<String?>(null) }
    // The full histogram in a stretch panel replaces the mini overlay.
    val miniHistogramVisible = showMiniHistogram && postDialog !in stretchPanels
    var pendingDialog by remember { mutableStateOf<String?>(null) }
    var minValue by remember { mutableFloatStateOf(0f) }
    var maxValue by remember { mutableFloatStateOf(65535f) }
    var displayMode by remember { mutableIntStateOf(0) }
    var viewMode by remember { mutableIntStateOf(0) } // Siril display_mode for the preview
    var zoom by remember { mutableFloatStateOf(1f) }
    var pan by remember { mutableStateOf(androidx.compose.ui.geometry.Offset.Zero) }
    val scope = rememberCoroutineScope()
    // Share of the portrait area given to the image; the right pane gets the
    // rest. Dragged with the divider between the two halves.
    var splitFraction by remember { mutableFloatStateOf(0.42f) }
    // panelSplit is the *image*'s share of the portrait split, so typing in the
    // script browser has to shrink the image, not the docked pane: with the old
    // 0.88 the pane kept 12% of the height and the search field plus results
    // disappeared under the keyboard. The image is hidden entirely while
    // filtering scripts - a strip of preview is useless and its zoom controls
    // end up clipped.
    val keyboardInScriptBrowser = postDialog == "app.preferences" &&
        focusScriptsInPrefs && org.siril.android.ImeState.visible
    // The image gets a negligible share (weight 0 is rejected by Compose).
    val panelSplit = if (keyboardInScriptBrowser) 0.001f else splitFraction
    // Hiding the app bar and the display tools only pays off where the IME
    // really starves the layout: always in landscape (the keyboard takes over
    // half the window), or over the script browser in portrait.
    val imeSqueezed = org.siril.android.ImeState.visible &&
        (isLandscape || keyboardInScriptBrowser)
    var areaHeightPx by remember { mutableIntStateOf(0) }
    // Background extraction sample points (image coords) shown as boxes.
    var backgroundSamples by remember { mutableStateOf(emptyList<Pair<Int, Int>>()) }
    var backgroundCommand by remember { mutableStateOf("") }
    var backgroundSamplesPerLine by remember { mutableIntStateOf(20) }
    var backgroundComputed by remember { mutableStateOf(false) }
    var backgroundEraseMode by remember { mutableStateOf(false) }
    var cropRect by remember { mutableStateOf<IntArray?>(null) }
    var psfRoi by remember { mutableStateOf<IntArray?>(null) }
    var cwdPath by remember { mutableStateOf(controller.filesDir.absolutePath) }
    var processingMinimized by remember { mutableStateOf(false) }

    val openLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments()
    ) { uris -> controller.importUris(uris) }

    // SAF tree picker for "Change Working Directory". Android does not hand
    // out raw paths, but external-storage tree URIs encode them as
    // "primary:Download" (or "raw:/storage/..."), which we can map back.
    // The engine needs a real filesystem path, and a path under /storage is
    // only readable with All-files access (or, on Android 10, the legacy
    // storage permission), so ask for it before running `cd` and apply the
    // pending directory once the user returns.
    var pendingCwdPath by remember { mutableStateOf<String?>(null) }

    fun commitCwd(path: String) {
        val dir = File(path)
        if (!dir.isDirectory) {
            controller.appendLog("ERROR: working directory not found: $path")
            return
        }
        if (Build.VERSION.SDK_INT >= 30 && path.startsWith("/storage/") &&
            !Environment.isExternalStorageManager()) {
            controller.appendLog(
                "ERROR: no access to $path - grant All files access first"
            )
            return
        }
        if (!dir.canRead()) {
            controller.appendLog("ERROR: working directory is not readable: $path")
            return
        }
        cwdPath = path
        controller.appendLog("Working directory: $path")
        controller.run("cd \"$path\"", false)
    }

    val storageLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) {
        val path = pendingCwdPath
        pendingCwdPath = null
        if (path != null) commitCwd(path)
    }

    val legacyStorageLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        val path = pendingCwdPath
        pendingCwdPath = null
        if (granted && path != null) commitCwd(path)
        else if (path != null) controller.appendLog(
            "ERROR: storage permission denied - cannot use $path"
        )
    }

    fun requestCwd(path: String) {
        val external = path.startsWith("/storage/")
        if (external && Build.VERSION.SDK_INT >= 30 &&
            !Environment.isExternalStorageManager()) {
            pendingCwdPath = path
            val intent = Intent(
                Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                Uri.parse("package:${context.packageName}")
            )
            try {
                storageLauncher.launch(intent)
            } catch (_: Exception) {
                storageLauncher.launch(
                    Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)
                )
            }
            return
        }
        if (external && Build.VERSION.SDK_INT < 30 &&
            context.checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) !=
            PackageManager.PERMISSION_GRANTED) {
            pendingCwdPath = path
            legacyStorageLauncher.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
            return
        }
        commitCwd(path)
    }

    val cwdLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            val path = treeUriToPath(uri)
            if (path != null) requestCwd(path)
            else controller.appendLog("ERROR: could not resolve the selected directory")
        }
    }

    val scriptMenu = remember(scripts) {
        val ssf = scripts.filter { !it.name.endsWith(".py", true) }
        val py = scripts.filter { it.name.endsWith(".py", true) }
        SirilMenu(
            id = "scripts",
            label = "Scripts",
            pages = mapOf(
                "main" to listOf(
                    SirilMenuItem("Script Manager…", action = "scripts-manager"),
                    SirilMenuItem("Get Scripts…", action = "get-scripts"),
                    SirilMenuItem("", separator = true),
                    SirilMenuItem("Siril Scripts (${ssf.size})", page = "ssf"),
                    SirilMenuItem("Python Scripts (${py.size})", page = "py")
                ),
            ) + buildScriptPages("ssf", ssf, controller.filesDir.resolve("scripts")) +
                buildScriptPages("py", py, controller.filesDir.resolve("scripts")),
            order = listOf("main")
        )
    }

    val fileMenu = remember(menus, cwdPath) {
        SirilMenu(
            id = "file",
            label = "File",
            pages = mapOf(
                "main" to listOf(
                    SirilMenuItem("Open…", action = "file.open"),
                    SirilMenuItem("Recent files", page = "recent"),
                    SirilMenuItem("", separator = true),
                    SirilMenuItem("Save", action = "file.save"),
                    SirilMenuItem("Save As…", action = "win.save-as"),
                    SirilMenuItem("Snapshot", action = "win.snapshot"),
                    SirilMenuItem("Export Sequence…", action = "win.sequence-export"),
                    SirilMenuItem("", separator = true),
                    SirilMenuItem("Change Working Directory…", action = "win.cwd"),
                    SirilMenuItem("CWD: ${cwdPath.takeLast(40)}", header = true),
                    SirilMenuItem("Live Stacking…", action = "win.livestacking")
                ),
                "recent" to (menus["recent_menu_button"]?.page("main") ?: emptyList())
            ),
            order = listOf("main", "recent")
        )
    }

    fun action(id: String) {
        if (postImageActions.contains(id) && controller.imageWidth <= 0) {
            controller.appendLog("ERROR: no image is loaded")
            return
        }
        when {
            id == "scripts-manager" -> postDialog = id
            id.startsWith("script:") -> controller.run(id.removePrefix("script:"), true)
            id.startsWith("python:") -> controller.runPython(id.removePrefix("python:"))
            id == "file.open" -> openLauncher.launch(arrayOf("*/*"))
            id == "file.save" -> controller.run("save out", false)
            id == "app.about" -> aboutOpen = true
            id == "win.statistics" -> statisticsOpen = true
            id == "win.fits-header" -> fitsHeaderOpen = true
            id == "win.image-information" -> imageInfoOpen = true
            id == "app.preferences" -> {
                focusScriptsInPrefs = false
                postDialog = "app.preferences"
            }
            id == "get-scripts" -> {
                focusScriptsInPrefs = true
                postDialog = "app.preferences"
            }
            id == "win.cwd" -> cwdLauncher.launch(null)
            id == "win.livestacking" -> postDialog = id
            id == "win.save-as" -> postDialog = "save-as"
            id == "win.snapshot" -> postDialog = "save-as"
            id == "win.sequence-export" -> postDialog = id
            id == "win.histo-processing" -> postDialog = id
            id == "win.payne-processing" -> postDialog = id
            id == "win.curves-processing" -> postDialog = id
            id == "win.pixel-math" -> postDialog = id
            id == "win.saturation-processing" -> postDialog = id
            id == "win.remove-green-processing" -> postDialog = id
            id == "win.background-extr-processing" -> postDialog = id
            id == "win.clahe-processing" -> postDialog = id
            id == "win.fix-banding-processing" -> postDialog = id
            id == "win.unpurple-processing" -> postDialog = id
            id == "win.resample-processing" -> postDialog = id
            id == "win.binning-processing" -> postDialog = id
            id == "win.rotation-processing" -> postDialog = id
            id == "win.rgradient-processing" -> postDialog = id
            id == "win.denoise-processing" -> postDialog = id
            id == "win.epf-processing" -> postDialog = id
            id == "win.deconvolution-processing" -> postDialog = id
            id == "win.medianfilter-processing" -> postDialog = id
            id == "win.split-channel-processing" -> postDialog = id
            id == "win.rgb-compositing-processing" -> postDialog = id
            id == "win.ccm-processing" -> postDialog = id
            id == "win.fft-processing" -> postDialog = id
            id == "win.split-cfa-processing" -> postDialog = id
            id == "win.merge-cfa-processing" -> postDialog = id
            id == "win.documentation" -> pendingDialog = "Siril Manual"
            id == "win.updates" -> pendingDialog = "Check For Updates"
            id == "win.shortcuts" -> pendingDialog = "Keyboard Shortcuts"
            id == "win.negative-processing" -> controller.run("neg", false)
            id == "win.rotation90-processing" -> controller.run("rotate 90", false)
            id == "win.rotation270-processing" -> controller.run("rotate 270", false)
            id == "win.mirrorx-processing" -> controller.run("mirrorx", false)
            id == "win.mirrory-processing" -> controller.run("mirrory", false)
            id == "win.asinh-processing" -> postDialog = id
            id in setOf(
                "win.cosmetic-processing", "win.pcc-processing", "win.color-calib-processing",
                "win.spcc-processing", "win.linearmatch-processing", "win.astrometry",
                "win.star-desaturate", "win.star-synthetic", "win.starnet-processing",
                "win.star-remix-processing",
                "win.evaluate-noise", "win.show-tilt", "win.show-disto", "win.dyn-psf",
                "win.ccd-inspector", "win.icc-tool", "win.wavelets-processing",
                "win.split-wavelets-processing", "win.livestacking",
                "win.cut-profile", "win.star-detection-settings",
                "win.photometry-controls", "win.geometry-tools"
            ) -> postDialog = id
            else -> pendingDialog = id
        }
    }

    // The layer tabs are ordered Red/Green/Blue/RGB; the native preview
    // renderer expects 0 = composite and 1..3 = individual channels.
    fun selectLayerTab(index: Int) {
        imageTab = index
        controller.setViewLayer(if (index == 3) 0 else index + 1)
    }

    LaunchedEffect(Unit) {
        controller.init(startCmd, startScript)
        controller.refreshSequences()
    }

    // Rotating adapts the window: both orientations dock the right pane, the
    // only difference is that portrait puts it under the image instead of
    // beside it.
    LaunchedEffect(isLandscape) {
        panelOpen = true
    }

    // Python script GUIs (PyQt6 shim) open either docked or in a full-screen
    // Activity, according to Preferences. The socket server calls this on its
    // own thread, so hop to the main thread before touching UI state.
    DisposableEffect(Unit) {
        QtGuiServer.onShow = { _ ->
            val separate = context.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
                .getBoolean("qt_gui_activity", false)
            // The pyscript command stays "running" while the script's event
            // loop is alive, so hide the blocking processing popup and show the
            // image the script loaded before opening its window.
            processingMinimized = true
            controller.refreshPreview()
            scope.launch {
                if (separate) context.startActivity(Intent(context, QtGuiActivity::class.java))
                else postDialog = "qt-gui"
            }
        }
        QtGuiServer.onClose = {
            scope.launch {
                postDialog = null
                QtGuiServer.close()
                // A Python script may have loaded/stacked the final image;
                // show it and pick up any new sequences it produced.
                controller.refreshPreview()
                controller.refreshSequences()
            }
        }
        onDispose {
            QtGuiServer.onShow = null
            QtGuiServer.onClose = null
        }
    }

    // While a docked Python GUI is open, its siril.iface.cmd() calls run
    // directly against the engine. Poll the cheap Python-command epoch so a
    // loaded/stacked result and newly created sequences appear in the app.
    LaunchedEffect(postDialog) {
        if (postDialog == "qt-gui") {
            var seen = NativeBridge.getEngineEpoch()
            while (true) {
                delay(350)
                val now = NativeBridge.getEngineEpoch()
                if (now != seen) {
                    seen = now
                    controller.refreshPreview()
                    controller.refreshSequences()
                }
            }
        }
    }

    Box(Modifier.fillMaxSize()) {
        Column(
            Modifier
                .fillMaxSize()
                .windowInsetsPadding(WindowInsets.displayCutout)
                // The window is edge-to-edge (decorFitsSystemWindows=false), so
                // the IME never resizes it: without this the bottom of the UI,
                // including docked dialogs and the command bar, stays behind the
                // keyboard.
                .imePadding()
        ) {
            // The soft keyboard takes up to two thirds of a landscape window.
            // While it is open the app bar is dead weight - the user is typing,
            // not picking menu items - so hide it and give the focused field and
            // its results the space.
            if (!imeSqueezed) {
                HeaderBar(
                    controller = controller,
                    menus = menus,
                    fileMenu = fileMenu,
                    scriptMenu = scriptMenu,
                    onAction = ::action,
                    onTogglePanels = { panelOpen = !panelOpen }
                )
                HorizontalDivider()
            }

        if (isLandscape) {
            // Desktop layout: the image gets the left half; the right half is
            // the control centre, or the active processing dialog, with the
            // sequence bar and display tools docked underneath it.
            Row(Modifier.weight(1f).fillMaxWidth()) {
                Column(Modifier.weight(1f).fillMaxHeight()) {
                    if (showLayerTabs) ImageTabs(controller, imageTab) { selectLayerTab(it) }
                    ImageCanvas(
                        controller = controller,
                        zoom = zoom,
                        pan = pan,
                        onZoom = { d -> zoom = (zoom * d).coerceIn(0.1f, 16f) },
                        onPanBy = { d -> pan += d },
                        onResetPan = { pan = androidx.compose.ui.geometry.Offset.Zero },
                        modifier = Modifier.weight(1f),
                        showMiniHistogram = miniHistogramVisible,
                        onTapImage = if (postDialog == "win.background-extr-processing") { { ix, iy ->
                            scope.launch {
                                if (backgroundEraseMode) {
                                    // The engine removes the closest sample to
                                    // the tapped image coordinate, so tiny boxes
                                    // no longer have to be hit exactly.
                                    controller.removeBackgroundSample(ix, iy)
                                } else {
                                    val existing = backgroundSamples.any { (sx, sy) ->
                                        kotlin.math.abs(sx - ix) <= 8 && kotlin.math.abs(sy - iy) <= 8
                                    }
                                    if (existing) controller.removeBackgroundSample(ix, iy)
                                    else controller.addBackgroundSample(ix, iy)
                                }
                                backgroundSamples = controller.getBackgroundSamples()
                                // Like Siril desktop, changing samples must not
                                // apply the correction: only "Compute Background"
                                // does. Running subsky on every tap shows a half-
                                // finished RBF model instead of the real image.
                                if (backgroundComputed) {
                                    backgroundComputed = false
                                    controller.restorePreview()
                                }
                            }
                        } } else null,
                        sampleBoxes = if (postDialog == "win.background-extr-processing") backgroundSamples else emptyList(),
                        cropRect = when (postDialog) {
                            "win.geometry-tools" -> cropRect
                            "win.dyn-psf" -> psfRoi
                            else -> null
                        },
                        onCropRectChange = {
                            if (postDialog == "win.dyn-psf") psfRoi = it else cropRect = it
                        },
                        guideColor = if (postDialog == "win.dyn-psf")
                            Color(0xFF00E5FF) else Color.White,
                    )
                }
                HorizontalDivider(Modifier.fillMaxHeight().width(1.dp))
                Column(Modifier.weight(1f).fillMaxHeight()) {
                    RightPane(
                        controller = controller,
                        dialog = postDialog,
                        panelOpen = panelOpen,
                        rightTab = rightTab,
                        onSelectTab = { rightTab = it },
                        onOpenFiles = { openLauncher.launch(arrayOf("*/*")) },
                        onClosePanel = { panelOpen = false },
                        onShowPanel = { panelOpen = true },
                        onCloseDialog = { postDialog = null; backgroundEraseMode = false },
                        onScriptsChanged = onScriptsChanged,
                        focusScripts = focusScriptsInPrefs,
                        showLayerTabs = showLayerTabs,
                        onShowLayerTabsChanged = { enabled ->
                            showLayerTabs = enabled
                            context.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
                                .edit().putBoolean("show_layer_tabs", enabled).apply()
                        },
                        showMiniHistogram = showMiniHistogram,
                        onShowMiniHistogramChanged = { enabled ->
                            showMiniHistogram = enabled
                            context.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
                                .edit().putBoolean("show_mini_histogram", enabled).apply()
                        },
                        onBackgroundCommandChanged = { backgroundCommand = it },
                        onBackgroundSamplesChanged = { backgroundSamples = it },
                        onBackgroundSamplesPerLineChanged = { backgroundSamplesPerLine = it },
                        backgroundComputed = backgroundComputed,
                        onBackgroundComputedChanged = { backgroundComputed = it },
                        backgroundEraseMode = backgroundEraseMode,
                        onBackgroundEraseModeChanged = { backgroundEraseMode = it },
                        cropRect = cropRect,
                        onCropRectChanged = { cropRect = it },
                        roi = psfRoi,
                        onRoiChanged = { psfRoi = it },
                        modifier = Modifier.weight(1f).fillMaxWidth()
                    )
                    // The keyboard eats most of the window: the display tools
                    // are not needed while typing and would squeeze the editor
                    // (log + command bar, or the script search results).
                    if (!imeSqueezed) {
                        DisplayDock(
                            controller = controller,
                            minValue = minValue,
                            maxValue = maxValue,
                            displayMode = displayMode,
                            viewMode = viewMode,
                            onViewMode = { mode ->
                                viewMode = mode
                                controller.appendLog("Display mode: ${viewModeLabels.getOrElse(mode) { "Linear" }}")
                                controller.setDisplayMode(mode)
                            },
                            onMin = { minValue = it },
                            onMax = { maxValue = it },
                            onMode = { displayMode = it },
                            onZoom = { zoom = (zoom * it).coerceIn(0.1f, 16f) },
                            onResetZoom = { zoom = 1f },
                            onOpenSequences = { rightTab = 1; panelOpen = true },
                            onAction = ::action
                        )
                    }
                }
            }
        } else {
            // Portrait: split the window in two. The image notebook keeps the
            // top part; the bottom part is the same right-hand column as in
            // landscape (control centre or processing dialog, sequence bar and
            // display tools). Drag the divider to change the split.
            Column(
                Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .onSizeChanged { areaHeightPx = it.height }
            ) {
                Column(Modifier.weight(panelSplit).fillMaxWidth()) {
                    if (showLayerTabs) ImageTabs(controller, imageTab) { selectLayerTab(it) }
                    ImageCanvas(
                        controller = controller,
                        zoom = zoom,
                        pan = pan,
                        onZoom = { d -> zoom = (zoom * d).coerceIn(0.1f, 16f) },
                        onPanBy = { d -> pan += d },
                        onResetPan = { pan = androidx.compose.ui.geometry.Offset.Zero },
                        modifier = Modifier.weight(1f),
                        showMiniHistogram = miniHistogramVisible,
                        onTapImage = if (postDialog == "win.background-extr-processing") { { ix, iy ->
                            scope.launch {
                                if (backgroundEraseMode) {
                                    // The engine removes the closest sample to
                                    // the tapped image coordinate, so tiny boxes
                                    // no longer have to be hit exactly.
                                    controller.removeBackgroundSample(ix, iy)
                                } else {
                                    val existing = backgroundSamples.any { (sx, sy) ->
                                        kotlin.math.abs(sx - ix) <= 8 && kotlin.math.abs(sy - iy) <= 8
                                    }
                                    if (existing) controller.removeBackgroundSample(ix, iy)
                                    else controller.addBackgroundSample(ix, iy)
                                }
                                backgroundSamples = controller.getBackgroundSamples()
                                // Like Siril desktop, changing samples must not
                                // apply the correction: only "Compute Background"
                                // does. Running subsky on every tap shows a half-
                                // finished RBF model instead of the real image.
                                if (backgroundComputed) {
                                    backgroundComputed = false
                                    controller.restorePreview()
                                }
                            }
                        } } else null,
                        sampleBoxes = if (postDialog == "win.background-extr-processing") backgroundSamples else emptyList(),
                        cropRect = when (postDialog) {
                            "win.geometry-tools" -> cropRect
                            "win.dyn-psf" -> psfRoi
                            else -> null
                        },
                        onCropRectChange = {
                            if (postDialog == "win.dyn-psf") psfRoi = it else cropRect = it
                        },
                        guideColor = if (postDialog == "win.dyn-psf")
                            Color(0xFF00E5FF) else Color.White,
                    )
                }
                SplitHandle { dy ->
                    if (areaHeightPx > 0) {
                        splitFraction = (splitFraction + dy / areaHeightPx)
                            .coerceIn(0.2f, 0.72f)
                    }
                }
                Column(Modifier.weight(1f - panelSplit).fillMaxWidth()) {
                    RightPane(
                        controller = controller,
                        dialog = postDialog,
                        panelOpen = panelOpen,
                        rightTab = rightTab,
                        onSelectTab = { rightTab = it },
                        onOpenFiles = { openLauncher.launch(arrayOf("*/*")) },
                        onClosePanel = { panelOpen = false },
                        onShowPanel = { panelOpen = true },
                        onCloseDialog = { postDialog = null; backgroundEraseMode = false },
                        onScriptsChanged = onScriptsChanged,
                        focusScripts = focusScriptsInPrefs,
                        showLayerTabs = showLayerTabs,
                        onShowLayerTabsChanged = { enabled ->
                            showLayerTabs = enabled
                            context.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
                                .edit().putBoolean("show_layer_tabs", enabled).apply()
                        },
                        showMiniHistogram = showMiniHistogram,
                        onShowMiniHistogramChanged = { enabled ->
                            showMiniHistogram = enabled
                            context.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
                                .edit().putBoolean("show_mini_histogram", enabled).apply()
                        },
                        onBackgroundCommandChanged = { backgroundCommand = it },
                        onBackgroundSamplesChanged = { backgroundSamples = it },
                        onBackgroundSamplesPerLineChanged = { backgroundSamplesPerLine = it },
                        backgroundComputed = backgroundComputed,
                        onBackgroundComputedChanged = { backgroundComputed = it },
                        backgroundEraseMode = backgroundEraseMode,
                        onBackgroundEraseModeChanged = { backgroundEraseMode = it },
                        cropRect = cropRect,
                        onCropRectChanged = { cropRect = it },
                        roi = psfRoi,
                        onRoiChanged = { psfRoi = it },
                        modifier = Modifier.weight(1f).fillMaxWidth()
                    )
                    // The keyboard eats most of the window: the display tools
                    // are not needed while typing and would squeeze the editor
                    // (log + command bar, or the script search results).
                    if (!imeSqueezed) {
                        DisplayDock(
                            controller = controller,
                            minValue = minValue,
                            maxValue = maxValue,
                            displayMode = displayMode,
                            viewMode = viewMode,
                            onViewMode = { mode ->
                                viewMode = mode
                                controller.appendLog("Display mode: ${viewModeLabels.getOrElse(mode) { "Linear" }}")
                                controller.setDisplayMode(mode)
                            },
                            onMin = { minValue = it },
                            onMax = { maxValue = it },
                            onMode = { displayMode = it },
                            onZoom = { zoom = (zoom * it).coerceIn(0.1f, 16f) },
                            onResetZoom = { zoom = 1f },
                            onOpenSequences = { rightTab = 1; panelOpen = true },
                            onAction = ::action
                        )
                    }
                }
            }
        }
    }
        // Processing popup overlay
        if (controller.busy && !processingMinimized) {
            ProcessingPopup(
                command = controller.currentCommand,
                logs = controller.logsSnapshot(),
                onMinimize = { processingMinimized = true },
                onCancel = { controller.cancel(); processingMinimized = false }
            )
        }
    }

    if (aboutOpen) {
        AboutSirilDialog(controller) { aboutOpen = false }
    }
    if (statisticsOpen) {
        StatisticsDialog(controller) { statisticsOpen = false }
    }
    if (fitsHeaderOpen) {
        FitsHeaderDialog(controller) { fitsHeaderOpen = false }
    }
    if (imageInfoOpen) {
        ImageInformationDialog(controller) { imageInfoOpen = false }
    }
    pendingDialog?.let { name ->
        NotPortedDialog(name) { pendingDialog = null }
    }
}

/**
 * The right-hand pane of the desktop window: the control centre, or the active
 * processing dialog docked in its place. Used beside the image in landscape
 * and under it in portrait.
 */
@Composable
private fun RightPane(
    controller: SirilController,
    dialog: String?,
    panelOpen: Boolean,
    rightTab: Int,
    onSelectTab: (Int) -> Unit,
    onOpenFiles: () -> Unit,
    onClosePanel: () -> Unit,
    onShowPanel: () -> Unit,
    onCloseDialog: () -> Unit,
    onScriptsChanged: () -> Unit = {},
    focusScripts: Boolean = false,
    showLayerTabs: Boolean = false,
    onShowLayerTabsChanged: (Boolean) -> Unit = {},
    showMiniHistogram: Boolean = false,
    onShowMiniHistogramChanged: (Boolean) -> Unit = {},
    onBackgroundCommandChanged: (String) -> Unit = {},
    onBackgroundSamplesChanged: (List<Pair<Int, Int>>) -> Unit = {},
    onBackgroundSamplesPerLineChanged: (Int) -> Unit = {},
    backgroundComputed: Boolean = false,
    onBackgroundComputedChanged: (Boolean) -> Unit = {},
    backgroundEraseMode: Boolean = false,
    onBackgroundEraseModeChanged: (Boolean) -> Unit = {},
    cropRect: IntArray? = null,
    onCropRectChanged: ((IntArray?) -> Unit)? = null,
    roi: IntArray? = null,
    onRoiChanged: ((IntArray?) -> Unit)? = null,
    modifier: Modifier = Modifier
) {
    Box(modifier) {
        when {
            dialog == "qt-gui" -> CompositionLocalProvider(
                LocalDockedDialog provides true
            ) {
                QtGuiScreen(onClose = {
                    QtGuiServer.close()
                    controller.refreshPreview()
                    controller.refreshSequences()
                    onCloseDialog()
                })
            }
            dialog == "app.preferences" -> CompositionLocalProvider(
                LocalDockedDialog provides true
            ) {
                PreferencesDialog(
                    controller = controller,
                    showLayerTabs = showLayerTabs,
                    onShowLayerTabsChanged = onShowLayerTabsChanged,
                    showMiniHistogram = showMiniHistogram,
                    onShowMiniHistogramChanged = onShowMiniHistogramChanged,
                    focusScripts = focusScripts,
                    onScriptsChanged = onScriptsChanged,
                    onClose = onCloseDialog
                )
            }
            dialog != null -> CompositionLocalProvider(
                LocalDockedDialog provides true
            ) {
                PostProcessingDialogHost(dialog, controller, onCloseDialog, onBackgroundCommandChanged, onBackgroundSamplesChanged, onBackgroundSamplesPerLineChanged, backgroundComputed, onBackgroundComputedChanged, backgroundEraseMode, onBackgroundEraseModeChanged, cropRect, onCropRectChanged, roi, onRoiChanged, onScriptsChanged)
            }
            panelOpen -> SirilControlCenter(
                controller = controller,
                selectedTab = rightTab,
                onSelectTab = onSelectTab,
                onOpen = onOpenFiles,
                onClose = onClosePanel,
                modifier = Modifier.fillMaxSize()
            )
            else -> Box(
                Modifier.fillMaxSize()
                    .clickable { onShowPanel() },
                contentAlignment = Alignment.Center
            ) { Text("Panels hidden — tap to reopen", fontSize = 11.sp) }
        }
    }
}

/** Sequence bar and display/tool strip docked under the right pane. */
@Composable
private fun DisplayDock(
    controller: SirilController,
    minValue: Float,
    maxValue: Float,
    displayMode: Int,
    viewMode: Int,
    onViewMode: (Int) -> Unit,
    onMin: (Float) -> Unit,
    onMax: (Float) -> Unit,
    onMode: (Int) -> Unit,
    onZoom: (Float) -> Unit,
    onResetZoom: () -> Unit,
    onOpenSequences: () -> Unit,
    onAction: (String) -> Unit
) {
    HorizontalDivider()
    BottomToolbar(
        controller = controller,
        minValue = minValue,
        maxValue = maxValue,
        displayMode = displayMode,
        viewMode = viewMode,
        onViewMode = onViewMode,
        onMin = onMin,
        onMax = onMax,
        onMode = onMode,
        onZoom = onZoom,
        onResetZoom = onResetZoom,
        onOpenSequences = onOpenSequences,
        onAction = onAction
    )
}

/** Draggable separator between the image and the right pane in portrait. */
@Composable
private fun SplitHandle(onDrag: (Float) -> Unit) {
    Box(
        Modifier
            .fillMaxWidth()
            .height(14.dp)
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .pointerInput(Unit) {
                detectDragGestures { change, delta ->
                    change.consume()
                    onDrag(delta.y)
                }
            },
        contentAlignment = Alignment.Center
    ) {
        Box(
            Modifier
                .width(44.dp)
                .height(3.dp)
                .background(MaterialTheme.colorScheme.outline)
        )
    }
}

@Composable
private fun HeaderBar(
    controller: SirilController,
    menus: Map<String, SirilMenu>,
    fileMenu: SirilMenu,
    scriptMenu: SirilMenu,
    onAction: (String) -> Unit,
    onTogglePanels: () -> Unit
) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.surface)
            .horizontalScroll(rememberScrollState())
            .padding(horizontal = 2.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(1.dp)
    ) {
        // Desktop header uses icon buttons; each opens a GtkPopoverMenu.
        SirilMenuButton("File", fileMenu, onAction, icon = Icons.Filled.Folder)
        IconButton(onClick = { controller.undo() }) {
            Icon(Icons.AutoMirrored.Filled.Undo, "Undo", Modifier.size(20.dp))
        }
        IconButton(onClick = { controller.redo() }) {
            Icon(Icons.AutoMirrored.Filled.Redo, "Redo", Modifier.size(20.dp))
        }
        SirilMenuButton("Processing", menus["header_processing_button"], onAction,
            icon = Icons.Filled.Tune)
        SirilMenuButton("Tools", menus["header_tools_button"], onAction,
            icon = Icons.Filled.Build)
        SirilMenuButton("Scripts", scriptMenu, onAction, icon = Icons.Filled.Code)
        SirilMenuButton("Menu", menus["hamburger-menu"], onAction, icon = Icons.Filled.Menu)
        SirilMenuButton("Precision", menus["header_precision_button"], onAction,
            icon = Icons.Filled.Tune)
        IconButton(onClick = onTogglePanels) {
            Icon(Icons.Filled.ViewSidebar, "Toggle panels", Modifier.size(20.dp))
        }
        Text("Mem: N/A", fontSize = 9.sp,
            modifier = Modifier.padding(horizontal = 6.dp),
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun ImageTabs(controller: SirilController, selected: Int, onSelect: (Int) -> Unit) {
    if (controller.imageLayers == 3) {
        TabRow(selectedTabIndex = selected) {
            imageTabs.forEachIndexed { i, label ->
                Tab(selected = selected == i, onClick = { onSelect(i) },
                    text = { Text(label, fontSize = 12.sp) })
            }
        }
    }
}

/** Compact RGB histogram overlaid on the image, similar to Lightroom Mobile. */
@Composable
private fun MiniHistogram(histogram: IntArray, modifier: Modifier = Modifier) {
    Box(
        modifier
            .size(width = 156.dp, height = 64.dp)
            .clip(RoundedCornerShape(3.dp))
            .background(Color(0x55000000))
    ) {
        Canvas(Modifier.fillMaxSize().padding(4.dp)) {
            val w = size.width
            val h = size.height
            var max = 1f
            for (v in histogram) if (v > max) max = v.toFloat()
            val colors = listOf(
                Color(0xFFFF4040), Color(0xFF40FF40), Color(0xFF6090FF)
            )
            for (l in 0..2) {
                val xs = FloatArray(256)
                val ys = FloatArray(256)
                for (i in 0..255) {
                    val v = histogram.getOrElse(l * 256 + i) { 0 }.toFloat() / max
                    xs[i] = i / 255f * w
                    ys[i] = h - kotlin.math.sqrt(v) * h * 0.94f
                }
                val fill = Path().apply {
                    moveTo(0f, h)
                    for (i in 0..255) lineTo(xs[i], ys[i])
                    lineTo(w, h)
                    close()
                }
                drawPath(fill, colors[l].copy(alpha = 0.20f))
                val outline = Path().apply {
                    moveTo(xs[0], ys[0])
                    for (i in 1..255) lineTo(xs[i], ys[i])
                }
                drawPath(outline, colors[l].copy(alpha = 0.92f), style = Stroke(1.4.dp.toPx()))
            }
        }
    }
}

@Composable
private fun ImageCanvas(
    controller: SirilController,
    zoom: Float,
    pan: androidx.compose.ui.geometry.Offset,
    onZoom: (Float) -> Unit,
    onPanBy: (androidx.compose.ui.geometry.Offset) -> Unit,
    onResetPan: () -> Unit,
    modifier: Modifier = Modifier,
    onTapImage: ((Int, Int) -> Unit)? = null,
    sampleBoxes: List<Pair<Int, Int>> = emptyList(),
    cropRect: IntArray? = null,
    onCropRectChange: ((IntArray) -> Unit)? = null,
    guideColor: Color = Color(0xFFFFD54F),
    showMiniHistogram: Boolean = false,
    overlay: @Composable () -> Unit = {}
) {
    // The gesture detector below is keyed on Unit, so it keeps running across
    // recompositions. These helpers always expose the latest values instead of
    // capturing the initial zoom/pan (which made panning collapse to a single
    // frame and taps land on the wrong image coordinates).
    val currentZoom by rememberUpdatedState(zoom)
    val currentPan by rememberUpdatedState(pan)
    val currentOnZoom by rememberUpdatedState(onZoom)
    val currentOnPanBy by rememberUpdatedState(onPanBy)
    val currentOnTap by rememberUpdatedState(onTapImage)
    val touchSlop = with(androidx.compose.ui.platform.LocalDensity.current) { 8.dp.toPx() }
    var lastTapTime by remember { mutableLongStateOf(0L) }
    var lastTapPos by remember { mutableStateOf(androidx.compose.ui.geometry.Offset.Zero) }
    Box(
        modifier.fillMaxWidth()
            // Keep the whole preview (and every overlay drawn in the same
            // coordinate space) inside its pane, clear of the docked panels.
            .padding(horizontal = 12.dp, vertical = 8.dp)
            .background(Color(0xFF0E0E0E))
            .clipToBounds()
    ) {
        val bmp = controller.preview
        if (bmp != null) {
            Image(
                bitmap = bmp.asImageBitmap(),
                contentDescription = "Preview",
                modifier = Modifier
                    .fillMaxSize()
                    .padding(4.dp)
                    .pointerInput(Unit) {
                        // Gestures live on the image itself, not on the outer
                        // Box: the zoom buttons and other overlays are siblings
                        // drawn above it, so a tap on a button no longer also
                        // lands on the image (which used to add a background
                        // sample under the button).
                        val nodeSize = size
                        awaitEachGesture {
                            val down = awaitFirstDown(requireUnconsumed = false)
                            var pastSlop = false
                            var multiTouch = false
                            var total = androidx.compose.ui.geometry.Offset.Zero
                            var last = down.position
                            var lastPointerCount = 1
                            while (true) {
                                val event = awaitPointerEvent()
                                val pressed = event.changes.filter { it.pressed }
                                if (pressed.isEmpty()) break
                                // A finger went down or up. Forget the accumulated
                                // drag, otherwise the next move is measured from the
                                // position of a different pointer and the image
                                // jumps (the pinch-to-pan glitch).
                                if (pressed.size != lastPointerCount) {
                                    lastPointerCount = pressed.size
                                    last = pressed.first().position
                                    total = androidx.compose.ui.geometry.Offset.Zero
                                    if (pressed.size > 1) multiTouch = true
                                    event.changes.forEach { it.consume() }
                                    continue
                                }
                                if (pressed.size > 1) {
                                    multiTouch = true
                                    val rawZoom = event.calculateZoom()
                                    val ratio = (currentZoom * rawZoom).coerceIn(0.1f, 16f) / currentZoom
                                    // Zoom around the pinch centroid, like the
                                    // desktop zoom menus, then add the centroid
                                    // movement.
                                    val focus = event.calculateCentroid(useCurrent = false)
                                    val center = androidx.compose.ui.geometry.Offset(
                                        nodeSize.width / 2f, nodeSize.height / 2f
                                    )
                                    val focalDelta = (focus - center - currentPan) * (1f - ratio)
                                    val moved = event.calculatePan()
                                    if (focalDelta != androidx.compose.ui.geometry.Offset.Zero ||
                                        moved != androidx.compose.ui.geometry.Offset.Zero
                                    ) currentOnPanBy(focalDelta + moved)
                                    if (ratio != 1f) currentOnZoom(ratio)
                                    event.changes.forEach { it.consume() }
                                } else {
                                    // One finger never pans: the preview used to
                                    // slide out from under the docked panels on a
                                    // stray drag. Only two-finger gestures move it.
                                    val change = pressed.first()
                                    total += change.position - last
                                    last = change.position
                                    if (total.getDistance() > touchSlop) pastSlop = true
                                }
                            }
                            if (!pastSlop && !multiTouch) {
                                val pos = down.position
                                val now = System.currentTimeMillis()
                                val isDouble = now - lastTapTime < 350L &&
                                    (pos - lastTapPos).getDistance() < 60f
                                lastTapTime = now
                                lastTapPos = pos
                                if (isDouble) {
                                    // Double tap = Fit, same as the Fit button.
                                    currentOnZoom(1f / currentZoom.coerceAtLeast(0.01f))
                                    onResetPan()
                                    return@awaitEachGesture
                                }
                                val iw = controller.imageWidth
                                val ih = controller.imageHeight
                                if (iw > 0 && ih > 0 && nodeSize.width > 0 && nodeSize.height > 0) {
                                    val cw = nodeSize.width.toFloat()
                                    val ch = nodeSize.height.toFloat()
                                    val s = kotlin.math.min(cw / iw, ch / ih)
                                    val ox = (cw - iw * s) / 2f
                                    val oy = (ch - ih * s) / 2f
                                    // Undo the graphicsLayer transform: the
                                    // image layer scales about its centre, then
                                    // is translated by pan (translation is not
                                    // scaled).
                                    val cx = cw / 2f
                                    val cy = ch / 2f
                                    val z = currentZoom.coerceAtLeast(0.01f)
                                    val ix = (((pos.x - currentPan.x - cx) / z) + cx - ox) / s
                                    val iy = (((pos.y - currentPan.y - cy) / z) + cy - oy) / s
                                    val xi = ix.toInt()
                                    val yi = iy.toInt()
                                    if (xi in 0 until iw && yi in 0 until ih) {
                                        currentOnTap?.invoke(xi, yi)
                                    }
                                }
                            }
                        }
                    }
                    .graphicsLayer(
                        scaleX = zoom,
                        scaleY = zoom,
                        translationX = pan.x,
                        translationY = pan.y
                    ),
                contentScale = ContentScale.Fit
            )
        } else {
            Text("No image loaded", color = Color.Gray, modifier = Modifier.align(Alignment.Center))
        }
        Text(
            controller.imageInfo,
            color = Color(0xFFBBBBBB),
            fontSize = 11.sp,
            modifier = Modifier.align(Alignment.TopStart).padding(6.dp)
        )
        Row(
            Modifier.align(Alignment.BottomEnd).padding(6.dp),
            horizontalArrangement = Arrangement.spacedBy(2.dp)
        ) {
            MiniButton("−") { onZoom(1 / 1.25f) }
            MiniButton("+") { onZoom(1.25f) }
            MiniButton("Fit") { onZoom(1f / zoom); onResetPan() }
            MiniButton("1:1") { onZoom(1f / zoom); onResetPan() }
        }
        // Overlay for sample boxes etc.
        Box(
            Modifier
                .fillMaxSize()
                .padding(4.dp)
                .graphicsLayer(
                    scaleX = zoom,
                    scaleY = zoom,
                    translationX = pan.x,
                    translationY = pan.y
                )
        ) {
            overlay()
        }
        // Draw background-extraction sample boxes on top of the image, using
        // the same geometry as the desktop canvas (draw_brg_boxes in
        // gui/image_display.c): a square outline of SAMPLE_SIZE (25) image
        // pixels, one pixel offset to the left, stroked at a constant width on
        // screen whatever the zoom level.
        if (sampleBoxes.isNotEmpty() && controller.imageWidth > 0 && controller.imageHeight > 0) {
            // Use exactly the same layout as the Image node (fillMaxSize +
            // padding(4.dp) + graphicsLayer) so the box positions and the
            // tap-to-image mapping share one geometry.
            Canvas(Modifier.fillMaxSize().padding(4.dp).graphicsLayer(
                scaleX = zoom,
                scaleY = zoom,
                translationX = pan.x,
                translationY = pan.y
            )) {
                val iw = controller.imageWidth.toFloat()
                val ih = controller.imageHeight.toFloat()
                val cw = size.width
                val ch = size.height
                if (cw > 0 && ch > 0) {
                    val s = kotlin.math.min(cw / iw, ch / ih)
                    val ox = (cw - iw * s) / 2f
                    val oy = (ch - ih * s) / 2f
                    val radius = 12 // background_sample_get_size() / 2, SAMPLE_SIZE = 25
                    val side = radius * 2f
                    val stroke = 1.5.dp.toPx() / zoom.coerceAtLeast(0.01f)
                    sampleBoxes.forEach { (sx, sy) ->
                        drawRect(
                            // Siril desktop's default sample color (rgba(255, 51, 26, 1.0)).
                            color = Color(0xFFFF331A),
                            topLeft = androidx.compose.ui.geometry.Offset(
                                (sx - radius - 1) * s + ox,
                                (sy - radius) * s + oy
                            ),
                            size = androidx.compose.ui.geometry.Size(side * s, side * s),
                            style = androidx.compose.ui.graphics.drawscope.Stroke(width = stroke)
                        )
                    }
                }
            }
        }
        // Crop guide: a rectangle with draggable side bars and corner handles.
        if (cropRect != null && onCropRectChange != null && controller.imageWidth > 0) {
            val currentCrop by rememberUpdatedState(cropRect)
            val currentOnCrop by rememberUpdatedState(onCropRectChange)
            // pointerInput must come BEFORE graphicsLayer, like the Image
            // node: otherwise pointer coordinates arrive already scaled and
            // translated, toImage() inverts the transform a second time and
            // the handles are hit in the wrong place.
            Canvas(Modifier.fillMaxSize().padding(4.dp)
                .pointerInput(Unit) {
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    val iw = controller.imageWidth.toFloat()
                    val ih = controller.imageHeight.toFloat()
                    val cw = size.width.toFloat()
                    val ch = size.height.toFloat()
                    val s = kotlin.math.min(cw / iw, ch / ih)
                    val ox = (cw - iw * s) / 2f
                    val oy = (ch - ih * s) / 2f
                    val cx = cw / 2f
                    val cy = ch / 2f
                    val z = zoom.coerceAtLeast(0.01f)
                    fun toImage(p: androidx.compose.ui.geometry.Offset): IntArray {
                        val ix = (((p.x - pan.x - cx) / z) + cx - ox) / s
                        val iy = (((p.y - pan.y - cy) / z) + cy - oy) / s
                        return intArrayOf(
                            ix.toInt().coerceIn(0, iw.toInt() - 1),
                            iy.toInt().coerceIn(0, ih.toInt() - 1)
                        )
                    }
                    val rect = currentCrop ?: return@awaitEachGesture
                    if (rect.size != 4) return@awaitEachGesture
                    val start = toImage(down.position)

                    // Hit-test handles with a touch slop converted to image px.
                    val slop = (18f / z) / s.coerceAtLeast(1e-4f)
                    val x0 = rect[0].toFloat(); val y0 = rect[1].toFloat()
                    val x1 = (rect[0] + rect[2]).toFloat()
                    val y1 = (rect[1] + rect[3]).toFloat()
                    val handles = listOf(
                        "nw" to androidx.compose.ui.geometry.Offset(x0, y0),
                        "n" to androidx.compose.ui.geometry.Offset((x0 + x1) / 2f, y0),
                        "ne" to androidx.compose.ui.geometry.Offset(x1, y0),
                        "e" to androidx.compose.ui.geometry.Offset(x1, (y0 + y1) / 2f),
                        "se" to androidx.compose.ui.geometry.Offset(x1, y1),
                        "s" to androidx.compose.ui.geometry.Offset((x0 + x1) / 2f, y1),
                        "sw" to androidx.compose.ui.geometry.Offset(x0, y1),
                        "w" to androidx.compose.ui.geometry.Offset(x0, (y0 + y1) / 2f)
                    )
                    var grip: String? = null
                    var best = slop
                    handles.forEach { (name, pos) ->
                        val d = maxOf(
                            kotlin.math.abs(pos.x - start[0]),
                            kotlin.math.abs(pos.y - start[1])
                        )
                        if (d <= best) { best = d; grip = name }
                    }
                    val mode = grip ?: if (start[0] in rect[0]..(rect[0] + rect[2]) &&
                        start[1] in rect[1]..(rect[1] + rect[3])) "move" else "new"
                    val base = rect.copyOf()
                    down.consume()

                    fun clampRect(nx: Int, ny: Int, nw: Int, nh: Int): IntArray {
                        val minSize = 16
                        val w = nw.coerceIn(minSize, iw.toInt() - nx)
                        val h = nh.coerceIn(minSize, ih.toInt() - ny)
                        return intArrayOf(
                            nx.coerceIn(0, iw.toInt() - w),
                            ny.coerceIn(0, ih.toInt() - h), w, h
                        )
                    }

                    while (true) {
                        val event = awaitPointerEvent()
                        val change = event.changes.firstOrNull { it.pressed } ?: break
                        val p = toImage(change.position)
                        val px = p[0]; val py = p[1]
                        val next: IntArray = when (mode) {
                            "move" -> intArrayOf(
                                (base[0] + px - start[0]).coerceIn(0, iw.toInt() - base[2]),
                                (base[1] + py - start[1]).coerceIn(0, ih.toInt() - base[3]),
                                base[2], base[3]
                            )
                            "nw" -> clampRect(px, py,
                                base[0] + base[2] - px, base[1] + base[3] - py)
                            "ne" -> clampRect(base[0], py,
                                px - base[0], base[1] + base[3] - py)
                            "sw" -> clampRect(px, base[1],
                                base[0] + base[2] - px, py - base[1])
                            "se" -> clampRect(base[0], base[1],
                                px - base[0], py - base[1])
                            "n" -> clampRect(base[0], py, base[2],
                                base[1] + base[3] - py)
                            "s" -> clampRect(base[0], base[1], base[2],
                                py - base[1])
                            "w" -> clampRect(px, base[1],
                                base[0] + base[2] - px, base[3])
                            "e" -> clampRect(base[0], base[1],
                                px - base[0], base[3])
                            else -> continue // tap on empty area: no new selection
                        }
                        currentOnCrop?.invoke(next)
                        change.consume()
                        if (event.changes.none { it.pressed }) break
                    }
                }
                }
                .graphicsLayer(
                    scaleX = zoom, scaleY = zoom,
                    translationX = pan.x, translationY = pan.y
                )) {
                val iw = controller.imageWidth.toFloat()
                val ih = controller.imageHeight.toFloat()
                val cw = size.width
                val ch = size.height
                if (cw > 0 && ch > 0 && cropRect.size == 4) {
                    val s = kotlin.math.min(cw / iw, ch / ih)
                    val ox = (cw - iw * s) / 2f
                    val oy = (ch - ih * s) / 2f
                    val left = cropRect[0] * s + ox
                    val top = cropRect[1] * s + oy
                    val w = cropRect[2] * s
                    val h = cropRect[3] * s
                    val z = zoom.coerceAtLeast(0.01f)
                    val stroke = 1.5.dp.toPx() / z
                    val dim = Color(0x99000000)
                    // Darken the area outside the crop rectangle.
                    drawRect(dim, topLeft = androidx.compose.ui.geometry.Offset(0f, 0f),
                        size = androidx.compose.ui.geometry.Size(cw, top))
                    drawRect(dim, topLeft = androidx.compose.ui.geometry.Offset(0f, top + h),
                        size = androidx.compose.ui.geometry.Size(cw, (ch - top - h).coerceAtLeast(0f)))
                    drawRect(dim, topLeft = androidx.compose.ui.geometry.Offset(0f, top),
                        size = androidx.compose.ui.geometry.Size(left, h))
                    drawRect(dim, topLeft = androidx.compose.ui.geometry.Offset(left + w, top),
                        size = androidx.compose.ui.geometry.Size((cw - left - w).coerceAtLeast(0f), h))

                    // Thin outline, then L-shaped corner brackets and centred
                    // side grips, like a standard photo crop tool.
                    drawRect(guideColor,
                        topLeft = androidx.compose.ui.geometry.Offset(left, top),
                        size = androidx.compose.ui.geometry.Size(w, h),
                        style = androidx.compose.ui.graphics.drawscope.Stroke(stroke))
                    val thick = 4.dp.toPx() / z
                    val arm = 22.dp.toPx() / z
                    data class Corner(val x: Float, val y: Float, val sx: Float, val sy: Float)
                    listOf(
                        Corner(left, top, 1f, 1f), Corner(left + w, top, -1f, 1f),
                        Corner(left, top + h, 1f, -1f), Corner(left + w, top + h, -1f, -1f)
                    ).forEach { c ->
                        drawRect(guideColor, topLeft = androidx.compose.ui.geometry.Offset(
                            if (c.sx > 0) c.x - thick / 2f else c.x - arm + thick / 2f,
                            c.y - thick / 2f),
                            size = androidx.compose.ui.geometry.Size(arm, thick))
                        drawRect(guideColor, topLeft = androidx.compose.ui.geometry.Offset(
                            c.x - thick / 2f,
                            if (c.sy > 0) c.y - thick / 2f else c.y - arm + thick / 2f),
                            size = androidx.compose.ui.geometry.Size(thick, arm))
                    }
                    val gripLong = 40.dp.toPx() / z
                    val gripShort = 7.dp.toPx() / z
                    val radius = androidx.compose.ui.geometry.CornerRadius(gripShort / 2f)
                    listOf(
                        androidx.compose.ui.geometry.Offset(left, top + h / 2f),
                        androidx.compose.ui.geometry.Offset(left + w, top + h / 2f),
                        androidx.compose.ui.geometry.Offset(left + w / 2f, top),
                        androidx.compose.ui.geometry.Offset(left + w / 2f, top + h)
                    ).forEach { c ->
                        val horizontal = c.x == left || c.x == left + w
                        val size = if (horizontal)
                            androidx.compose.ui.geometry.Size(gripShort, gripLong)
                        else androidx.compose.ui.geometry.Size(gripLong, gripShort)
                        drawRoundRect(guideColor,
                            topLeft = androidx.compose.ui.geometry.Offset(
                                c.x - size.width / 2f, c.y - size.height / 2f),
                            size = size, cornerRadius = radius)
                    }
                }
            }
        }
        // Drawn last so sample boxes, crop handles and other guides can never
        // cover the mini histogram. Hidden inside the stretch panels, which
        // show a larger histogram of their own.
        if (showMiniHistogram && bmp != null) {
            MiniHistogram(
                histogram = controller.histogram,
                modifier = Modifier.align(Alignment.TopStart).padding(start = 6.dp, top = 30.dp)
            )
        }
    }
}

/** Maps an external-storage SAF tree URI to a real filesystem path. */
private fun treeUriToPath(uri: Uri): String? {
    val id = try {
        DocumentsContract.getTreeDocumentId(uri)
    } catch (e: Exception) {
        return null
    }
    if (id.startsWith("raw:")) return id.removePrefix("raw:")
    val sep = id.indexOf(':')
    if (sep < 0) return null
    val volume = id.substring(0, sep)
    val relative = id.substring(sep + 1).trimStart('/')
    return when (volume) {
        "primary" -> "/storage/emulated/0" + if (relative.isEmpty()) "" else "/$relative"
        "home" -> "/storage/emulated/0" + if (relative.isEmpty()) "" else "/$relative"
        else -> "/storage/$volume" + if (relative.isEmpty()) "" else "/$relative"
    }
}

@Composable
private fun SequenceBar(controller: SirilController) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .padding(horizontal = 8.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text("Sequence:", fontSize = 11.sp, fontWeight = FontWeight.Medium)
        Text(
            if (controller.imageWidth > 0)
                " ${controller.imageWidth}×${controller.imageHeight}, ${if (controller.imageLayers == 3) "RGB" else "mono"}"
            else " none",
            fontSize = 11.sp,
            modifier = Modifier.weight(1f)
        )
        Text(if (controller.busy) "Working…" else "", fontSize = 10.sp)
    }
}

@Composable
private fun BottomToolbar(
    controller: SirilController,
    minValue: Float,
    maxValue: Float,
    displayMode: Int,
    viewMode: Int,
    onViewMode: (Int) -> Unit,
    onMin: (Float) -> Unit,
    onMax: (Float) -> Unit,
    onMode: (Int) -> Unit,
    onZoom: (Float) -> Unit,
    onResetZoom: () -> Unit,
    onOpenSequences: () -> Unit,
    onAction: (String) -> Unit
) {
    // Docked under the right-hand pane. Two compact rows: sliders, then the
    // display modes and all tool buttons in one horizontally scrollable strip,
    // so an open processing dialog still gets most of the pane height.
    Column(
        Modifier.fillMaxWidth()
            .background(MaterialTheme.colorScheme.surface)
            .padding(horizontal = 6.dp),
        verticalArrangement = Arrangement.spacedBy(0.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Max", fontSize = 9.sp, modifier = Modifier.width(26.dp))
            CompactSlider(maxValue, onMax, 0f..65535f, Modifier.weight(1f))
            Text("Min", fontSize = 9.sp, modifier = Modifier.padding(start = 8.dp).width(26.dp))
            CompactSlider(minValue, onMin, 0f..65535f, Modifier.weight(1f))
        }
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(2.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            val viewModes = viewModeLabels
            var viewExpanded by remember { mutableStateOf(false) }
            Box(
                Modifier.clickable { viewExpanded = true }
                    .background(MaterialTheme.colorScheme.surfaceVariant)
                    .border(1.dp, MaterialTheme.colorScheme.outline)
                    .padding(horizontal = 6.dp, vertical = 2.dp)
            ) {
                Text("View: ${viewModes.getOrElse(viewMode) { "Linear" }} ▾", fontSize = 9.sp)
                DropdownMenu(expanded = viewExpanded, onDismissRequest = { viewExpanded = false }) {
                    viewModes.forEachIndexed { i, label ->
                        DropdownMenuItem(
                            text = { Text(label, fontSize = 11.sp) },
                            onClick = { onViewMode(i); viewExpanded = false }
                        )
                    }
                }
            }
            HorizontalDivider(Modifier.height(24.dp).width(1.dp))
            listOf("Min/Max", "MIPS-LO/HI", "User").forEachIndexed { i, label ->
                val selected = displayMode == i
                Text(
                    "${if (selected) "◉" else "○"} $label",
                    fontSize = 9.sp,
                    maxLines = 1,
                    color = if (selected) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier
                        .clickable { onMode(i) }
                        .padding(horizontal = 4.dp, vertical = 1.dp)
                )
            }
            HorizontalDivider(Modifier.height(24.dp).width(1.dp))
            MiniButton("Neg") { controller.run("neg", false) }
            MiniButton("Colormap") { onAction("colormap") }
            MiniButton("Annotate") { onAction("annotate") }
            MiniButton("WCS Grid") { onAction("wcs-grid") }
            MiniButton("Photometry") { onAction("photometry") }
            MiniButton("Cut") { onAction("cut") }
            MiniButton("−") { onZoom(1 / 1.25f) }
            MiniButton("+") { onZoom(1.25f) }
            MiniButton("Fit") { onResetZoom() }
            MiniButton("⟲") { controller.run("rot270", false) }
            MiniButton("⟳") { controller.run("rot90", false) }
            MiniButton("⇋") { controller.run("mirrorx", false) }
            MiniButton("⇅") { controller.run("mirrory", false) }
            MiniButton("Sequences") { onOpenSequences() }
        }
    }
}

@Composable
private fun MiniButton(text: String, onClick: () -> Unit) {
    TextButton(
        onClick = onClick,
        modifier = Modifier.height(30.dp),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 7.dp, vertical = 0.dp)
    ) {
        Text(text, fontSize = 9.sp, maxLines = 1)
    }
}

private fun scriptFiles(controller: SirilController): List<File> {
    val dir = File(controller.filesDir, "scripts")
    if (!dir.exists()) return emptyList()
    return dir.walkTopDown().filter { f ->
        f.isFile && (f.name.endsWith(".ssf", true) || f.name.endsWith(".py", true))
    }.sortedBy { it.relativeTo(dir).path.lowercase() }.toList()
}
