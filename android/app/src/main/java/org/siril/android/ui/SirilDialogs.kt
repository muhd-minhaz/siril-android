package org.siril.android.ui

import android.content.res.Configuration
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntRect
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupPositionProvider
import androidx.compose.ui.window.PopupProperties
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.siril.android.SirilController
import kotlin.math.roundToInt

/**
 * Set while the right-hand pane renders a processing dialog inline.
 */
val LocalDockedDialog = compositionLocalOf { false }

/**
 * Floating Siril dialog. Unlike a modal Dialog it has no scrim, is not
 * full-width and can be dragged by its title bar, so the image stays visible
 * while values are being changed. On landscape it docks to the right edge
 * (the image lives on the left, like on the desktop); in portrait it sits at
 * the bottom.
 *
 * When [LocalDockedDialog] is true the frame renders inline instead, filling
 * the right-hand processing pane.
 */
@Composable
fun SirilDialogFrame(
    title: String,
    onClose: () -> Unit,
    actions: @Composable () -> Unit = {},
    wide: Boolean = false,
    closeLabel: String = "Close",
    hideHeader: Boolean = false,
    content: @Composable () -> Unit
) {
    val config = LocalConfiguration.current
    val landscape = config.orientation == Configuration.ORIENTATION_LANDSCAPE
    val docked = LocalDockedDialog.current
    var drag by remember { mutableStateOf(IntOffset.Zero) }
    var collapsed by remember { mutableStateOf(false) }
    val panelWidth = if (wide) 540.dp else 372.dp
    val density = LocalDensity.current
    // Leave a good part of the image uncovered even with a long dialog.
    val maxHeight = (config.screenHeightDp * if (landscape) 0.66f else 0.60f).dp

    if (docked) {
        Column(
            Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.surface)
        ) {
            if (!hideHeader) {
                Row(
                    Modifier
                        .fillMaxWidth()
                        .background(MaterialTheme.colorScheme.surfaceVariant)
                        .padding(start = 10.dp, end = 2.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(title, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.weight(1f))
                    TextButton(
                        onClick = onClose,
                        modifier = Modifier.height(32.dp),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
                    ) { Text("×", fontSize = 15.sp) }
                }
                HorizontalDivider()
            }
            Box(Modifier.weight(1f).fillMaxWidth().padding(8.dp)) { content() }
            HorizontalDivider()
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 6.dp, vertical = 2.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.End),
                verticalAlignment = Alignment.CenterVertically
            ) {
                actions()
                TextButton(onClick = onClose) { Text(closeLabel, fontSize = 11.sp) }
            }
        }
        return
    }

    val positionProvider = remember(landscape, drag, density) {
        object : PopupPositionProvider {
            override fun calculatePosition(
                anchorBounds: IntRect,
                windowSize: IntSize,
                layoutDirection: LayoutDirection,
                popupContentSize: IntSize
            ): IntOffset {
                val margin = with(density) { 8.dp.roundToPx() }
                val baseX = if (landscape)
                    windowSize.width - popupContentSize.width - margin
                else
                    (windowSize.width - popupContentSize.width) / 2
                val baseY = if (landscape)
                    (windowSize.height - popupContentSize.height) / 2
                else
                    windowSize.height - popupContentSize.height - margin
                return IntOffset(baseX, baseY) + drag
            }
        }
    }

    Popup(
        popupPositionProvider = positionProvider,
        onDismissRequest = onClose,
        properties = PopupProperties(
            focusable = true,
            dismissOnClickOutside = false,
            clippingEnabled = false
        )
    ) {
        Column(
            Modifier
                .padding(6.dp)
                .widthIn(max = panelWidth)
                .fillMaxWidth()
                .heightIn(max = maxHeight)
                .shadow(12.dp, RoundedCornerShape(8.dp))
                .background(MaterialTheme.colorScheme.surface)
                .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(8.dp))
        ) {
            // Title bar, also the drag handle, like a desktop window.
            Row(
                Modifier
                    .fillMaxWidth()
                    .background(MaterialTheme.colorScheme.surfaceVariant)
                    .pointerInput(Unit) {
                        detectDragGestures { change, delta ->
                            change.consume()
                            drag += IntOffset(delta.x.roundToInt(), delta.y.roundToInt())
                        }
                    }
                    .padding(start = 10.dp, end = 2.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    title,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f)
                )
                TextButton(
                    onClick = { collapsed = !collapsed },
                    modifier = Modifier.height(30.dp),
                    contentPadding = PaddingValues(horizontal = 6.dp, vertical = 0.dp)
                ) { Text(if (collapsed) "▣" else "—", fontSize = 13.sp) }
                TextButton(
                    onClick = onClose,
                    modifier = Modifier.height(30.dp),
                    contentPadding = PaddingValues(horizontal = 6.dp, vertical = 0.dp)
                ) { Text("×", fontSize = 15.sp) }
            }
            if (!collapsed) {
                HorizontalDivider()
                Box(Modifier.weight(1f, fill = false).fillMaxWidth().padding(8.dp)) {
                    content()
                }
                HorizontalDivider()
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 6.dp, vertical = 2.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.End),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    actions()
                    TextButton(onClick = onClose) { Text(closeLabel, fontSize = 11.sp) }
                }
            }
        }
    }
}

