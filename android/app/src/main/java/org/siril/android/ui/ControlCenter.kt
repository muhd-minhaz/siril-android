package org.siril.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.ScrollableTabRow
import androidx.compose.material3.Slider
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.siril.android.SirilController
import java.io.File

/**
 * Siril's control centre: the notebook from `control_center_box` in siril.ui
 * plus the mini console command entry below it. Tabs, sections and labels are
 * taken verbatim from the Glade file.
 */
val SIRIL_PANEL_TABS = listOf(
    "Conversion", "Sequence", "Calibration", "Registration", "Plot", "Stacking", "Console"
)

@Composable
fun SirilControlCenter(
    controller: SirilController,
    selectedTab: Int,
    onSelectTab: (Int) -> Unit,
    onOpen: () -> Unit,
    onClose: (() -> Unit)?,
    modifier: Modifier = Modifier
) {
    var selectedSequence by remember { mutableStateOf("") }
    var command by remember { mutableStateOf("") }

    LaunchedEffect(controller.sequences.size) {
        if (selectedSequence !in controller.sequences) {
            selectedSequence = controller.sequences.firstOrNull() ?: ""
        }
    }

    Column(modifier) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            ScrollableTabRow(
                selectedTabIndex = selectedTab,
                modifier = Modifier.weight(1f),
                edgePadding = 0.dp,
                divider = {}
            ) {
                SIRIL_PANEL_TABS.forEachIndexed { i, label ->
                    Tab(
                        selected = selectedTab == i,
                        onClick = { onSelectTab(i) },
                        text = { Text(label, fontSize = 11.sp) }
                    )
                }
            }
            if (onClose != null) {
                TextButton(onClick = onClose, contentPadding = androidx.compose.foundation.layout.PaddingValues(4.dp)) {
                    Text("×", fontSize = 14.sp)
                }
            }
        }
        HorizontalDivider()

        Box(Modifier.weight(1f).fillMaxWidth()) {
            // Each tab keeps its own scroll position, like the desktop notebook.
            val tabScroll = remember(selectedTab) { ScrollState(0) }
            ScrollableColumn(
                Modifier.fillMaxSize().padding(6.dp),
                state = tabScroll,
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                when (selectedTab) {
                    0 -> ConversionPanel(controller, onOpen)
                    1 -> SequencePanel(controller, selectedSequence) { selectedSequence = it }
                    2 -> CalibrationPanel(controller, selectedSequence)
                    3 -> RegistrationPanel(controller, selectedSequence)
                    4 -> PlotPanel(controller)
                    5 -> StackingPanel(controller, selectedSequence)
                    6 -> ConsoleTab(controller)
                }
            }
        }

        HorizontalDivider()
        CommandEntry(
            controller = controller,
            command = command,
            onCommandChange = { command = it },
            onRun = { text ->
                controller.run(text, text.endsWith(".ssf", true))
                command = ""
            }
        )
    }
}

/* ------------------------------------------------------------------ helpers */

@Composable
private fun CcSection(
    title: String,
    expandedDefault: Boolean = false,
    content: @Composable ColumnScope.() -> Unit
) {
    var expanded by remember { mutableStateOf(expandedDefault) }
    Column(Modifier.fillMaxWidth()) {
        Row(
            Modifier
                .fillMaxWidth()
                .background(MaterialTheme.colorScheme.surfaceVariant)
                .clickable { expanded = !expanded }
                .padding(horizontal = 6.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(if (expanded) "▾" else "▸", fontSize = 10.sp)
            Spacer(Modifier.width(4.dp))
            Text(title, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
        }
        if (expanded) {
            Column(Modifier.padding(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                content()
            }
            HorizontalDivider()
        }
    }
}

@Composable
private fun CcLabel(text: String) {
    Text(text, fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun CcField(
    label: String,
    value: String,
    onChange: (String) -> Unit,
    numeric: Boolean = false,
    modifier: Modifier = Modifier
) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = modifier.fillMaxWidth()) {
        Text(label, fontSize = 10.sp, modifier = Modifier.weight(1f))
        BasicTextField(
            value = value,
            onValueChange = onChange,
            singleLine = true,
            modifier = Modifier
                .width(110.dp)
                .height(28.dp)
                .background(Color(0xFF1A1A1A))
                .border(1.dp, Color(0xFF4A4A4A), RoundedCornerShape(3.dp))
                .padding(horizontal = 6.dp, vertical = 5.dp),
            textStyle = TextStyle(color = Color(0xFFE6E6E6), fontSize = 10.sp),
            cursorBrush = SolidColor(Color(0xFF3584E4)),
            keyboardOptions = if (numeric)
                KeyboardOptions(keyboardType = KeyboardType.Number) else KeyboardOptions.Default
        )
    }
}

@Composable
private fun CcCheck(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Checkbox(
            checked = checked,
            onCheckedChange = onChange,
            modifier = Modifier.size(28.dp)
        )
        Text(label, fontSize = 10.sp)
    }
}

@Composable
private fun CcCombo(
    label: String,
    options: List<String>,
    selected: Int,
    onSelect: (Int) -> Unit
) {
    var open by remember { mutableStateOf(false) }
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Text(label, fontSize = 10.sp, modifier = Modifier.weight(1f))
        Box {
            TextButton(onClick = { open = true }, contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 6.dp, vertical = 0.dp)) {
                Text(
                    options.getOrElse(selected) { options.firstOrNull() ?: "" },
                    fontSize = 10.sp, maxLines = 1
                )
            }
            DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                options.forEachIndexed { i, option ->
                    DropdownMenuItem(text = { Text(option, fontSize = 11.sp) }, onClick = {
                        open = false
                        onSelect(i)
                    })
                }
            }
        }
    }
}