@Composable
private fun MonospaceLog(text: String) {
    Box(
        Modifier.fillMaxSize()
            .background(Color(0xFF141414))
            .border(1.dp, Color(0xFF333333))
            .padding(6.dp)
    ) {
        ScrollableColumn(Modifier.fillMaxSize()) {
            Text(
                text.ifEmpty { "No data." },
                fontFamily = FontFamily.Monospace,
                fontSize = 10.sp,
                color = Color(0xFFD0D0D0)
            )
        }
    }
}

/** Statistics (StatWindow.ui): normalized / per-CFA options plus the table. */
@Composable
fun StatisticsDialog(controller: SirilController, onClose: () -> Unit) {
    var normalized by remember { mutableStateOf(false) }
    var perCfa by remember { mutableStateOf(false) }
    var raw by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()

    fun execute() {
        val cmd = StringBuilder("stat")
        if (perCfa) cmd.append(" -cfa")
        scope.launch {
            raw = controller.captureCommand(cmd.toString())
        }
    }

    LaunchedEffect(Unit) { execute() }

    val text = if (normalized) normalizeStats(raw) else raw

    SirilDialogFrame(
        title = "Statistics",
        onClose = onClose,
        wide = true,
        actions = {
            TextButton(onClick = { execute() }) { Text("Execute", fontSize = 11.sp) }
        }
    ) {
        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(
                    checked = normalized,
                    onCheckedChange = { normalized = it },
                    modifier = Modifier.size(28.dp)
                )
                Text("Normalized Real [0, 1]", fontSize = 11.sp)
                Checkbox(
                    checked = perCfa,
                    onCheckedChange = { perCfa = it; execute() },
                    modifier = Modifier.size(28.dp)
                )
                Text("Per CFA channel", fontSize = 11.sp)
            }
            Text("${controller.status}   ${controller.imageInfo}", fontSize = 10.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            MonospaceLog(text)
        }
    }
}

private val statsNumber = Regex("(Mean|Median|Sigma|Min|Max|bgnoise):\\s*([0-9.]+)")

private fun normalizeStats(text: String): String =
    statsNumber.replace(text) { m ->
        val v = m.groupValues[2].toDoubleOrNull()?.div(65535.0)
        "%s: %s".format(m.groupValues[1], v?.let { "%.5f".format(it) } ?: m.groupValues[2])
    }

/** Information (file_information_dialog.ui): camera metadata stored in FITS keywords. */
@Composable
fun ImageInformationDialog(controller: SirilController, onClose: () -> Unit) {
    val binningOptions = listOf(1 to 1, 2 to 2, 3 to 3, 4 to 4, 1 to 2, 1 to 3)
    var focal by remember { mutableStateOf("") }
    var pitchX by remember { mutableStateOf("") }
    var pitchY by remember { mutableStateOf("") }
    var binIndex by remember { mutableIntStateOf(0) }
    var binningUpdate by remember { mutableStateOf(false) }
    var saveDefaults by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun push() {
        val bin = binningOptions.getOrElse(binIndex) { 1 to 1 }
        scope.launch {
            controller.setCameraInfo(
                focal = focal.toFloatOrNull() ?: 0f,
                pixelX = pitchX.toFloatOrNull() ?: 0f,
                pixelY = pitchY.toFloatOrNull() ?: 0f,
                binX = bin.first,
                binY = bin.second,
                binningUpdate = binningUpdate
            )
        }
    }

    LaunchedEffect(Unit) {
        val info = controller.cameraInfo() ?: FloatArray(6)
        focal = "%.3f".format(info[0])
        pitchX = "%.2f".format(info[1])
        pitchY = "%.2f".format(info[2])
        val bx = info[3].toInt().coerceAtLeast(1)
        val by = info[4].toInt().coerceAtLeast(1)
        binIndex = binningOptions.indexOfFirst { it.first == bx && it.second == by }
            .let { if (it < 0) 0 else it }
        binningUpdate = info[5] > 0.5f
    }

    fun close() {
        if (saveDefaults) scope.launch { controller.saveCameraDefaults() }
        onClose()
    }

    val effectivePixel = (pitchX.toFloatOrNull() ?: 0f) *
        if (binningUpdate && binningOptions.getOrElse(binIndex) { 1 to 1 }.first > 1)
            binningOptions[binIndex].first else 1
    val focalValue = focal.toFloatOrNull() ?: 0f
    val sampling = if (focalValue > 0f && effectivePixel > 0f)
        "%.4f".format(206264.806 / focalValue * effectivePixel) else "unknown"

    SirilDialogFrame(
        title = "Information",
        onClose = ::close,
        actions = {
            TextButton(onClick = {
                focal = "0.000"; pitchX = "0.00"; pitchY = "0.00"
                binIndex = 0
                scope.launch { controller.clearCameraInfo() }
            }) { Text("Clear", fontSize = 11.sp) }
        }
    ) {
        ScrollableColumn(
            Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(
                "Information related to the image, extracted from the file if available, " +
                    "from the preferences otherwise. Modified data can be saved in a FITS file.",
                fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Focal length (mm):", fontSize = 11.sp, modifier = Modifier.width(120.dp))
                InfoField(focal) { focal = it; push() }
            }
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Pixel size (micron):", fontSize = 11.sp, modifier = Modifier.width(120.dp))
                InfoField(pitchX, 80.dp) { pitchX = it; push() }
                InfoField(pitchY, 80.dp) { pitchY = it; push() }
            }
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Binning:", fontSize = 11.sp, modifier = Modifier.width(120.dp))
                Box(Modifier.width(80.dp).height(26.dp)
                    .background(MaterialTheme.colorScheme.surfaceVariant)
                    .border(1.dp, MaterialTheme.colorScheme.outline)
                    .clickable {
                        binIndex = (binIndex + 1) % binningOptions.size
                        push()
                    }, contentAlignment = Alignment.Center) {
                    val b = binningOptions.getOrElse(binIndex) { 1 to 1 }
                    Text("${b.first}x${b.second}", fontSize = 11.sp)
                }
                Checkbox(checked = binningUpdate, onCheckedChange = {
                    binningUpdate = it; push()
                }, modifier = Modifier.size(24.dp))
                Text("Real pixel size", fontSize = 10.sp)
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Computed sampling (arcsec/pixel): ", fontSize = 11.sp)
                Text(sampling, fontSize = 11.sp, fontFamily = FontFamily.Monospace)
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(checked = saveDefaults, onCheckedChange = { saveDefaults = it },
                    modifier = Modifier.size(24.dp))
                Text("Save as default values", fontSize = 10.sp)
            }
        }
    }
}

@Composable
private fun InfoField(
    value: String,
    width: androidx.compose.ui.unit.Dp = 110.dp,
    onChange: (String) -> Unit
) {
    androidx.compose.foundation.text.BasicTextField(
        value = value,
        onValueChange = onChange,
        singleLine = true,
        textStyle = androidx.compose.ui.text.TextStyle(
            fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface
        ),
        modifier = Modifier.width(width).height(26.dp)
            .background(MaterialTheme.colorScheme.surface)
            .border(1.dp, MaterialTheme.colorScheme.outline)
            .padding(horizontal = 6.dp, vertical = 4.dp)
    )
}