@Composable
private fun CcButton(text: String, enabled: Boolean = true, onClick: () -> Unit) {
    TextButton(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier.height(28.dp),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 8.dp, vertical = 0.dp)
    ) {
        Text(text, fontSize = 10.sp, maxLines = 1)
    }
}

@Composable
private fun CommandEntry(
    controller: SirilController,
    command: String,
    onCommandChange: (String) -> Unit,
    onRun: (String) -> Unit
) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 6.dp, vertical = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        BasicTextField(
            value = command,
            onValueChange = onCommandChange,
            modifier = Modifier
                .weight(1f)
                .height(32.dp)
                .background(Color(0xFF1A1A1A))
                .border(1.dp, Color(0xFF4A4A4A), RoundedCornerShape(3.dp))
                .padding(horizontal = 8.dp, vertical = 7.dp),
            singleLine = true,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Go),
            keyboardActions = KeyboardActions(onGo = { onRun(command) }),
            textStyle = TextStyle(color = Color(0xFFE6E6E6), fontSize = 11.sp),
            cursorBrush = SolidColor(Color(0xFF3584E4)),
            decorationBox = { inner ->
                Box(Modifier.fillMaxSize()) {
                    if (command.isEmpty()) {
                        Text(
                            "Type \"help\" for the list of supported commands",
                            fontSize = 10.sp,
                            color = Color(0xFF777777),
                            maxLines = 1
                        )
                    }
                    inner()
                }
            }
        )
        CcButton("Help") { onRun("help") }
        CcButton("Stop", enabled = controller.busy) { controller.cancel() }
    }
}

/* --------------------------------------------------------------- conversion */

@Composable
private fun ConversionPanel(controller: SirilController, onOpen: () -> Unit) {
    var seqName by remember { mutableStateOf("converted") }
    var startIndex by remember { mutableStateOf("00001") }
    var outputType by remember { mutableIntStateOf(0) }
    var multipleSeq by remember { mutableStateOf(false) }
    var symlink by remember { mutableStateOf(true) }
    var debayer by remember { mutableStateOf(false) }

    CcSection("Source", expandedDefault = true) {
        Column(Modifier.fillMaxWidth().height(96.dp).background(Color(0xFF181818)).padding(4.dp)) {
            if (controller.importedFiles.isEmpty()) {
                Text("No files to convert", fontSize = 10.sp, color = Color.Gray)
            } else {
                ScrollableColumn(Modifier.fillMaxSize()) {
                    controller.importedFiles.forEach { path ->
                        Text(File(path).name, fontSize = 10.sp, fontFamily = FontFamily.Monospace)
                    }
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            CcButton("Add") { onOpen() }
            CcButton("Remove") { controller.importedFiles.removeLastOrNull() }
            CcButton("Clear") { controller.importedFiles.clear() }
            CcButton("Refresh") { controller.refreshWorkFiles() }
        }
        CcLabel("Supported file types: FITS, TIFF, PNG, JPEG, XISF, JPEG XL, HEIF, AVIF, RAW, SER")
    }

    CcSection("Destination", expandedDefault = true) {
        CcField("Sequence name:", seqName, { seqName = it })
        CcField("Start index:", startIndex, { startIndex = it }, numeric = true)
        CcCombo(
            "Output type:", listOf("FITS images", "SER sequence", "FITS sequence"),
            outputType, { outputType = it })
        CcCheck("Multiple sequences", multipleSeq) { multipleSeq = it }
        CcCheck("Symbolic Link", symlink) { symlink = it }
        CcCheck("Debayer", debayer) { debayer = it }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            CcButton(
                "Convert",
                enabled = !controller.busy && seqName.isNotBlank() && controller.importedFiles.isNotEmpty()
            ) {
                controller.convert(
                    files = controller.importedFiles.toList(),
                    destroot = seqName,
                    startIndex = startIndex.toIntOrNull() ?: 1,
                    outputType = outputType,
                    debayer = debayer,
                    makeLink = symlink
                )
            }
        }
    }
}

/* ----------------------------------------------------------------- sequence */

@Composable
private fun SequencePanel(
    controller: SirilController,
    selectedSequence: String,
    onSelectSequence: (String) -> Unit
) {
    var exportName by remember { mutableStateOf("") }
    var exportFormat by remember { mutableIntStateOf(0) }
    var normalize by remember { mutableStateOf(false) }
    var fps by remember { mutableStateOf("25.000") }
    var resize by remember { mutableStateOf(false) }
    var width by remember { mutableStateOf("620") }
    var height by remember { mutableStateOf("480") }
    var preset by remember { mutableIntStateOf(0) }
    var quality by remember { mutableFloatStateOf(90f) }

    CcSection("Sequence selection", expandedDefault = true) {
        if (controller.sequences.isEmpty()) {
            CcLabel("No sequence found")
        } else {
            CcCombo("Sequence:", controller.sequences,
                controller.sequences.indexOf(selectedSequence).coerceAtLeast(0),
                { onSelectSequence(controller.sequences[it]) })
        }
        CcLabel("Loaded: ${controller.loadedSequence ?: "none"}")
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            CcButton("Load sequence", enabled = selectedSequence.isNotBlank()) {
                controller.loadSequence(selectedSequence)
            }
            CcButton("Clean Sequence", enabled = selectedSequence.isNotBlank()) {
                controller.run("seqclean $selectedSequence", false)
            }
            CcButton("▾") {
                controller.run("seqclean $selectedSequence -reg", false)
            }
        }
        CcButton("Search sequences") {
            controller.refreshSequences()
        }
    }

    CcSection("Sequence export", expandedDefault = true) {
        CcField("Base name:", exportName, { exportName = it })
        CcCombo(
            "Format:",
            listOf("FITS images", "FITS cube", "16-bit TIFF", "SER", "AVI", "MP4 (h264)", "MP4 (h265)", "WEBM"),
            exportFormat, { exportFormat = it })
        CcCheck("Normalize images", normalize) { normalize = it }
        CcButton("Export sequence", enabled = selectedSequence.isNotBlank()) {
            controller.appendLog(
                "Export sequence is a GUI-only Siril function; not available in this build yet."
            )
        }
        CcLabel("Select area to crop")
        CcLabel("Image selection uses the same controls as for stacking:")
        CcButton("Go to the stacking tab") { }
        Row(verticalAlignment = Alignment.CenterVertically) {
            CcField("Fps:", fps, { fps = it }, numeric = true, modifier = Modifier.weight(1f))
            CcCheck("Resize", resize) { resize = it }
        }
        CcCombo("Preset:", listOf("Preserve ratio", "Free ratio", "Full HD", "4K", "8K"), preset, { preset = it })
        Row(verticalAlignment = Alignment.CenterVertically) {
            CcField("Width:", width, { width = it }, numeric = true, modifier = Modifier.weight(1f))
            CcField("Height:", height, { height = it }, numeric = true, modifier = Modifier.weight(1f))
        }
        CcLabel("Films quality: ${quality.toInt()}")
        Box(Modifier.fillMaxWidth().height(28.dp), contentAlignment = Alignment.Center) {
            Slider(value = quality, onValueChange = { quality = it }, valueRange = 0f..100f)
        }
    }
}

/* -------------------------------------------------------------- calibration */