/** Asinh Transformation (asinh_dialog.ui), with a live non-destructive preview. */
@Composable
fun AsinhDialog(controller: SirilController, onClose: () -> Unit) {
    val clipModes = listOf("Clip", "Rescale", "RGB Blend", "Global Rescale")
    val clipTokens = listOf("clip", "rescale", "rgbblend", "globalrescale")
    var stretch by remember { mutableFloatStateOf(1f) }
    var blackPoint by remember { mutableFloatStateOf(0f) }
    var human by remember { mutableStateOf(false) }
    var clipMode by remember { mutableIntStateOf(2) }
    var livePreview by remember { mutableStateOf(true) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String {
        val cmd = StringBuilder("asinh")
        if (human) cmd.append(" -human")
        cmd.append(' ').append("%.2f".format(stretch.coerceAtLeast(1f)))
        if (blackPoint > 0f) cmd.append(' ').append("%.5f".format(blackPoint))
        cmd.append(" -clipmode=").append(clipTokens[clipMode])
        return cmd.toString()
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            controller.updateAsinhPreview(stretch, blackPoint, human, clipMode)
        }
    }

    // Live preview, throttled: a new slider value cancels the pending update.
    LaunchedEffect(ready, stretch, blackPoint, human, clipMode, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(60)
        if (livePreview) {
            controller.updateAsinhPreview(stretch, blackPoint, human, clipMode)
        } else {
            controller.updateAsinhPreview(1f, 0f, human, clipMode)
        }
    }

    fun cancel() {
        onClose()
        // The controller scope outlives this dialog, so the revert and the
        // preview refresh are never cancelled by the popup closing.
        controller.finishPreview()
    }

    fun apply() {
        val cmd = command()
        onClose()
        controller.finishPreview(cmd)
    }

    SirilDialogFrame(
        title = "Asinh Transformation",
        onClose = ::cancel,
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                stretch = 1f; blackPoint = 0f; human = false; clipMode = 2
            }) { Text("Reset", fontSize = 11.sp) }
            TextButton(onClick = { apply() }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        ScrollableColumn(Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Stretch factor", fontSize = 11.sp, modifier = Modifier.width(92.dp))
                CompactSlider(
                    value = stretch,
                    onValueChange = { stretch = it },
                    valueRange = 1f..100f,
                    modifier = Modifier.weight(1f)
                )
                Text("%.1f".format(stretch), fontSize = 11.sp,
                    modifier = Modifier.width(44.dp), textAlign = TextAlign.End)
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Black point", fontSize = 11.sp, modifier = Modifier.width(92.dp))
                CompactSlider(
                    value = blackPoint,
                    onValueChange = { blackPoint = it },
                    valueRange = 0f..0.2f,
                    modifier = Modifier.weight(1f)
                )
                Text("%.5f".format(blackPoint), fontSize = 11.sp,
                    modifier = Modifier.width(52.dp), textAlign = TextAlign.End)
            }
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                Checkbox(checked = livePreview, onCheckedChange = { livePreview = it },
                    modifier = Modifier.size(24.dp))
                Text("Preview", fontSize = 10.sp)
                Checkbox(checked = human, onCheckedChange = { human = it },
                    modifier = Modifier.size(24.dp))
                Text("Human-weighted luminance", fontSize = 10.sp)
            }
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("Clip mode", fontSize = 11.sp, modifier = Modifier.width(64.dp))
                Box(Modifier.width(130.dp).height(24.dp)
                    .background(MaterialTheme.colorScheme.surfaceVariant)
                    .border(1.dp, MaterialTheme.colorScheme.outline)
                    .clickable { clipMode = (clipMode + 1) % clipModes.size },
                    contentAlignment = Alignment.Center) {
                    Text(clipModes[clipMode], fontSize = 10.sp)
                }
            }
        }
    }
}