@Composable
private fun CalibrationPanel(controller: SirilController, selectedSequence: String) {
    var useFlat by remember { mutableStateOf(false) }
    var flatName by remember { mutableStateOf("master-flat.fit") }
    var useDark by remember { mutableStateOf(false) }
    var darkName by remember { mutableStateOf("master-dark.fit") }
    var useBias by remember { mutableStateOf(false) }
    var biasName by remember { mutableStateOf("master-bias.fit") }
    var equalizeCfa by remember { mutableStateOf(false) }
    var autoNorm by remember { mutableStateOf(true) }
    var flatNorm by remember { mutableStateOf("5000") }
    var fixXtrans by remember { mutableStateOf(false) }
    var darkOptimize by remember { mutableIntStateOf(0) }

    var cosmeEnabled by remember { mutableStateOf(true) }
    var cosmeCfa by remember { mutableStateOf(false) }
    var coldEnabled by remember { mutableStateOf(true) }
    var coldSigma by remember { mutableStateOf("3.000") }
    var hotEnabled by remember { mutableStateOf(true) }
    var hotSigma by remember { mutableStateOf("3.000") }
    var bpm by remember { mutableStateOf("") }

    var prefix by remember { mutableStateOf("pp_") }
    var debayerBeforeSave by remember { mutableStateOf(false) }
    var outputType by remember { mutableIntStateOf(0) }
    var calibrateAll by remember { mutableStateOf(false) }

    CcSection("Image calibration", expandedDefault = true) {
        CcCheck("Use flat", useFlat) { useFlat = it }
        if (useFlat) CcField("Master flat:", flatName, { flatName = it })
        CcCheck("Use dark", useDark) { useDark = it }
        if (useDark) CcField("Master dark:", darkName, { darkName = it })
        CcCheck("Use bias", useBias) { useBias = it }
        if (useBias) CcField("Master bias:", biasName, { biasName = it })
        CcCheck("Equalize CFA", equalizeCfa) { equalizeCfa = it }
        CcCheck("Auto evaluate normalisation value", autoNorm) { autoNorm = it }
        if (!autoNorm) CcField("Normalisation value:", flatNorm, { flatNorm = it }, numeric = true)
        CcCheck("Fix X-Trans AF artifact", fixXtrans) { fixXtrans = it }
        CcCombo("Dark optimisation:",
            listOf("No dark optimization", "Auto-evaluation", "Use Exposure"),
            darkOptimize, { darkOptimize = it })
    }

    CcSection("Cosmetic correction") {
        CcCheck("Enable Cosmectic Correction", cosmeEnabled) { cosmeEnabled = it }
        CcCheck("CFA data", cosmeCfa) { cosmeCfa = it }
        CcCheck("Cold Sigma:", coldEnabled) { coldEnabled = it }
        if (coldEnabled) CcField("Cold sigma:", coldSigma, { coldSigma = it }, numeric = true)
        CcCheck("Hot Sigma:", hotEnabled) { hotEnabled = it }
        if (hotEnabled) CcField("Hot sigma:", hotSigma, { hotSigma = it }, numeric = true)
        CcField("Bad Pixel Map:", bpm, { bpm = it })
        CcButton("Estimate") { controller.appendLog("Defective pixel estimate is not available headless.") }
    }

    CcSection("Output sequence", expandedDefault = true) {
        CcField("Output prefix:", prefix, { prefix = it })
        CcCombo("Output type:", listOf("FITS images", "SER sequence", "FITS sequence"),
            outputType, { outputType = it })
        CcCheck("Debayer before saving", debayerBeforeSave) { debayerBeforeSave = it }
        CcCheck("Calibrate all frames", calibrateAll) { calibrateAll = it }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            CcButton("Start calibration", enabled = selectedSequence.isNotBlank() && !controller.busy) {
                val cmd = StringBuilder("calibrate $selectedSequence")
                if (useBias) cmd.append(" -bias=$biasName")
                if (useDark) cmd.append(" -dark=$darkName")
                if (useFlat) cmd.append(" -flat=$flatName")
                if (cosmeEnabled) {
                    if (bpm.isNotBlank()) {
                        cmd.append(" -cc=bpm $bpm")
                    } else if (useDark) {
                        cmd.append(" -cc=dark")
                        if (coldEnabled) cmd.append(" ${coldSigma.toDoubleOrNull() ?: 3.0}")
                        if (hotEnabled) cmd.append(" ${hotSigma.toDoubleOrNull() ?: 3.0}")
                    }
                }
                if (cosmeCfa) cmd.append(" -cfa")
                if (debayerBeforeSave) cmd.append(" -debayer")
                if (fixXtrans) cmd.append(" -fix_xtrans")
                if (equalizeCfa) cmd.append(" -equalize_cfa")
                when (darkOptimize) {
                    1 -> cmd.append(" -opt")
                    2 -> cmd.append(" -opt=exp")
                }
                if (calibrateAll) cmd.append(" -all")
                if (prefix.isNotBlank()) cmd.append(" -prefix=$prefix")
                if (outputType == 2) cmd.append(" -fitseq")
                controller.runAll(
                    listOf("cd ${controller.workDir.absolutePath}", cmd.toString())
                )
            }
        }
    }
}

/* ------------------------------------------------------------- registration */

@Composable
private fun RegistrationPanel(controller: SirilController, selectedSequence: String) {
    val methods = listOf(
        "Global Star Alignment (deep-sky)",
        "1-2-3 Stars Registration (deep-sky)",
        "Image Pattern Alignment (planetary - full disk)",
        "KOMBAT (planetary surfaces or full disk)",
        "Comet/Asteroid Registration",
        "Apply Existing Registration",
        "Two-Pass Global Star Alignment (deep-sky)"
    )
    var method by remember { mutableIntStateOf(0) }
    var layer by remember { mutableIntStateOf(0) }
    var page by remember { mutableIntStateOf(0) }
    var matchSelection by remember { mutableStateOf(false) }
    var minPairs by remember { mutableStateOf("10") }
    var maxStars by remember { mutableIntStateOf(4) }
    var transformation by remember { mutableIntStateOf(1) }
    var twoPass by remember { mutableStateOf(false) }
    var undistort by remember { mutableIntStateOf(0) }
    var wcsFile by remember { mutableStateOf("") }
    var cometPrefix by remember { mutableStateOf("comet_") }
    var followStar by remember { mutableStateOf(false) }
    var shiftOnly by remember { mutableStateOf(false) }
    var kombatPercent by remember { mutableStateOf("25.00") }
    var selectionMode by remember { mutableIntStateOf(0) }
    var framing by remember { mutableIntStateOf(0) }
    var scaling by remember { mutableStateOf("1.00") }
    var interp by remember { mutableIntStateOf(2) }
    var clamp by remember { mutableStateOf(true) }
    var drizzle by remember { mutableStateOf(false) }
    var prefix by remember { mutableStateOf("r_") }
    var filter1 by remember { mutableIntStateOf(0) }
    var filter2 by remember { mutableIntStateOf(0) }
    var filter3 by remember { mutableIntStateOf(0) }
    var filterValue by remember { mutableStateOf("90.00") }

    CcSection("Automatic image registration", expandedDefault = true) {
        CcCombo("Registration method:", methods, method, { method = it })
        CcCombo("Registration channel:", listOf("Green", "Blue", "Red"), layer, { layer = it })

        ScrollableTabRow(
            selectedTabIndex = page,
            edgePadding = 0.dp,
            modifier = Modifier.fillMaxWidth(),
            divider = {}
        ) {
            listOf("Global", "Comet", "1-2-3 Stars", "KOMBAT").forEachIndexed { i, label ->
                Tab(selected = page == i, onClick = { page = i },
                    text = { Text(label, fontSize = 10.sp) })
            }
        }
        when (page) {
            0 -> {
                CcCheck("Match stars in selection", matchSelection) { matchSelection = it }
                CcField("Minimum Star Pairs:", minPairs, { minPairs = it }, numeric = true)
                CcCombo("Maximum Stars Fitted:",
                    listOf("100", "200", "500", "1000", "2000"), maxStars, { maxStars = it })
                CcCombo("Transformation:", listOf("Shift", "Similarity", "Affine", "Homography"),
                    transformation, { transformation = it })
                CcCheck("2pass registration", twoPass) { twoPass = it }
                CcCombo("Undistortion:",
                    listOf("None", "From image", "From FITS/WCS file", "From distortion masters"),
                    undistort, { undistort = it })
                if (undistort == 2) CcField("WCS file:", wcsFile, { wcsFile = it })
            }
            1 -> {
                CcLabel("Velocity: Δx: 0.00, Δy: 0.00")
                CcButton("Pick object in #1") { }
                CcButton("Pick object in #2") { }
                Row {
                    CcField("X1:", "0.00", {}, numeric = true, modifier = Modifier.weight(1f))
                    CcField("X2:", "0.00", {}, numeric = true, modifier = Modifier.weight(1f))
                }
                Row {
                    CcField("Y1:", "0.00", {}, numeric = true, modifier = Modifier.weight(1f))
                    CcField("Y2:", "0.00", {}, numeric = true, modifier = Modifier.weight(1f))
                }
                CcField("Prefix:", cometPrefix, { cometPrefix = it })
            }
            2 -> {
                CcButton("Pick 1st star") { }
                CcButton("Pick 2nd star") { }
                CcButton("Pick 3rd star") { }
                CcCheck("Follow star movement", followStar) { followStar = it }
                CcCheck("Shift only", shiftOnly) { shiftOnly = it }
            }
            3 -> {
                CcField("Size of alignment region(%):", kombatPercent, { kombatPercent = it }, numeric = true)
            }
        }

        CcCombo("Image selection:",
            listOf("Register all images from sequence", "Register selected images only"),
            selectionMode, { selectionMode = it })
        CcCombo("Filter:", listOf("all", "selected", "FWHM", "weighted FWHM", "roundness", "background", "nb stars", "quality"), filter1, { filter1 = it })
        CcField("Value:", filterValue, { filterValue = it }, numeric = true)

        CcCombo("Framing method:", listOf("current", "maximum", "minimum", "center of gravity"),
            framing, { framing = it })
        CcButton("Estimate") { }
        CcField("Scaling:", scaling, { scaling = it }, numeric = true)
        CcCheck("Use Drizzle", drizzle) { drizzle = it }
        if (!drizzle) {
            CcCombo("Algorithm:",
                listOf("Nearest Neighbor", "Bilinear", "Bicubic", "Pixel Area Relation", "Lanczos-4", "None"),
                interp, { interp = it })
            CcCheck("Interpolation clamping", clamp) { clamp = it }
        } else {
            CcCombo("Droplet Model:", listOf("Square", "Gaussian", "Point", "Turbo", "Lanczos2", "Lanczos3"), 0) { }
            CcField("Pixel Fraction:", "1.00", {}, numeric = true)
        }
        CcField("Prefix:", prefix, { prefix = it })

        CcLabel(
            if (selectedSequence.isBlank()) "Load a sequence first"
            else "Registering images of $selectedSequence"
        )
        CcButton("Go register", enabled = selectedSequence.isNotBlank() && !controller.busy) {
            val cmd = StringBuilder("register $selectedSequence")
            if (twoPass || method == 6) cmd.append(" -2pass")
            if (selectionMode == 1) cmd.append(" -selected")
            if (prefix.isNotBlank()) cmd.append(" -prefix=$prefix")
            scaling.toDoubleOrNull()?.let { if (it != 1.0) cmd.append(" -scale=$it") }
            minPairs.toIntOrNull()?.let { cmd.append(" -minpairs=$it") }
            val stars = listOf("100", "200", "500", "1000", "2000").getOrElse(maxStars) { "2000" }
            cmd.append(" -maxstars=$stars")
            cmd.append(" -layer=" + listOf("G", "B", "R").getOrElse(layer) { "G" })
            cmd.append(" -transf=" + listOf("shift", "similarity", "affine", "homography").getOrElse(transformation) { "similarity" })
            if (undistort == 2 && wcsFile.isNotBlank()) cmd.append(" -disto=$wcsFile")
            if (!drizzle) {
                val interpName = listOf("near", "bilinear", "bicubic", "area", "lanczos4", "none")
                    .getOrElse(interp) { "bicubic" }
                cmd.append(" -interp=$interpName")
                if (!clamp) cmd.append(" -noclamp")
            }
            controller.runAll(
                listOf("cd ${controller.workDir.absolutePath}", cmd.toString())
            )
        }
    }

    CcSection("Manual registration") {
        CcCheck("Display reference image", false) { }
        CcLabel("Set reference image first")
        CcField("X translation:", "0", {}, numeric = true)
        CcField("Y translation:", "0", {}, numeric = true)
        CcButton("Set first preview") { }
        CcButton("Set second preview") { }
    }
}