/** FITS Header (keywords_dialog.ui): read-only keyword listing for now. */
@Composable
fun FitsHeaderDialog(controller: SirilController, onClose: () -> Unit) {
    var text by remember { mutableStateOf("") }
    LaunchedEffect(Unit) { text = controller.captureCommand("dumpheader") }
    SirilDialogFrame(title = "FITS Header", onClose = onClose, wide = true) {
        MonospaceLog(text)
    }
}

/** About Siril (built in code, no .ui file in this version). */
@Composable
fun AboutSirilDialog(controller: SirilController, onClose: () -> Unit) {
    SirilDialogFrame(title = "About Siril", onClose = onClose) {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(controller.status, fontSize = 12.sp)
            Text("Siril Android port", fontSize = 12.sp)
            Text(
                "Siril is free software: you can redistribute it and/or modify it " +
                    "under the terms of the GNU General Public License (GPLv3).",
                fontSize = 11.sp
            )
            Text("Engine and UI are built from the Siril 1.4.5 sources.", fontSize = 11.sp)
        }
    }
}

/** Fallback for dialogs that are not ported yet. */
@Composable
fun PreferencesDialog(
    controller: SirilController,
    showLayerTabs: Boolean,
    onShowLayerTabsChanged: (Boolean) -> Unit,
    showMiniHistogram: Boolean,
    onShowMiniHistogramChanged: (Boolean) -> Unit,
    focusScripts: Boolean = false,
    onScriptsChanged: () -> Unit = {},
    onClose: () -> Unit
) {
    var repoEnabled by remember { mutableStateOf(true) }
    var query by remember { mutableStateOf("") }
    var repo by remember { mutableStateOf<List<SirilController.RepoScript>>(emptyList()) }
    var selected by remember { mutableStateOf(setOf<String>()) }
    var status by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()

    LaunchedEffect(focusScripts, repoEnabled) {
        if (!repoEnabled) return@LaunchedEffect
        status = "Loading script repository…"
        try {
            repo = controller.listSirilRepoScripts()
            status = "${repo.size} scripts available"
        } catch (e: Exception) {
            status = "Repository unavailable: ${e.message}"
        }
    }

    fun downloadSelected() {
        val paths = selected.toList()
        if (paths.isEmpty()) {
            status = "Select scripts to add"
            return
        }
        controller.runPreviewWithPopup(
            label = "Adding ${paths.size} script(s)",
            block = {
                paths.all { path ->
                    try {
                        controller.downloadSirilRepoScript(path)
                    } catch (_: Exception) {
                        false
                    }
                }
            },
            onDone = { ok ->
                if (ok) {
                    status = "Added ${paths.size} script(s)"
                    selected = emptySet()
                    onScriptsChanged()
                } else status = "Some downloads failed"
            }
        )
    }

    val prefsContext = LocalContext.current
    var qtActivity by remember {
        mutableStateOf(
            prefsContext.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
                .getBoolean("qt_gui_activity", false)
        )
    }

    @Composable
    fun ScriptRows() {
        repo.filter {
            it.name.contains(query, true) || it.category.contains(query, true)
        }.forEach { s ->
            Row(
                Modifier.fillMaxWidth().clickable {
                    selected = if (s.path in selected) selected - s.path else selected + s.path
                },
                verticalAlignment = Alignment.CenterVertically
            ) {
                Checkbox(
                    checked = s.path in selected,
                    onCheckedChange = {
                        selected = if (s.path in selected) selected - s.path else selected + s.path
                    }
                )
                Text(s.category, fontSize = 9.sp, modifier = Modifier.width(70.dp))
                Text(s.name, fontSize = 10.sp, modifier = Modifier.weight(1f))
                Text(if (s.isPython) "Py" else "Ssf", fontSize = 9.sp)
            }
        }
    }

    // In landscape the soft keyboard leaves roughly a third of the window, so
    // the frame's title bar would take the space the result list needs. Drop it
    // (and the status line) while typing; Cancel still closes the dialog.
    val prefsConfig = LocalConfiguration.current
    val compactScriptSearch = focusScripts &&
        prefsConfig.orientation == Configuration.ORIENTATION_LANDSCAPE &&
        org.siril.android.ImeState.visible

    SirilDialogFrame(
        title = "Preferences",
        onClose = onClose,
        closeLabel = "Cancel",
        hideHeader = compactScriptSearch,
        actions = {
            TextButton(onClick = { downloadSelected() }, enabled = selected.isNotEmpty()) {
                Text("Add selected", fontSize = 11.sp)
            }
        }
    ) {
        if (focusScripts) {
            // The root layout already applies imePadding(), so the pane sits
            // above the keyboard: just keep the search field and the results.
            Column(Modifier.fillMaxSize()) {
                BasicTextField(
                    value = query,
                    onValueChange = { query = it },
                    singleLine = true,
                    textStyle = TextStyle(fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface),
                    modifier = Modifier.fillMaxWidth().height(34.dp)
                        .background(MaterialTheme.colorScheme.surface)
                        .border(1.dp, MaterialTheme.colorScheme.outline)
                        .padding(horizontal = 6.dp, vertical = 8.dp)
                )
                if (!compactScriptSearch) {
                    Text(status, fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Box(Modifier.weight(1f).fillMaxWidth()) {
                    ScrollableColumn(Modifier.fillMaxSize()) { ScriptRows() }
                }
            }
            return@SirilDialogFrame
        }
        ScrollableColumn(
            Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            if (focusScripts) {
                Text("Siril Scripts Repository", fontSize = 11.sp, fontWeight = FontWeight.Bold)
            } else {
                Text("Image view", fontSize = 11.sp, fontWeight = FontWeight.Bold)
                Row(
                    Modifier.clickable { onShowLayerTabsChanged(!showLayerTabs) },
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Checkbox(checked = showLayerTabs, onCheckedChange = onShowLayerTabsChanged)
                    Text("Show Red / Green / Blue / RGB layer tabs", fontSize = 11.sp)
                }
                Text(
                    "Hidden by default. Enable to switch between individual channels and the RGB composite.",
                    fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Row(
                    Modifier.clickable { onShowMiniHistogramChanged(!showMiniHistogram) },
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Checkbox(checked = showMiniHistogram, onCheckedChange = onShowMiniHistogramChanged)
                    Text("Show mini histogram over preview", fontSize = 11.sp)
                }
                Text(
                    "Lightroom-style RGB histogram in the top-left corner of the image. " +
                        "Hidden automatically while a stretch panel is open.",
                    fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Text("Siril Scripts Repository", fontSize = 11.sp, fontWeight = FontWeight.Bold)
                Row(
                    Modifier.clickable {
                        qtActivity = !qtActivity
                        prefsContext.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
                            .edit().putBoolean("qt_gui_activity", qtActivity).apply()
                    },
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Checkbox(checked = qtActivity, onCheckedChange = {
                        qtActivity = it
                        prefsContext.getSharedPreferences("siril_prefs", android.content.Context.MODE_PRIVATE)
                            .edit().putBoolean("qt_gui_activity", it).apply()
                    })
                    Text("Open script GUIs in a separate activity", fontSize = 10.sp)
                }
            }
            Row(
                Modifier.clickable { repoEnabled = !repoEnabled },
                verticalAlignment = Alignment.CenterVertically
            ) {
                Checkbox(checked = repoEnabled, onCheckedChange = { repoEnabled = it })
                Text("Enable siril-scripts online repository", fontSize = 10.sp)
            }
            BasicTextField(
                value = query,
                onValueChange = { query = it },
                singleLine = true,
                textStyle = TextStyle(fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface),
                modifier = Modifier.fillMaxWidth().height(30.dp)
                    .background(MaterialTheme.colorScheme.surface)
                    .border(1.dp, MaterialTheme.colorScheme.outline)
                    .padding(horizontal = 6.dp, vertical = 6.dp)
            )
            Text(status, fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Box(Modifier.fillMaxWidth().heightIn(max = 260.dp)) {
                ScrollableColumn(Modifier.fillMaxSize()) { ScriptRows() }
            }
        }
    }
}

@Composable
fun NotPortedDialog(title: String, onClose: () -> Unit) {
    SirilDialogFrame(title = title, onClose = onClose) {
        Text(
            "This dialog has not been ported to the Android UI yet. " +
                "The matching engine command can still be run from the console tab.",
            fontSize = 12.sp
        )
    }
}