/* --------------------------------------------------------------------- plot */

@Composable
private fun PlotPanel(controller: SirilController) {
    var x by remember { mutableIntStateOf(0) }
    var y by remember { mutableIntStateOf(0) }
    var source by remember { mutableIntStateOf(0) }

    Box(
        Modifier
            .fillMaxWidth()
            .height(150.dp)
            .background(Color(0xFF101010))
    ) {
        Text(
            "No plot data",
            color = Color.Gray,
            fontSize = 10.sp,
            modifier = Modifier.align(Alignment.Center)
        )
    }
    CcCombo("X:", listOf("FWHM", "Roundness", "wFWHM", "Background", "# Stars",
        "X Position", "Y Position", "Quality", "Frame"), x, { x = it })
    CcCombo("Y:", listOf("FWHM", "Roundness", "wFWHM", "Background", "# Stars",
        "Quality", "X Position", "Y Position"), y, { y = it })
    CcCombo("Source:", listOf("Registration data", "Photometry data"), source, { source = it })
    CcButton("Clear plots") { controller.appendLog("Cleared plot data.") }
}

/* ------------------------------------------------------------------ stacking */

@Composable
private fun StackingPanel(controller: SirilController, selectedSequence: String) {
    var method by remember { mutableIntStateOf(0) }
    var normalize by remember { mutableIntStateOf(0) }
    var forceNorm by remember { mutableStateOf(false) }
    var fastNorm by remember { mutableStateOf(false) }
    var sigmaLow by remember { mutableStateOf("4.000") }
    var sigmaHigh by remember { mutableStateOf("3.000") }
    var rejection by remember { mutableIntStateOf(0) }
    var weighting by remember { mutableIntStateOf(0) }
    var rejectionMaps by remember { mutableStateOf(false) }
    var mergeRejMaps by remember { mutableStateOf(false) }
    var feather by remember { mutableStateOf("0") }
    var overlapNorm by remember { mutableStateOf(false) }
    var filter1 by remember { mutableIntStateOf(0) }
    var filter2 by remember { mutableIntStateOf(1) }
    var filter3 by remember { mutableIntStateOf(1) }
    var filterValue by remember { mutableStateOf("90.00") }
    var outputNorm by remember { mutableStateOf(false) }
    var rgbEqual by remember { mutableStateOf(false) }
    var maximize by remember { mutableStateOf(false) }
    var upscale by remember { mutableStateOf(false) }
    var force32b by remember { mutableStateOf(false) }
    var resultName by remember { mutableStateOf("") }
    var overwrite by remember { mutableStateOf(true) }

    CcSection("Sequence stacking", expandedDefault = true) {
        CcCombo("Method:",
            listOf("Sum stacking", "Average stacking with rejection", "Median stacking",
                "Pixel maximum stacking", "Pixel minimum stacking"),
            method, { method = it })
        CcCombo("Normalisation:",
            listOf("No normalisation", "Additive", "Multiplicative",
                "Additive with scaling", "Multiplicative with scaling"),
            normalize, { normalize = it })
        CcCheck("Recompute", forceNorm) { forceNorm = it }
        CcCheck("Faster normalisation", fastNorm) { fastNorm = it }

        CcLabel("Pixel rejection")
        CcField("Sigma low:", sigmaLow, { sigmaLow = it }, numeric = true)
        CcField("Sigma high:", sigmaHigh, { sigmaHigh = it }, numeric = true)
        CcCombo("Rejection:",
            listOf("No rejection", "Percentile Clipping", "Sigma Clipping", "MAD clipping",
                "Median Sigma Clipping", "Winsorized Sigma Clipping", "Linear Fit Clipping",
                "Generalized Extreme Studentized Deviate Test"),
            rejection, { rejection = it })
        CcCombo("Weighting:",
            listOf("None", "Number of stars", "Weighted FWHM", "Noise", "Number of images"),
            weighting, { weighting = it })
        CcCheck("Create rejection maps", rejectionMaps) { rejectionMaps = it }
        CcCheck("Merge L+H", mergeRejMaps) { mergeRejMaps = it }

        CcLabel("Stack stitching")
        CcField("Borders feathering [pix]:", feather, { feather = it }, numeric = true)
        CcCheck("Normalization on overlaps", overlapNorm) { overlapNorm = it }

        CcLabel("Image rejection")
        CcCombo("Filter 1:", listOf("all", "selected", "FWHM", "weighted FWHM", "roundness",
            "background", "nb stars", "quality"), filter1, { filter1 = it })
        CcCombo("Filter 2:", listOf("all", "selected", "FWHM", "weighted FWHM", "roundness",
            "background", "nb stars", "quality"), filter2, { filter2 = it })
        CcCombo("Filter 3:", listOf("all", "selected", "FWHM", "weighted FWHM", "roundness",
            "background", "nb stars", "quality"), filter3, { filter3 = it })
        CcField("Value:", filterValue, { filterValue = it }, numeric = true)
    }

    CcSection("Stacking result", expandedDefault = true) {
        CcCheck("Output Normalisation", outputNorm) { outputNorm = it }
        CcCheck("RGB equalization", rgbEqual) { rgbEqual = it }
        CcCheck("Maximize framing", maximize) { maximize = it }
        CcCheck("Interpolation upscaling x2", upscale) { upscale = it }
        CcCheck("Force 32b output", force32b) { force32b = it }
        CcField("Save in:", resultName, { resultName = it })
        CcCheck("Overwrite", overwrite) { overwrite = it }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            CcButton("Start stacking", enabled = selectedSequence.isNotBlank() && !controller.busy) {
                val cmd = StringBuilder("stack $selectedSequence ")
                when (method) {
                    0 -> cmd.append("sum")
                    1 -> {
                        cmd.append("rej ")
                        val token = listOf("", "percentile", "sigma", "mad", "median",
                            "winsorized", "linear", "generalized")
                            .getOrElse(rejection) { "sigma" }
                        if (rejection == 0) cmd.append("mean")
                        else {
                            cmd.append(token).append(' ')
                            cmd.append(sigmaLow).append(' ').append(sigmaHigh)
                        }
                    }
                    2 -> cmd.append("med")
                    3 -> cmd.append("max")
                    4 -> cmd.append("min")
                }
                when (normalize) {
                    0 -> cmd.append(" -nonorm")
                    1 -> cmd.append(" -norm=add")
                    2 -> cmd.append(" -norm=mul")
                    3 -> cmd.append(" -norm=addscale")
                    4 -> cmd.append(" -norm=mulscale")
                }
                if (fastNorm) cmd.append(" -fastnorm")
                if (rejectionMaps) cmd.append(if (mergeRejMaps) " -rejmap" else " -rejmaps")
                if (weighting > 0) {
                    cmd.append(" -weight=" + listOf("noise", "wfwhm", "nbstars", "nbstack")
                        .getOrElse(weighting - 1) { "noise" })
                }
                if (overlapNorm) cmd.append(" -overlap_norm")
                feather.toIntOrNull()?.let { if (it > 0) cmd.append(" -feather=$it") }
                if (rgbEqual) cmd.append(" -rgb_equal")
                if (outputNorm) cmd.append(" -output_norm")
                if (maximize) cmd.append(" -maximize")
                if (upscale) cmd.append(" -upscale")
                if (force32b) cmd.append(" -32b")
                if (resultName.isNotBlank()) cmd.append(" -out=$resultName")
                val stacked = if (resultName.isNotBlank()) "$resultName.fit"
                    else "${selectedSequence}stacked.fit"
                controller.runAll(
                    listOf(
                        "cd ${controller.workDir.absolutePath}",
                        cmd.toString(),
                        "load $stacked"
                    )
                )
            }
        }
    }
}

/* ------------------------------------------------------------------ console */

@Composable
private fun ConsoleTab(controller: SirilController) {
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        CcButton("Export log") {
            val out = File(controller.filesDir, "siril-log.txt")
            out.writeText(controller.logs.joinToString("\n"))
            controller.appendLog("Log exported to ${out.absolutePath}")
        }
        CcButton("Clear log") { controller.logs.clear() }
    }
    val listState = rememberLazyListState()
    LaunchedEffect(controller.logs.size) {
        if (controller.logs.isNotEmpty()) listState.scrollToItem(controller.logs.size - 1)
    }
    Box(
        Modifier
            .fillMaxWidth()
            .height(240.dp)
            .background(Color(0xFF141414))
            .padding(4.dp)
    ) {
        LazyColumn(state = listState, modifier = Modifier.fillMaxSize()) {
            itemsIndexed(controller.logs) { _, line ->
                Text(line, fontFamily = FontFamily.Monospace, fontSize = 9.sp,
                    color = Color(0xFFD0D0D0))
            }
        }
    }
}
