package org.siril.android.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import kotlinx.coroutines.launch
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import org.siril.android.SirilController
import kotlin.math.abs
import kotlin.math.expm1
import kotlin.math.max
import kotlin.math.min

/* ------------------------------------------------------------------------- */
/* Small widgets shared by the post-processing dialogs.                      */
/* ------------------------------------------------------------------------- */

@Composable
private fun ParamSlider(
    label: String,
    value: Float,
    valueText: String,
    range: ClosedFloatingPointRange<Float>,
    labelWidth: Dp = 96.dp,
    onChange: (Float) -> Unit
) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, fontSize = 11.sp, modifier = Modifier.width(labelWidth))
        CompactSlider(
            value = value,
            onValueChange = onChange,
            valueRange = range,
            modifier = Modifier.weight(1f)
        )
        Text(
            valueText, fontSize = 11.sp, fontFamily = FontFamily.Monospace,
            textAlign = TextAlign.End, modifier = Modifier.width(58.dp)
        )
    }
}

@Composable
private fun DialogCheck(
    label: String,
    checked: Boolean,
    onChange: (Boolean) -> Unit
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier.clickable { onChange(!checked) }
    ) {
        Checkbox(checked = checked, onCheckedChange = onChange, modifier = Modifier.size(24.dp))
        Text(label, fontSize = 10.sp)
    }
}

@Composable
private fun ChoiceRow(
    label: String,
    options: List<String>,
    index: Int,
    width: Dp = 140.dp,
    onSelect: (Int) -> Unit
) {
    // All picker rows use a real dropdown instead of cycling through the
    // options with a click (matching the desktop combo boxes).
    var expanded by remember { mutableStateOf(false) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(label, fontSize = 11.sp, modifier = Modifier.width(96.dp))
        Box(
            Modifier.width(width).height(28.dp)
                .background(MaterialTheme.colorScheme.surfaceVariant)
                .border(1.dp, MaterialTheme.colorScheme.outline)
                .clickable { expanded = true },
            contentAlignment = Alignment.Center
        ) {
            Row(
                Modifier.fillMaxSize().padding(horizontal = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(
                    options.getOrElse(index) { "" }, fontSize = 10.sp,
                    maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis
                )
                Text("\u25be", fontSize = 10.sp)
            }
            DropdownMenu(
                expanded = expanded,
                onDismissRequest = { expanded = false }
            ) {
                options.forEachIndexed { i, option ->
                    DropdownMenuItem(
                        text = { Text(option, fontSize = 11.sp) },
                        onClick = { onSelect(i); expanded = false }
                    )
                }
            }
        }
    }
}

@Composable
private fun ChannelButton(label: String, enabled: Boolean, tint: Color, onClick: () -> Unit) {
    Box(
        Modifier.size(28.dp)
            .background(
                if (enabled) MaterialTheme.colorScheme.surfaceVariant
                else MaterialTheme.colorScheme.surface
            )
            .border(1.dp, MaterialTheme.colorScheme.outline)
            .clickable { onClick() },
        contentAlignment = Alignment.Center
    ) {
        Canvas(Modifier.size(14.dp)) {
            drawCircle(tint.copy(alpha = if (enabled) 1f else 0.25f))
        }
    }
}

@Composable
private fun ChannelChecks(
    red: Boolean,
    green: Boolean,
    blue: Boolean,
    onRed: (Boolean) -> Unit,
    onGreen: (Boolean) -> Unit,
    onBlue: (Boolean) -> Unit
) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Text("Channels", fontSize = 10.sp, modifier = Modifier.width(58.dp))
        ChannelButton("R", red, Color(0xFFFF3030)) { onRed(!red) }
        ChannelButton("G", green, Color(0xFF30D030)) { onGreen(!green) }
        ChannelButton("B", blue, Color(0xFF4080FF)) { onBlue(!blue) }
    }
}

private fun channelSuffix(r: Boolean, g: Boolean, b: Boolean): String = when {
    r && g && b -> ""
    r && g -> " RG"
    r && b -> " RB"
    g && b -> " GB"
    r -> " R"
    g -> " G"
    b -> " B"
    else -> ""
}

@Composable
private fun PreviewCheck(checked: Boolean, onChange: (Boolean) -> Unit) {
    DialogCheck("Preview", checked, onChange)
}

/** Scrollable dialog body used by every processing dialog. */
@Composable
private fun DialogBody(content: @Composable () -> Unit) {
    ScrollableColumn(
        Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(4.dp)
    ) { content() }
}

@Composable
private fun SpinParam(
    label: String,
    valueText: String,
    onDec: () -> Unit,
    onInc: () -> Unit,
    slider: @Composable () -> Unit,
    trailing: (@Composable () -> Unit)? = null
) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, fontSize = 11.sp, modifier = Modifier.weight(1f))
        StepButton("\u2212", onDec)
        Text(
            valueText, fontSize = 11.sp, fontFamily = FontFamily.Monospace,
            textAlign = TextAlign.Center, modifier = Modifier.width(52.dp)
        )
        StepButton("+", onInc)
        if (trailing != null) {
            Spacer(Modifier.width(6.dp))
            trailing()
        }
    }
    slider()
}

@Composable
private fun StepButton(symbol: String, onClick: () -> Unit) {
    Box(
        Modifier.size(width = 28.dp, height = 24.dp)
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .border(1.dp, MaterialTheme.colorScheme.outline)
            .clickable { onClick() },
        contentAlignment = Alignment.Center
    ) { Text(symbol, fontSize = 13.sp) }
}
@Composable
private fun SectionLabel(text: String) {
    Text(
        text, fontSize = 11.sp, fontWeight = FontWeight.Bold,
        modifier = Modifier.padding(top = 4.dp)
    )
}

/** Single-line text input used for file names and numeric matrices. */
@Composable
private fun ParamField(
    label: String,
    value: String,
    labelWidth: Dp = 96.dp,
    onChange: (String) -> Unit
) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, fontSize = 11.sp, modifier = Modifier.width(labelWidth))
        BasicTextField(
            value = value,
            onValueChange = onChange,
            singleLine = true,
            textStyle = TextStyle(fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface),
            modifier = Modifier.weight(1f).height(28.dp)
                .background(MaterialTheme.colorScheme.surface)
                .border(1.dp, MaterialTheme.colorScheme.outline)
                .padding(horizontal = 6.dp, vertical = 6.dp)
        )
    }
}

/* ------------------------------------------------------------------------- */
/* Histogram Transformation (MTF)                                            */
/* ------------------------------------------------------------------------- */

/** Siril-style transfer-curve graph used by the stretch dialogs. */
@Composable
private fun StretchGraph(
    curve: List<Pair<Float, Float>>,
    histogram: IntArray? = null,
    modifier: Modifier = Modifier,
    transfer: FloatArray? = null
) {
    Canvas(modifier.clip(androidx.compose.ui.graphics.RectangleShape)) {
        val w = size.width
        val h = size.height
        drawRect(Color(0xFF050505))
        val grid = Color(0xFF333333)
        for (i in 1..3) {
            val x = w * i / 4f
            val y = h * i / 4f
            drawLine(grid, androidx.compose.ui.geometry.Offset(x, 0f), androidx.compose.ui.geometry.Offset(x, h), 1f)
            drawLine(grid, androidx.compose.ui.geometry.Offset(0f, y), androidx.compose.ui.geometry.Offset(w, y), 1f)
        }
        if (histogram != null && histogram.size >= 768) {
            var maxCount = 1
            for (i in histogram.indices) if (histogram[i] > maxCount) maxCount = histogram[i]
            val layerColors = listOf(
                Color(0xFFFF4040), Color(0xFF40FF40), Color(0xFF6090FF)
            )
            for (l in 0..2) {
                val path = Path()
                for (i in 0..255) {
                    val x = i / 255f * w
                    val y = h - (histogram[l * 256 + i].toFloat() / maxCount) * h * 0.82f
                    if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
                }
                drawPath(path, layerColors[l].copy(alpha = 0.85f), style = Stroke(1.5f))
            }
        }
        if (transfer != null && transfer.size >= 2) {
            // Dense samples of Siril's own transfer function (MTF / GHT).
            val path = Path()
            for (i in transfer.indices) {
                val x = i / (transfer.size - 1f) * w
                val y = h - transfer[i].coerceIn(0f, 1f) * h
                if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
            }
            drawPath(path, Color(0xFFFF8C00), style = Stroke(2.5f))
        } else if (curve.size >= 2) {
            val path = Path()
            path.smoothThrough(curve.map { (x, y) ->
                androidx.compose.ui.geometry.Offset(x * w, h - y.coerceIn(0f, 1f) * h)
            })
            drawPath(path, Color(0xFFFF8C00), style = Stroke(2.5f))
        }
    }
}

@Composable
fun HistogramDialog(controller: SirilController, onClose: () -> Unit) {
    var shadows by remember { mutableFloatStateOf(0f) }
    var midtones by remember { mutableFloatStateOf(0.5f) }
    var highlights by remember { mutableFloatStateOf(1f) }
    var red by remember { mutableStateOf(true) }
    var green by remember { mutableStateOf(true) }
    var blue by remember { mutableStateOf(true) }
    var livePreview by remember { mutableStateOf(true) }
    var clipMode by remember { mutableIntStateOf(2) }
    var ready by remember { mutableStateOf(false) }
    var transfer by remember { mutableStateOf<FloatArray?>(null) }
    val scope = rememberCoroutineScope()

    /** Same as the gear button in Siril's desktop histogram dialog: fill the
     *  sliders with the auto-stretch parameters of the original image. Apply
     *  then writes those values into the actual image via `mtf`. */
    fun autoStretch() {
        scope.launch {
            val p = controller.autostretchParams()
            if (p != null && p.size >= 3) {
                shadows = p[0].coerceIn(0f, 0.9f)
                midtones = p[1].coerceIn(0.001f, 0.999f)
                highlights = p[2].coerceIn(0.001f, 1f)
            } else {
                controller.appendLog("ERROR: autostretch computation failed")
            }
        }
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            controller.updateMtfPreview(shadows, midtones, highlights, red, green, blue)
        }
    }
    LaunchedEffect(ready, shadows, midtones, highlights, red, green, blue, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(60)
        if (livePreview) controller.updateMtfPreview(shadows, midtones, highlights, red, green, blue)
        else controller.restorePreview()
    }
    // Siril's own MTF transfer function, sampled exactly like the GTK dialog.
    LaunchedEffect(shadows, midtones, highlights) {
        transfer = org.siril.android.NativeBridge.mtfCurve(midtones, shadows, highlights, 129)
    }

    fun command(): String =
        "mtf %.5f %.5f %.5f%s".format(
            shadows.coerceIn(0f, 0.99f),
            midtones.coerceIn(0.001f, 0.999f),
            highlights.coerceIn(0.001f, 1f),
            channelSuffix(red, green, blue)
        )

    SirilDialogFrame(
        title = "Histogram Transformation",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                shadows = 0f; midtones = 0.5f; highlights = 1f
                red = true; green = true; blue = true
            }) { Text("Reset", fontSize = 11.sp) }
            TextButton(onClick = onClose) { Text("Close", fontSize = 11.sp) }
            TextButton(onClick = {
                controller.applyAndKeep(command(), onComplete = {
                    shadows = 0f; midtones = 0.5f; highlights = 1f
                    red = true; green = true; blue = true
                })
            }) {
                Text("Apply", fontSize = 11.sp)
            }
        }
    ) {
        Row(Modifier.fillMaxWidth()) {
            // Histogram stays fixed; only the slider column scrolls.
            Column(
                Modifier.weight(0.5f),
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                StretchGraph(
                    listOf(
                        0f to 0f,
                        shadows.coerceIn(0f, 0.98f) to 0f,
                        midtones.coerceIn(0.01f, 0.99f) to 0.5f,
                        highlights.coerceIn(0.02f, 1f) to 1f,
                        1f to 1f
                    ),
                    controller.histogram,
                    Modifier.fillMaxWidth().height(140.dp)
                        .background(Color(0xFF050505)).border(1.dp, MaterialTheme.colorScheme.outline),
                    transfer
                )
                ChannelChecks(red, green, blue, { red = it }, { green = it }, { blue = it })
                PreviewCheck(livePreview) { livePreview = it }
            }
            ScrollableColumn(
                Modifier.weight(0.5f).fillMaxHeight().padding(start = 6.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp)
            ) {
                // Desktop Siril's AutoStretch gear above the shadow/highlight
                // values: computes MTF values from the untouched image.
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        Modifier.size(26.dp)
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .border(1.dp, MaterialTheme.colorScheme.outline)
                            .clickable { autoStretch() },
                        contentAlignment = Alignment.Center
                    ) { Text("\u2699", fontSize = 16.sp) }
                    Text(
                        "AutoStretch", fontSize = 10.sp,
                        modifier = Modifier.padding(start = 6.dp)
                    )
                }
                SpinParam(
                    "Shadows", "%.5f".format(shadows),
                    onDec = { shadows = (shadows - 0.01f).coerceIn(0f, 0.9f) },
                    onInc = { shadows = (shadows + 0.01f).coerceIn(0f, 0.9f) },
                    slider = { CompactSlider(shadows, { shadows = it }, 0f..0.9f, Modifier.fillMaxWidth()) })
                SpinParam(
                    "Midtones", "%.4f".format(midtones),
                    onDec = { midtones = (midtones - 0.01f).coerceIn(0.01f, 0.99f) },
                    onInc = { midtones = (midtones + 0.01f).coerceIn(0.01f, 0.99f) },
                    slider = { CompactSlider(midtones, { midtones = it }, 0.01f..0.99f, Modifier.fillMaxWidth()) })
                SpinParam(
                    "Highlights", "%.4f".format(highlights),
                    onDec = { highlights = (highlights - 0.01f).coerceIn(0.01f, 1f) },
                    onInc = { highlights = (highlights + 0.01f).coerceIn(0.01f, 1f) },
                    slider = { CompactSlider(highlights, { highlights = it }, 0.01f..1f, Modifier.fillMaxWidth()) })
            }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Generalised Hyperbolic Stretch                                            */
/* ------------------------------------------------------------------------- */

@Composable
fun GhtDialog(controller: SirilController, onClose: () -> Unit) {
    val stretchTypes = listOf(
        "Normal", "Inverse", "Modified Asinh", "Inverse Mod. Asinh",
        "Linear stretch (BP shift)"
    )
    val colourModels = listOf("Independent", "Human Luminance", "Even Luminance", "Saturation")
    var stretchType by remember { mutableIntStateOf(0) }
    var colourModel by remember { mutableIntStateOf(0) }
    var d by remember { mutableFloatStateOf(0.0001f) }   // log space, like the GUI spin button
    var b by remember { mutableFloatStateOf(0f) }
    var lp by remember { mutableFloatStateOf(0f) }
    var sp by remember { mutableFloatStateOf(0.0f) }
    var hp by remember { mutableFloatStateOf(1f) }
    var bp by remember { mutableFloatStateOf(0f) }
    var red by remember { mutableStateOf(true) }
    var green by remember { mutableStateOf(true) }
    var blue by remember { mutableStateOf(true) }
    var livePreview by remember { mutableStateOf(true) }
    var logScale by remember { mutableStateOf(false) }
    var clipMode by remember { mutableIntStateOf(2) }
    var ready by remember { mutableStateOf(false) }
    var transfer by remember { mutableStateOf<FloatArray?>(null) }

    suspend fun pushPreview(): Boolean {
        // d is the log-space amount shown in the spin field; the engine takes
        // the actual stretch factor expm1(d), just like desktop Siril.
        return controller.updateGhtPreview(
            b, expm1(d).toFloat(), min(lp, sp), sp, max(hp, sp), bp,
            stretchType, colourModel, clipMode, red, green, blue
        )
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            pushPreview()
        }
    }
    LaunchedEffect(ready, d, b, lp, sp, hp, bp, stretchType, colourModel, clipMode,
        red, green, blue, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(60)
        if (livePreview) pushPreview() else controller.restorePreview()
    }
    // Draw Siril's real GHS transfer function so the orange curve reacts to
    // every parameter exactly as in the desktop histogram dialog.
    LaunchedEffect(stretchType, d, b, lp, sp, hp, bp) {
        transfer = org.siril.android.NativeBridge.ghtCurve(
            stretchType, b, expm1(d).toFloat(), lp, sp, hp, bp, 129
        )
    }

    fun command(): String {
        val channels = if (colourModel == 3) "" else channelSuffix(red, green, blue)
        val head = when (stretchType) {
            1 -> "invght"
            2 -> "modasinh"
            3 -> "invmodasinh"
            4 -> "linstretch"
            else -> "ght"
        }
        val args = StringBuilder(head)
        if (stretchType == 4) {
            args.append(" -BP=%.5f".format(bp))
        } else {
            // The spin holds the log amount. The preview converts with expm1;
            // the CLI does the same conversion inside process_ght_args(), so
            // the command must receive the raw log amount (expm1 here would
            // stretch the image a second time on Apply).
            args.append(" -D=%.5f".format(d))
            if (stretchType <= 1) args.append(" -B=%.4f".format(b))
            args.append(" -LP=%.5f -SP=%.5f -HP=%.5f".format(min(lp, sp), sp, max(hp, sp)))
        }
        args.append(" -clipmode=").append(if (clipMode == 2) "rgbblend" else "clip")
        // linstretch only accepts -BP, -sat, -clipmode, channels and -prefix;
        // -independent/-human/-even would make the CLI reject the command.
        if (stretchType != 4) {
            when (colourModel) {
                1 -> args.append(" -human")
                2 -> args.append(" -even")
                3 -> args.append(" -sat")
                else -> args.append(" -independent")
            }
        }
        args.append(channels)
        return args.toString()
    }

    SirilDialogFrame(
        title = "Generalised Hyperbolic Stretch",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                stretchType = 0; colourModel = 0; d = 0.0001f; b = 0f
                lp = 0f; sp = 0f; hp = 1f; bp = 0f
                red = true; green = true; blue = true
            }) { Text("Reset", fontSize = 11.sp) }
            TextButton(onClick = onClose) { Text("Close", fontSize = 11.sp) }
            TextButton(onClick = {
                controller.applyAndKeep(command(), onComplete = {
                    stretchType = 0; colourModel = 0; d = 0.0001f; b = 0f
                    lp = 0f; sp = 0f; hp = 1f; bp = 0f
                    red = true; green = true; blue = true
                    clipMode = 2; logScale = false
                })
            }) {
                Text("Apply", fontSize = 11.sp)
            }
        }
    ) {
            Row(Modifier.fillMaxWidth()) {
                Column(
                    Modifier.weight(0.5f),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    StretchGraph(
                        emptyList(),
                        controller.histogram,
                        Modifier.fillMaxWidth().height(140.dp)
                            .background(Color(0xFF050505)).border(1.dp, MaterialTheme.colorScheme.outline),
                        transfer
                    )
                    ChannelChecks(red, green, blue, { red = it }, { green = it }, { blue = it })
                    DialogCheck("Logarithmic scale", logScale) { logScale = it }
                    PreviewCheck(livePreview) { livePreview = it }
                }
            ScrollableColumn(
                Modifier.weight(0.5f).fillMaxHeight().padding(start = 6.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp)
                ) {
                    SectionLabel("Type of stretch")
                    ChoiceRow("Method", stretchTypes, stretchType) { stretchType = it }
                    ChoiceRow("Colour model", colourModels, colourModel) { colourModel = it }
                    SectionLabel("Stretch Parameters")
                    // Desktop Siril shows only the black-point control in the
                    // "Linear stretch (BP shift)" mode.
                    if (stretchType != 4) {
                        SpinParam(
                            "Stretch factor", "%.3f".format(d),
                            onDec = { d = (d - 0.1f).coerceIn(0.0001f, 5f) },
                            onInc = { d = (d + 0.1f).coerceIn(0.0001f, 5f) },
                            slider = { CompactSlider(d, { d = it }, 0.0001f..5f, Modifier.fillMaxWidth()) })
                    }
                    if (stretchType <= 1) {
                        SpinParam(
                            "Local intensity (b)", "%.3f".format(b),
                            onDec = { b = (b - 0.1f).coerceIn(0f, 15f) },
                            onInc = { b = (b + 0.1f).coerceIn(0f, 15f) },
                            slider = { CompactSlider(b, { b = it }, 0f..15f, Modifier.fillMaxWidth()) })
                    }
                    if (stretchType == 4) {
                        SpinParam(
                            "Black point (BP)", "%.5f".format(bp),
                            onDec = { bp = (bp - 0.01f).coerceIn(0f, 1f) },
                            onInc = { bp = (bp + 0.01f).coerceIn(0f, 1f) },
                            slider = { CompactSlider(bp, { bp = it }, 0f..1f, Modifier.fillMaxWidth()) })
                    } else {
                        SpinParam(
                            "Symmetry point (SP)", "%.5f".format(sp),
                            onDec = { sp = (sp - 0.01f).coerceIn(0f, 1f) },
                            onInc = { sp = (sp + 0.01f).coerceIn(0f, 1f) },
                            slider = { CompactSlider(sp, { sp = it }, 0f..1f, Modifier.fillMaxWidth()) })
                        SpinParam(
                            "Shadow point (LP)", "%.5f".format(lp),
                            onDec = { lp = (lp - 0.01f).coerceIn(0f, 1f) },
                            onInc = { lp = (lp + 0.01f).coerceIn(0f, 1f) },
                            slider = { CompactSlider(lp, { lp = it }, 0f..1f, Modifier.fillMaxWidth()) })
                        SpinParam(
                            "Highlight point (HP)", "%.5f".format(hp),
                            onDec = { hp = (hp - 0.01f).coerceIn(0f, 1f) },
                            onInc = { hp = (hp + 0.01f).coerceIn(0f, 1f) },
                            slider = { CompactSlider(hp, { hp = it }, 0f..1f, Modifier.fillMaxWidth()) })
                    }
                    ChoiceRow("Clip mode", listOf("RGB Blend", "No Clipping"), if (clipMode == 2) 0 else 1) {
                        clipMode = if (it == 0) 2 else 0
                    }
                }
            }
    }
}

/* ------------------------------------------------------------------------- */
/* Curves                                                                    */
/* ------------------------------------------------------------------------- */

@Composable
fun CurvesDialog(controller: SirilController, onClose: () -> Unit) {
    val algorithms = listOf("Cubic Spline", "Linear")
    val points = remember {
        mutableStateListOf(Offset(0f, 1f), Offset(1f, 0f))
    }
    var algorithm by remember { mutableIntStateOf(0) }
    var red by remember { mutableStateOf(true) }
    var green by remember { mutableStateOf(true) }
    var blue by remember { mutableStateOf(true) }
    var livePreview by remember { mutableStateOf(true) }
    var ready by remember { mutableStateOf(false) }
    var canvasSize by remember { mutableStateOf(IntSize.Zero) }
    var activePoint by remember { mutableIntStateOf(-1) }

    fun xs() = DoubleArray(points.size) { points[it].x.toDouble() }
    fun ys() = DoubleArray(points.size) { 1.0 - points[it].y.toDouble() }

    suspend fun pushPreview() {
        if (points.size < 2) return
        controller.updateCurvePreview(xs(), ys(), algorithm, red, green, blue)
    }

    // The curve editor works in graph space (x right, y up); Android y grows
    // downwards, so points store 1 - graphY.
    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            pushPreview()
        }
    }
    LaunchedEffect(ready, points.toList(), algorithm, red, green, blue, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(80)
        if (livePreview) pushPreview() else controller.restorePreview()
    }

    fun normalized(p: Offset): Offset {
        if (canvasSize.width <= 0 || canvasSize.height <= 0) return Offset(0f, 0f)
        return Offset(
            (p.x / canvasSize.width).coerceIn(0f, 1f),
            (p.y / canvasSize.height).coerceIn(0f, 1f)
        )
    }

    fun nearest(n: Offset): Int {
        var best = -1
        var bestDist = 0.14f
        points.forEachIndexed { i, p ->
            val d = max(abs(p.x - n.x), abs(p.y - n.y))
            if (d < bestDist) { bestDist = d; best = i }
        }
        return best
    }

    fun addPoint(n: Offset) {
        if (points.any { abs(it.x - n.x) < 0.01f }) return
        points.add(n)
        points.sortBy { it.x }
    }

    fun movePoint(index: Int, n: Offset) {
        if (index <= 0 || index >= points.size - 1) return
        val lo = points[index - 1].x + 0.002f
        val hi = points[index + 1].x - 0.002f
        points[index] = Offset(n.x.coerceIn(lo, hi), n.y.coerceIn(0f, 1f))
    }

    SirilDialogFrame(
        title = "Curves Transformation",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                points.clear()
                points.add(Offset(0f, 1f)); points.add(Offset(1f, 0f))
                algorithm = 0; red = true; green = true; blue = true
            }) { Text("Reset", fontSize = 11.sp) }
            TextButton(onClick = {
                if (points.size >= 2) {
                    controller.commitCurveAndKeep(
                        xs(), ys(), algorithm, red, green, blue,
                        onComplete = {
                            points.clear()
                            points.add(Offset(0f, 1f)); points.add(Offset(1f, 0f))
                            algorithm = 0; red = true; green = true; blue = true
                        }
                    )
                }
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                // Keep the editor square but never taller than the dialog body,
                // otherwise fillMaxWidth wins and the graph gets clipped.
                val side = minOf(maxWidth, 232.dp)
                Box(
                    Modifier.size(side).align(Alignment.Center)
                        .background(Color(0xFF101010))
                    .border(1.dp, MaterialTheme.colorScheme.outline)
                    .onSizeChanged { canvasSize = it }
                    .pointerInput(points.size) {
                        detectTapGestures(
                            onTap = { addPoint(normalized(it)) },
                            onDoubleTap = { pos ->
                                val i = nearest(normalized(pos))
                                if (i > 0 && i < points.size - 1) points.removeAt(i)
                            }
                        )
                    }
                    .pointerInput(points.size) {
                        detectDragGestures(
                            onDragStart = { pos ->
                                val n = normalized(pos)
                                activePoint = nearest(n)
                                if (activePoint < 0) {
                                    addPoint(n)
                                    activePoint = nearest(n)
                                }
                            },
                            onDragEnd = { activePoint = -1 },
                            onDragCancel = { activePoint = -1 }
                        ) { change, _ ->
                            change.consume()
                            if (activePoint >= 0) movePoint(activePoint, normalized(change.position))
                        }
                    }
            ) {
                Canvas(Modifier.fillMaxSize()) {
                    val grid = Color(0xFF2E2E2E)
                    for (i in 1..3) {
                        val x = size.width * i / 4f
                        val y = size.height * i / 4f
                        drawLine(grid, Offset(x, 0f), Offset(x, size.height), 1f)
                        drawLine(grid, Offset(0f, y), Offset(size.width, y), 1f)
                    }
                    drawLine(Color(0xFF444444), Offset(0f, size.height), Offset(size.width, 0f), 1f)
                    if (points.size >= 2) {
                        val path = Path()
                        val scaled = points.map {
                            androidx.compose.ui.geometry.Offset(it.x * size.width, it.y * size.height)
                        }
                        if (algorithm == 0) path.smoothThrough(scaled)
                        else {
                            path.moveTo(scaled.first().x, scaled.first().y)
                            scaled.drop(1).forEach { path.lineTo(it.x, it.y) }
                        }
                        drawPath(path, Color(0xFF7FD4FF), style = androidx.compose.ui.graphics.drawscope.Stroke(2f))
                    }
                    points.forEach {
                        drawCircle(Color.White, radius = 5f, center = Offset(it.x * size.width, it.y * size.height))
                    }
                }
            }
            }
            Text(
                "Tap to add a point, drag to move it, double-tap an inner point to delete it.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            ChoiceRow("Interpolation", algorithms, algorithm) { algorithm = it }
            ChannelChecks(red, green, blue, { red = it }, { green = it }, { blue = it })
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Pixel Math                                                                */
/* ------------------------------------------------------------------------- */

@Composable
fun PixelMathDialog(controller: SirilController, onClose: () -> Unit) {
    var expression by remember { mutableStateOf("\$T") }
    var rescale by remember { mutableStateOf(false) }
    var low by remember { mutableFloatStateOf(0f) }
    var high by remember { mutableFloatStateOf(1f) }

    fun escaped(): String = expression.replace("\\", "\\\\").replace("\"", "\\\"")
    fun command(): String {
        val cmd = StringBuilder("pm \"${escaped()}\"")
        if (rescale) cmd.append(" -rescale %.4f %.4f".format(low, high))
        return cmd.toString()
    }

    SirilDialogFrame(
        title = "Pixel Math",
        onClose = onClose,
        actions = {
            TextButton(onClick = { expression = "\$T" }) { Text("Reset", fontSize = 11.sp) }
            TextButton(onClick = { controller.run(command(), false) }) {
                Text("Apply", fontSize = 11.sp)
            }
        }
    ) {
        DialogBody {
            Text("RGB/K expression", fontSize = 11.sp)
            BasicTextField(
                value = expression,
                onValueChange = { expression = it },
                singleLine = false,
                textStyle = TextStyle(
                    fontSize = 11.sp, fontFamily = FontFamily.Monospace,
                    color = MaterialTheme.colorScheme.onSurface
                ),
                modifier = Modifier.fillMaxWidth().height(72.dp)
                    .background(MaterialTheme.colorScheme.surface)
                    .border(1.dp, MaterialTheme.colorScheme.outline)
                    .padding(6.dp)
            )
            Text(
                "Use \$T for the current image, plus functions such as sin(), log(), min(), max().",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            DialogCheck("Rescale result", rescale) { rescale = it }
            if (rescale) {
                ParamSlider("Low", low, "%.4f".format(low), 0f..1f) { low = it }
                ParamSlider("High", high, "%.4f".format(high), 0f..1f) { high = it }
            }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Saturation                                                                */
/* ------------------------------------------------------------------------- */

@Composable
fun SaturationDialog(controller: SirilController, onClose: () -> Unit) {
    val hues = listOf(
        "Pink-Red / Red-Orange", "Orange-Brown / Yellow", "Yellow-Green / Green-Cyan",
        "Cyan", "Cyan-Blue / Blue-Magenta", "Magenta / Pink", "Global"
    )
    var amount by remember { mutableFloatStateOf(0f) }
    var background by remember { mutableFloatStateOf(1f) }
    var hue by remember { mutableIntStateOf(6) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String = "satu %.4f %.4f %d".format(amount, background, hue)
    fun reset() { amount = 0f; background = 1f; hue = 6 }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, amount, background, hue, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(80)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Color saturation",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = { reset() }) { Text("Reset", fontSize = 11.sp) }
            TextButton(onClick = { controller.applyAndKeep(command(), onComplete = { reset() }) }) {
                Text("Apply", fontSize = 11.sp)
            }
        }
    ) {
        DialogBody {
            ParamSlider("Amount", amount, "%.2f".format(amount), -1f..1f) { amount = it }
            ParamSlider("Background", background, "%.2f".format(background), 0f..2f) { background = it }
            ChoiceRow("Hue", hues, hue, 200.dp) { hue = it }
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Remove Green Noise (SCNR)                                                 */
/* ------------------------------------------------------------------------- */

@Composable
fun RemoveGreenDialog(controller: SirilController, onClose: () -> Unit) {
    val types = listOf("Average Neutral", "Maximum Neutral", "Maximum Mask", "Additive Mask")
    var type by remember { mutableIntStateOf(0) }
    var amount by remember { mutableFloatStateOf(1f) }
    var preserve by remember { mutableStateOf(true) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String {
        val cmd = StringBuilder("rmgreen ")
        if (!preserve) cmd.append("-nopreserve ")
        cmd.append(type)
        if (type >= 2) cmd.append(" %.4f".format(amount))
        return cmd.toString()
    }
    fun reset() { type = 0; amount = 1f; preserve = true }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, type, amount, preserve, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(80)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Remove Green Noise",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = { reset() }) { Text("Reset", fontSize = 11.sp) }
            TextButton(onClick = { controller.applyAndKeep(command(), onComplete = { reset() }) }) {
                Text("Apply", fontSize = 11.sp)
            }
        }
    ) {
        DialogBody {
            ChoiceRow("Protection method", types, type, 150.dp) { type = it }
            if (type >= 2)
                ParamSlider("Amount", amount, "%.2f".format(amount), 0f..1f) { amount = it }
            DialogCheck("Preserve lightness", preserve) { preserve = it }
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Background Extraction                                                     */
/* ------------------------------------------------------------------------- */

@Composable
fun BackgroundExtractionDialog(
    controller: SirilController,
    onClose: () -> Unit,
    backgroundComputed: Boolean,
    onComputedChanged: (Boolean) -> Unit,
    eraseMode: Boolean = false,
    onEraseModeChanged: (Boolean) -> Unit = {},
    onCommandChanged: (String) -> Unit = {},
    onSamplesChanged: (List<Pair<Int, Int>>) -> Unit = {},
    onSamplesPerLineChanged: (Int) -> Unit = {}
) {
    val scope = rememberCoroutineScope()
    var rbf by remember { mutableStateOf(true) }
    var degree by remember { mutableIntStateOf(1) }
    var samples by remember { mutableIntStateOf(20) }
    var tolerance by remember { mutableFloatStateOf(2f) }
    var smoothing by remember { mutableFloatStateOf(0.5f) }
    var dither by remember { mutableStateOf(false) }
    var keepAll by remember { mutableStateOf(false) }
    var divide by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }
    var computing by remember { mutableStateOf(false) }
    var settingsDirty by remember { mutableStateOf(false) }

    fun command(): String {
        val cmd = StringBuilder("subsky ")
        cmd.append(if (rbf) "-rbf" else degree.toString())
        cmd.append(" -samples=").append(samples.coerceAtLeast(5))
        cmd.append(" -tolerance=").append("%.3f".format(tolerance))
        if (rbf) cmd.append(" -smooth=").append("%.3f".format(smoothing))
        if (dither) cmd.append(" -dither")
        if (divide) cmd.append(" -divide")
        cmd.append(" -existing")
        return cmd.toString()
    }

    fun generateSamples() {
        scope.launch {
            val tol = if (keepAll) -1.0 else tolerance.toDouble()
            controller.generateBackgroundSamples(samples.coerceAtLeast(5), tol)
            onSamplesChanged(controller.getBackgroundSamples())
            onSamplesPerLineChanged(samples.coerceAtLeast(5))
            onCommandChanged(command())
            onComputedChanged(false)
            controller.restorePreview()
        }
    }

    fun computeBackground() {
        if (controller.getBackgroundSamples().isEmpty()) {
            controller.appendLog("ERROR: no background samples to compute from")
            return
        }
        val cmd = command()
        onCommandChanged(cmd)
        // Compute only refreshes the preview: progress is shown on the button
        // itself. The global popup is reserved for Apply, which writes the
        // result into the actual image.
        computing = true
        scope.launch {
            val ok = controller.updatePreviewCommand(cmd)
            computing = false
            if (ok) {
                settingsDirty = false
                onComputedChanged(true)
            }
        }
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            // Siril desktop does not generate samples when the dialog opens;
            // it waits for the Generate button. Generating here made samples
            // appear on bright objects without the user asking for them.
            controller.clearBackgroundSamples()
            onSamplesChanged(emptyList())
            onSamplesPerLineChanged(samples)
            onCommandChanged(command())
            onComputedChanged(false)
        }
    }
    // As on the desktop, moving a parameter invalidates the computed model so
    // it has to be recomputed with the new settings.
    LaunchedEffect(ready, rbf, degree, samples, tolerance, smoothing, dither, keepAll, divide) {
        if (!ready) return@LaunchedEffect
        onCommandChanged(command())
        if (backgroundComputed) {
            onComputedChanged(false)
            settingsDirty = true
            controller.restorePreview()
        }
    }

    SirilDialogFrame(
        title = "Background Extraction",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(
                enabled = backgroundComputed,
                onClick = {
                    controller.applyAndKeep(command(), onComplete = {
                        onComputedChanged(false)
                    })
                }
            ) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                @Composable
                fun BgeParam(
                    label: String, value: String, v: Float,
                    range: ClosedFloatingPointRange<Float>,
                    onDec: () -> Unit, onInc: () -> Unit, onChange: (Float) -> Unit,
                    trailing: (@Composable () -> Unit)? = null
                ) {
                    Row(
                        Modifier.fillMaxWidth().height(24.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(label, fontSize = 10.sp, modifier = Modifier.width(78.dp))
                        StepButton("\u2212", onDec)
                        CompactSlider(
                            v, onChange, range,
                            Modifier.weight(1f).padding(horizontal = 4.dp),
                            trackHeight = 4.dp, thumbRadius = 6.dp
                        )
                        StepButton("+", onInc)
                        Text(
                            value, fontSize = 10.sp, fontFamily = FontFamily.Monospace,
                            textAlign = TextAlign.End, modifier = Modifier.width(44.dp)
                        )
                        if (trailing != null) {
                            Spacer(Modifier.width(4.dp))
                            trailing()
                        }
                    }
                }

                ChoiceRow("Method", listOf("RBF", "Polynomial"), if (rbf) 0 else 1,
                    width = 120.dp) { rbf = it == 0 }
                if (rbf) {
                    BgeParam("Smoothing", "%.2f".format(smoothing), smoothing, 0f..1f,
                        { smoothing = (smoothing - 0.01f).coerceIn(0f, 1f) },
                        { smoothing = (smoothing + 0.01f).coerceIn(0f, 1f) },
                        { smoothing = it })
                } else {
                    ChoiceRow("Degree", listOf("1", "2", "3", "4"), degree - 1,
                        width = 120.dp) { degree = it + 1 }
                }
                BgeParam("Samples/line", "$samples", samples.toFloat(), 5f..100f,
                    { samples = (samples - 1).coerceIn(5, 100) },
                    { samples = (samples + 1).coerceIn(5, 100) },
                    { samples = it.toInt().coerceIn(5, 100) })
                BgeParam("Tolerance", "%.2f".format(tolerance), tolerance, 0.01f..6f,
                    { tolerance = (tolerance - 0.1f).coerceIn(0.01f, 6f) },
                    { tolerance = (tolerance + 0.1f).coerceIn(0.01f, 6f) },
                    { tolerance = it },
                    trailing = {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(
                                checked = keepAll, onCheckedChange = { keepAll = it },
                                modifier = Modifier.size(18.dp)
                            )
                            Text("Keep all", fontSize = 9.sp)
                        }
                    })

                Row(
                    Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Button(
                        onClick = { dither = false; generateSamples() },
                        modifier = Modifier.height(32.dp).weight(1f),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
                    ) { Text("Generate", fontSize = 10.sp) }
                    OutlinedButton(
                        onClick = { dither = true; generateSamples() },
                        modifier = Modifier.height(32.dp).weight(1f),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
                    ) { Text("Add dither", fontSize = 10.sp) }
                    OutlinedButton(
                        onClick = {
                            scope.launch {
                                controller.clearBackgroundSamples()
                                onSamplesChanged(emptyList())
                                onComputedChanged(false)
                                controller.restorePreview()
                            }
                        },
                        modifier = Modifier.height(32.dp).weight(1f),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
                    ) { Text("Clear", fontSize = 10.sp) }
                    OutlinedButton(
                        onClick = { onEraseModeChanged(!eraseMode) },
                        modifier = Modifier.height(32.dp).weight(1f),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp),
                        colors = if (eraseMode) ButtonDefaults.outlinedButtonColors(
                            contentColor = MaterialTheme.colorScheme.error
                        ) else ButtonDefaults.outlinedButtonColors()
                    ) { Text(if (eraseMode) "Erasing ON" else "Erase", fontSize = 10.sp) }
                }
                Text(
                    text = if (eraseMode) "Tap the preview to remove the nearest sample box."
                           else "Tap the preview to add/remove sample boxes.",
                    fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 2.dp)
                )

                ChoiceRow("Correction", listOf("Subtraction", "Division"),
                    if (divide) 1 else 0, width = 120.dp) { divide = it == 1 }
                Button(
                    onClick = { computeBackground() },
                    enabled = !computing,
                    modifier = Modifier.fillMaxWidth().height(32.dp),
                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
                ) {
                    if (computing) {
                        CircularProgressIndicator(
                            Modifier.size(14.dp), strokeWidth = 2.dp,
                            color = MaterialTheme.colorScheme.onPrimary
                        )
                        Spacer(Modifier.width(6.dp))
                        Text("Computing background", fontSize = 11.sp)
                    } else {
                        Text(
                            if (settingsDirty) "Recompute" else "Compute Background",
                            fontSize = 11.sp
                        )
                    }
                }
                Box(
                    Modifier.fillMaxWidth().height(26.dp)
                        .background(
                            if (backgroundComputed) MaterialTheme.colorScheme.surfaceVariant
                            else MaterialTheme.colorScheme.surface
                        )
                        .border(1.dp, MaterialTheme.colorScheme.outline)
                        .pointerInput(backgroundComputed) {
                            if (!backgroundComputed) return@pointerInput
                            detectTapGestures(onPress = {
                                scope.launch { controller.restorePreview() }
                                tryAwaitRelease()
                                scope.launch { controller.updatePreviewCommand(command()) }
                            })
                        },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        "Hold to show original image", fontSize = 10.sp,
                        color = if (backgroundComputed) MaterialTheme.colorScheme.onSurface
                        else MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* CLAHE                                                                     */
/* ------------------------------------------------------------------------- */

@Composable
fun ClaheDialog(controller: SirilController, onClose: () -> Unit) {
    var clip by remember { mutableFloatStateOf(2f) }
    var tiles by remember { mutableFloatStateOf(8f) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String = "clahe %.3f %d".format(clip, tiles.toInt().coerceAtLeast(1))

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, clip, tiles, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(120)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "CLAHE",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = { clip = 2f; tiles = 8f }) { Text("Reset", fontSize = 11.sp) }
            TextButton(onClick = {
                controller.applyAndKeep(command(), onComplete = { clip = 2f; tiles = 8f })
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text(
                "Remove black borders before applying CLAHE, otherwise artifacts may appear.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            ParamSlider("Clip limit", clip, "%.2f".format(clip), 0.01f..50f) { clip = it }
            ParamSlider("Tiles grid", tiles, "${tiles.toInt()}", 1f..128f) {
                tiles = it.toInt().coerceAtLeast(1).toFloat()
            }
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Banding Reduction                                                         */
/* ------------------------------------------------------------------------- */

@Composable
fun FixBandingDialog(controller: SirilController, onClose: () -> Unit) {
    var amount by remember { mutableFloatStateOf(1f) }
    var sigma by remember { mutableFloatStateOf(1f) }
    var vertical by remember { mutableStateOf(false) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String {
        val cmd = StringBuilder("fixbanding %d %.3f".format(max(1f, amount).toInt(), sigma))
        if (vertical) cmd.append(" -vertical")
        return cmd.toString()
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, amount, sigma, vertical, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(120)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Banding Reduction",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = { amount = 1f; sigma = 1f; vertical = false }) {
                Text("Reset", fontSize = 11.sp)
            }
            TextButton(onClick = {
                controller.applyAndKeep(command(),
                    onComplete = { amount = 1f; sigma = 1f; vertical = false })
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ParamSlider("Amount", amount, "${amount.toInt()}", 1f..4f) {
                amount = it.toInt().coerceIn(1, 4).toFloat()
            }
            ParamSlider("1/Sigma", sigma, "%.2f".format(sigma), 0f..5f) { sigma = it }
            Text("1/Sigma = 0 disables highlight protection.", fontSize = 9.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            DialogCheck("Vertical banding", vertical) { vertical = it }
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Unpurple                                                                  */
/* ------------------------------------------------------------------------- */

@Composable
fun UnpurpleDialog(controller: SirilController, onClose: () -> Unit) {
    var mod by remember { mutableFloatStateOf(1f) }
    var thresh by remember { mutableFloatStateOf(0.3f) }
    var starmask by remember { mutableStateOf(false) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String {
        val cmd = StringBuilder("unpurple -mod=%.3f -thresh=%.3f".format(mod, thresh))
        if (starmask) cmd.append(" -starmask")
        return cmd.toString()
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, mod, thresh, starmask, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(120)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Unpurple",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = { mod = 1f; thresh = 0.3f; starmask = false }) {
                Text("Reset", fontSize = 11.sp)
            }
            TextButton(onClick = {
                controller.applyAndKeep(command(),
                    onComplete = { mod = 1f; thresh = 0.3f; starmask = false })
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ParamSlider("Mod B", mod, "%.2f".format(mod), 0f..1f) { mod = it }
            ParamSlider("Threshold", thresh, "%.2f".format(thresh), 0f..1f) { thresh = it }
            DialogCheck("Use starmask", starmask) { starmask = it }
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Geometry: resample, binning, rotation                                     */
/* ------------------------------------------------------------------------- */

@Composable
fun ResampleDialog(controller: SirilController, onClose: () -> Unit) {
    val interps = listOf("Nearest", "Bilinear", "Bicubic", "Area", "Lanczos-4")
    val tokens = listOf("nearest", "linear", "cubic", "area", "lanczos4")
    var scale by remember { mutableFloatStateOf(100f) }
    var interp by remember { mutableIntStateOf(4) }
    var clamp by remember { mutableStateOf(true) }

    fun command(): String {
        val factor = (scale / 100f).coerceIn(0.21f, 5f)
        val cmd = StringBuilder("resample %.4f -interp=%s".format(factor, tokens[interp]))
        if (!clamp) cmd.append(" -noclamp")
        return cmd.toString()
    }

    SirilDialogFrame(
        title = "Resample",
        onClose = onClose,
        actions = {
            TextButton(onClick = { controller.run(command(), false) }) {
                Text("Apply", fontSize = 11.sp)
            }
        }
    ) {
        DialogBody {
            ParamSlider("Scale %", scale, "%.0f".format(scale), 20f..500f) {
                scale = it.toInt().toFloat()
            }
            ChoiceRow("Interpolation", interps, interp) { interp = it }
            DialogCheck("Interpolation clamping", clamp) { clamp = it }
            Text(
                "Output: %d x %d".format(
                    (controller.imageWidth * scale / 100f).toInt(),
                    (controller.imageHeight * scale / 100f).toInt()
                ),
                fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
fun BinningDialog(controller: SirilController, onClose: () -> Unit) {
    var factor by remember { mutableFloatStateOf(2f) }
    var sum by remember { mutableStateOf(false) }

    fun command(): String =
        "binxy %d%s".format(factor.toInt().coerceIn(2, 50), if (sum) " -sum" else "")

    SirilDialogFrame(
        title = "Binning",
        onClose = onClose,
        actions = {
            TextButton(onClick = { controller.run(command(), false) }) {
                Text("Apply", fontSize = 11.sp)
            }
        }
    ) {
        DialogBody {
            ParamSlider("Binning factor", factor, "${factor.toInt()}", 2f..50f) {
                factor = it.toInt().coerceIn(2, 50).toFloat()
            }
            ChoiceRow("Downsample mode", listOf("Average", "Sum"), if (sum) 1 else 0) {
                sum = it == 1
            }
            Text(
                "Output: %d x %d".format(
                    controller.imageWidth / factor.toInt().coerceAtLeast(2),
                    controller.imageHeight / factor.toInt().coerceAtLeast(2)
                ),
                fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
fun RotationDialog(controller: SirilController, onClose: () -> Unit) {
    val interps = listOf("Nearest", "Bilinear", "Bicubic", "Area", "Lanczos-4")
    val tokens = listOf("nearest", "linear", "cubic", "area", "lanczos4")
    var angle by remember { mutableFloatStateOf(0f) }
    var interp by remember { mutableIntStateOf(4) }
    var crop by remember { mutableStateOf(true) }
    var clamp by remember { mutableStateOf(true) }

    fun command(): String {
        val a = angle.coerceIn(-180f, 180f)
        val cmd = StringBuilder("rotate %.2f".format((a + 360f) % 360f))
        if (!crop) cmd.append(" -nocrop")
        cmd.append(" -interp=").append(tokens[interp])
        if (!clamp) cmd.append(" -noclamp")
        return cmd.toString()
    }

    SirilDialogFrame(
        title = "Rotation",
        onClose = onClose,
        actions = {
            TextButton(onClick = { controller.run(command(), false) }) {
                Text("Apply", fontSize = 11.sp)
            }
        }
    ) {
        DialogBody {
            ParamSlider("Angle (°)", angle, "%.1f".format(angle), -180f..180f) { angle = it }
            ChoiceRow("Interpolation", interps, interp) { interp = it }
            DialogCheck("Crop", crop) { crop = it }
            DialogCheck("Interpolation clamping", clamp) { clamp = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Rotational gradient removal                                               */
/* ------------------------------------------------------------------------- */

@Composable
fun RgradientDialog(controller: SirilController, onClose: () -> Unit) {
    var xc by remember { mutableFloatStateOf(0.5f) }
    var yc by remember { mutableFloatStateOf(0.5f) }
    var dR by remember { mutableFloatStateOf(0.2f) }
    var dAlpha by remember { mutableFloatStateOf(1f) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String = "rgradient %.4f %.4f %.4f %.4f".format(xc, yc, dR, dAlpha)

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, xc, yc, dR, dAlpha, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(150)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Rotational Gradient",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = { xc = 0.5f; yc = 0.5f; dR = 0.2f; dAlpha = 1f }) {
                Text("Reset", fontSize = 11.sp)
            }
            TextButton(onClick = {
                controller.applyAndKeep(command(),
                    onComplete = { xc = 0.5f; yc = 0.5f; dR = 0.2f; dAlpha = 1f })
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ParamSlider("Center X", xc, "%.3f".format(xc), 0f..1f) { xc = it }
            ParamSlider("Center Y", yc, "%.3f".format(yc), 0f..1f) { yc = it }
            ParamSlider("dR", dR, "%.3f".format(dR), 0f..1f) { dR = it }
            ParamSlider("dAlpha", dAlpha, "%.3f".format(dAlpha), 0f..3f) { dAlpha = it }
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Noise reduction                                                            */
/* ------------------------------------------------------------------------- */

@Composable
fun DenoiseDialog(controller: SirilController, onClose: () -> Unit) {
    val methods = listOf("NL-Bayes", "VST", "DA3D")
    var method by remember { mutableIntStateOf(0) }
    var modulation by remember { mutableFloatStateOf(1f) }
    var independent by remember { mutableStateOf(false) }
    var cosmetic by remember { mutableStateOf(true) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String {
        val cmd = StringBuilder("denoise")
        when (method) {
            1 -> cmd.append(" -vst")
            2 -> cmd.append(" -da3d")
        }
        cmd.append(" -mod=%.3f".format(modulation))
        if (independent) cmd.append(" -indep")
        if (!cosmetic) cmd.append(" -nocosmetic")
        return cmd.toString()
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, method, modulation, independent, cosmetic, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(200)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Noise Reduction",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.applyAndKeep(command(), onComplete = {
                    method = 0; modulation = 1f; independent = false; cosmetic = true
                })
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ChoiceRow("Method", methods, method, 120.dp) { method = it }
            ParamSlider("Modulation", modulation, "%.2f".format(modulation), 0.02f..1f) {
                modulation = it
            }
            DialogCheck("Independent channels", independent) { independent = it }
            DialogCheck("Cosmetic correction", cosmetic) { cosmetic = it }
            Text(
                "Noise reduction is CPU intensive; enable the preview only on a fast device.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

@Composable
fun EpfDialog(controller: SirilController, onClose: () -> Unit) {
    var d by remember { mutableFloatStateOf(0f) }
    var sigmaSpace by remember { mutableFloatStateOf(11f) }
    var sigmaColor by remember { mutableFloatStateOf(11f) }
    var modulation by remember { mutableFloatStateOf(1f) }
    var guided by remember { mutableStateOf(false) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String {
        val cmd = StringBuilder("epf")
        if (guided) cmd.append(" -guided")
        cmd.append(" -d=%.3f -ss=%.3f -si=%.3f -mod=%.3f".format(
            d, sigmaSpace, sigmaColor, modulation))
        return cmd.toString()
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, d, sigmaSpace, sigmaColor, modulation, guided, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(200)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Edge Preserving Filter",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.applyAndKeep(command(), onComplete = {
                    d = 0f; sigmaSpace = 11f; sigmaColor = 11f; modulation = 1f; guided = false
                })
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ParamSlider("Spatial sigma", sigmaSpace, "%.2f".format(sigmaSpace), 0.5f..50f) {
                sigmaSpace = it
            }
            ParamSlider("Color sigma", sigmaColor, "%.2f".format(sigmaColor), 0.5f..50f) {
                sigmaColor = it
            }
            ParamSlider("Modulation", modulation, "%.2f".format(modulation), 0.02f..1f) {
                modulation = it
            }
            ParamSlider("Guided d", d, "%.2f".format(d), 0f..25f) { d = it }
            DialogCheck("Guided filter", guided) { guided = it }
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

@Composable
fun DeconvolutionDialog(controller: SirilController, onClose: () -> Unit) {
    val algorithms = listOf("Richardson-Lucy", "Sparse Bay", "Wiener")
    var algorithm by remember { mutableIntStateOf(0) }
    var iterations by remember { mutableFloatStateOf(10f) }
    var alpha by remember { mutableFloatStateOf(3000f) }
    var stop by remember { mutableFloatStateOf(0f) }
    var tv by remember { mutableStateOf(false) }
    var fh by remember { mutableStateOf(false) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String {
        val head = when (algorithm) {
            1 -> "sb"
            2 -> "wiener"
            else -> "rl"
        }
        val cmd = StringBuilder(head)
        if (algorithm != 2) cmd.append(" -iters=%d".format(iterations.toInt().coerceAtLeast(1)))
        if (algorithm == 2 || algorithm == 0)
            cmd.append(" -alpha=%.1f".format(alpha.coerceIn(1f, 100000f)))
        if (algorithm == 0 && stop > 0f) cmd.append(" -stop=%.3f".format(stop))
        if (algorithm == 0 && tv) cmd.append(" -tv")
        if (algorithm == 0 && fh) cmd.append(" -fh")
        return cmd.toString()
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, algorithm, iterations, alpha, stop, tv, fh, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(200)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Deconvolution",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.applyAndKeep(command(), onComplete = {
                    algorithm = 0; iterations = 10f; alpha = 3000f; stop = 0f
                    tv = false; fh = false
                })
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ChoiceRow("Algorithm", algorithms, algorithm, 150.dp) { algorithm = it }
            if (algorithm != 2)
                ParamSlider("Iterations", iterations, "${iterations.toInt()}", 1f..100f) {
                    iterations = it.toInt().coerceAtLeast(1).toFloat()
                }
            if (algorithm != 1)
                ParamSlider("Alpha", alpha, "${alpha.toInt()}", 10f..10000f) {
                    alpha = it.toInt().toFloat()
                }
            if (algorithm == 0) {
                ParamSlider("Stop", stop, "%.3f".format(stop), 0f..1f) { stop = it }
                DialogCheck("Total variation", tv) { tv = it }
                DialogCheck("FISTA hybrid", fh) { fh = it }
            }
            Text(
                "Uses a blind PSF estimated from the stars unless a PSF is loaded.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Median filter                                                             */
/* ------------------------------------------------------------------------- */

@Composable
fun MedianDialog(controller: SirilController, onClose: () -> Unit) {
    var ksize by remember { mutableFloatStateOf(3f) }
    var modulation by remember { mutableFloatStateOf(1f) }
    var livePreview by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }

    fun command(): String {
        var k = ksize.toInt().coerceIn(3, 15)
        if (k % 2 == 0) k += 1
        return "fmedian %d %.3f".format(k, modulation)
    }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (livePreview) controller.updatePreviewCommand(command())
        }
    }
    LaunchedEffect(ready, ksize, modulation, livePreview) {
        if (!ready) return@LaunchedEffect
        delay(200)
        if (livePreview) controller.updatePreviewCommand(command()) else controller.restorePreview()
    }

    SirilDialogFrame(
        title = "Median Filter",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.applyAndKeep(command(),
                    onComplete = { ksize = 3f; modulation = 1f })
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ParamSlider("Kernel size", ksize, "${ksize.toInt()}", 3f..15f) {
                var k = it.toInt().coerceIn(3, 15)
                if (k % 2 == 0) k += 1
                ksize = k.toFloat()
            }
            ParamSlider("Modulation", modulation, "%.2f".format(modulation), 0f..1f) {
                modulation = it
            }
            PreviewCheck(livePreview) { livePreview = it }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Save As                                                                   */
/* ------------------------------------------------------------------------- */

/* ------------------------------------------------------------------------- */
/* Channel extraction (split)                                                */
/* ------------------------------------------------------------------------- */

@Composable
fun SplitChannelsDialog(controller: SirilController, onClose: () -> Unit) {
    val modes = listOf("RGB", "HSL", "HSV", "Cielab")
    val flags = listOf("", "-hsl", "-hsv", "-lab")
    var mode by remember { mutableIntStateOf(0) }
    var first by remember { mutableStateOf("red") }
    var second by remember { mutableStateOf("green") }
    var third by remember { mutableStateOf("blue") }
    var loadResult by remember { mutableStateOf(true) }

    fun command(): String {
        val work = controller.workDir.absolutePath
        val sb = StringBuilder("split ")
        sb.append(java.io.File(work, first).absolutePath).append(' ')
        sb.append(java.io.File(work, second).absolutePath).append(' ')
        sb.append(java.io.File(work, third).absolutePath)
        if (mode > 0) sb.append(' ').append(flags[mode])
        return sb.toString()
    }

    SirilDialogFrame(
        title = "Channel Extraction",
        onClose = onClose,
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                val cmds = mutableListOf(command())
                if (loadResult) {
                    cmds.add("load ${java.io.File(controller.workDir, first).absolutePath}")
                }
                controller.runAll(cmds)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ChoiceRow("Extraction", modes, mode) { mode = it }
            ParamField("Channel 1", first) { first = it }
            ParamField("Channel 2", second) { second = it }
            ParamField("Channel 3", third) { third = it }
            DialogCheck("Load first channel after split", loadResult) { loadResult = it }
            Text(
                "The three channels are written to the working directory; " +
                    "the default format extension is added automatically.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

/* ------------------------------------------------------------------------- */
/* RGB compositing (rgbcomp)                                                 */
/* ------------------------------------------------------------------------- */

@Composable
fun RgbCompositingDialog(controller: SirilController, onClose: () -> Unit) {
    var red by remember { mutableStateOf("red.fit") }
    var green by remember { mutableStateOf("green.fit") }
    var blue by remember { mutableStateOf("blue.fit") }
    var output by remember { mutableStateOf("composed_rgb") }
    var sum by remember { mutableStateOf(true) }
    var loadResult by remember { mutableStateOf(true) }

    fun command(): String {
        val work = controller.workDir.absolutePath
        val sb = StringBuilder("rgbcomp ")
        sb.append(java.io.File(work, red).absolutePath).append(' ')
        sb.append(java.io.File(work, green).absolutePath).append(' ')
        sb.append(java.io.File(work, blue).absolutePath)
        sb.append(" -out=").append(java.io.File(work, output).absolutePath)
        if (!sum) sb.append(" -nosum")
        return sb.toString()
    }

    SirilDialogFrame(
        title = "RGB Compositing",
        onClose = onClose,
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                val cmds = mutableListOf(command())
                if (loadResult) cmds.add("load ${java.io.File(controller.workDir, output).absolutePath}")
                controller.runAll(cmds)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ParamField("Red file", red) { red = it }
            ParamField("Green file", green) { green = it }
            ParamField("Blue file", blue) { blue = it }
            ParamField("Output name", output) { output = it }
            DialogCheck("Add images (sum metadata)", sum) { sum = it }
            DialogCheck("Load result after compositing", loadResult) { loadResult = it }
            Text(
                "Files are resolved in the working directory. The result is " +
                    "saved there as well with the default FITS extension.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Color conversion matrix (ccm)                                             */
/* ------------------------------------------------------------------------- */

@Composable
fun CcmDialog(controller: SirilController, onClose: () -> Unit) {
    val defaults = listOf("1", "0", "0", "0", "1", "0", "0", "0", "1")
    val cells = remember { mutableStateListOf(*defaults.toTypedArray()) }
    var gamma by remember { mutableFloatStateOf(1f) }

    fun command(): String {
        val m = cells.joinToString(" ")
        return "ccm $m ${"%.3f".format(java.util.Locale.US, gamma)}"
    }

    SirilDialogFrame(
        title = "Color Conversion Matrix",
        onClose = onClose,
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.run(command(), false)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            for (r in 0..2) {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    for (c in 0..2) {
                        val idx = r * 3 + c
                        BasicTextField(
                            value = cells[idx],
                            onValueChange = { cells[idx] = it },
                            singleLine = true,
                            textStyle = TextStyle(fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface),
                            modifier = Modifier.weight(1f).height(28.dp)
                                .background(MaterialTheme.colorScheme.surface)
                                .border(1.dp, MaterialTheme.colorScheme.outline)
                                .padding(horizontal = 6.dp, vertical = 6.dp)
                        )
                    }
                }
            }
            ParamSlider("Gamma", gamma, "%.2f".format(gamma), 0f..10f) { gamma = it }
            TextButton(onClick = {
                defaults.forEachIndexed { i, v -> cells[i] = v }
                gamma = 1f
            }) { Text("Reset to identity", fontSize = 11.sp) }
            Text(
                "Row-major 3×3 matrix applied to the RGB channels, e.g. for " +
                    "white-balance or camera colour-correction matrices.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Fourier transform (fftd / ffti)                                           */
/* ------------------------------------------------------------------------- */

@Composable
fun FftDialog(controller: SirilController, onClose: () -> Unit) {
    var inverse by remember { mutableStateOf(false) }
    var modulus by remember { mutableStateOf("modulus") }
    var phase by remember { mutableStateOf("phase") }

    fun command(): String {
        val work = controller.workDir.absolutePath
        val verb = if (inverse) "ffti" else "fftd"
        return "$verb ${java.io.File(work, modulus).absolutePath} " +
            java.io.File(work, phase).absolutePath
    }

    SirilDialogFrame(
        title = "Fourier Transform",
        onClose = onClose,
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.run(command(), false)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ChoiceRow("Direction", listOf("Forward", "Inverse"), if (inverse) 1 else 0) {
                inverse = it == 1
            }
            ParamField(if (inverse) "Modulus file" else "Modulus output", modulus) { modulus = it }
            ParamField(if (inverse) "Phase file" else "Phase output", phase) { phase = it }
            Text(
                if (inverse)
                    "Rebuilds the image from a modulus and phase pair previously " +
                        "produced by a forward transform."
                else
                    "Computes the FFT, saves modulus and phase next to the working " +
                        "directory and displays the modulus on screen.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

/* ------------------------------------------------------------------------- */
/* CFA split / merge                                                         */
/* ------------------------------------------------------------------------- */

@Composable
fun SplitCfaDialog(controller: SirilController, onClose: () -> Unit) {
    SirilDialogFrame(
        title = "Split CFA",
        onClose = onClose,
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.runAll(listOf("cd ${controller.workDir.absolutePath}", "split_cfa"))
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text(
                "Splits the four CFA planes of the loaded Bayer image into " +
                    "CFA0_…CFA3_ FITS files in the working directory.",
                fontSize = 10.sp
            )
        }
    }
}

@Composable
fun MergeCfaDialog(controller: SirilController, onClose: () -> Unit) {
    val patterns = listOf("RGGB", "BGGR", "GBRG", "GRBG")
    var cfa0 by remember { mutableStateOf("CFA0") }
    var cfa1 by remember { mutableStateOf("CFA1") }
    var cfa2 by remember { mutableStateOf("CFA2") }
    var cfa3 by remember { mutableStateOf("CFA3") }
    var pattern by remember { mutableIntStateOf(0) }

    fun command(): String {
        val work = controller.workDir.absolutePath
        return "merge_cfa ${java.io.File(work, cfa0).absolutePath} " +
            "${java.io.File(work, cfa1).absolutePath} " +
            "${java.io.File(work, cfa2).absolutePath} " +
            "${java.io.File(work, cfa3).absolutePath} ${patterns[pattern]}"
    }

    SirilDialogFrame(
        title = "Merge CFA",
        onClose = onClose,
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.run(command(), false)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ParamField("CFA0 file", cfa0) { cfa0 = it }
            ParamField("CFA1 file", cfa1) { cfa1 = it }
            ParamField("CFA2 file", cfa2) { cfa2 = it }
            ParamField("CFA3 file", cfa3) { cfa3 = it }
            ChoiceRow("Bayer pattern", patterns, pattern) { pattern = it }
            Text(
                "The four planes are merged back into a Bayer image and loaded.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Save As                                                                   */
/* ------------------------------------------------------------------------- */

@Composable
fun SaveAsDialog(controller: SirilController, onClose: () -> Unit) {
    val formats = listOf("FITS", "TIFF", "PNG", "JPEG")
    val extensions = listOf("fits", "tif", "png", "jpg")
    var name by remember { mutableStateOf("image") }
    var format by remember { mutableIntStateOf(0) }
    var quality by remember { mutableFloatStateOf(95f) }

    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("*/*")
    ) { uri ->
        if (uri != null) {
            controller.exportImage(uri, name, extensions[format], quality.toInt())
        }
    }

    SirilDialogFrame(
        title = "Save As",
        onClose = onClose,
        actions = {
            TextButton(onClick = {
                launcher.launch(name.substringBeforeLast('.') + "." + extensions[format])
            }) { Text("Save", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text("File name", fontSize = 11.sp)
            BasicTextField(
                value = name,
                onValueChange = { name = it },
                singleLine = true,
                textStyle = TextStyle(fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface),
                modifier = Modifier.fillMaxWidth().height(28.dp)
                    .background(MaterialTheme.colorScheme.surface)
                    .border(1.dp, MaterialTheme.colorScheme.outline)
                    .padding(horizontal = 6.dp, vertical = 6.dp)
            )
            ChoiceRow("Format", formats, format) { format = it }
            if (format == 3)
                ParamSlider("JPEG quality", quality, "${quality.toInt()}", 1f..100f) {
                    quality = it.toInt().toFloat()
                }
            Text(
                "The chosen format extension (.${extensions[format]}) is added automatically. " +
                    "You will pick the destination folder in the system file picker.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Additional processing dialogs                                             */
/* ------------------------------------------------------------------------- */

@Composable
fun CosmeticCorrectionDialog(controller: SirilController, onClose: () -> Unit) {
    var cold by remember { mutableFloatStateOf(3f) }
    var hot by remember { mutableFloatStateOf(3f) }
    var listFile by remember { mutableStateOf("") }
    SirilDialogFrame(
        title = "Cosmetic Correction", onClose = onClose, closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                controller.run("find_cosme %.3f %.3f".format(cold, hot), false)
            }) { Text("Detect & correct", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text(
                "Detects hot and cold pixels using the current image statistics and " +
                    "interpolates them from their neighbours. This modifies the loaded image.",
                fontSize = 10.sp
            )
            ParamSlider("Cold sigma", cold, "%.1f".format(cold), 0.5f..10f) { cold = it }
            ParamSlider("Hot sigma", hot, "%.1f".format(hot), 0.5f..10f) { hot = it }
            SectionLabel("Apply an existing pixel list")
            ParamField("List file", listFile) { listFile = it }
            TextButton(enabled = listFile.isNotBlank(), onClick = {
                val f = if (listFile.contains('/')) listFile
                else java.io.File(controller.workDir, listFile).absolutePath
                controller.run("cosme \"$f\"", false)
            }) { Text("Apply list", fontSize = 11.sp) }
            Text(
                "A .lst file produced by Siril on another machine can be applied here. " +
                    "\"Detect & correct\" does not create a file; it corrects the image directly.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
fun PccDialog(controller: SirilController, onClose: () -> Unit) {
    val catalogs = listOf("Auto", "APASS", "NOMAD", "GSC")
    var catalog by remember { mutableIntStateOf(0) }
    var limitMag by remember { mutableFloatStateOf(-1f) }
    var bgTol by remember { mutableStateOf("") }
    SirilDialogFrame(
        title = "PCC - Photometric Color Calibration", onClose = onClose, closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                val sb = StringBuilder("pcc")
                if (catalog > 0) sb.append(" -catalog=").append(catalogs[catalog].lowercase())
                if (limitMag > 0f) sb.append(" -limitmag=").append("%.1f".format(limitMag))
                if (bgTol.isNotBlank()) sb.append(" -bgtol=").append(bgTol.trim())
                controller.run(sb.toString(), false)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ChoiceRow("Star catalog", catalogs, catalog) { catalog = it }
            ParamSlider("Limiting magnitude", limitMag, if (limitMag <= 0f) "auto" else "%.1f".format(limitMag), -1f..15f) {
                limitMag = it
            }
            ParamField("Background tolerance", bgTol) { bgTol = it }
            Text(
                "Requires an RGB image with a photometric solution. " +
                    "Catalog and magnitude are optional; leave at Auto to use Siril's defaults.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
fun SpccDialog(controller: SirilController, onClose: () -> Unit) {
    val sensors = listOf("OSC (colour)", "Mono")
    var mono by remember { mutableIntStateOf(0) }
    var sensor by remember { mutableStateOf("") }
    var filter by remember { mutableStateOf("") }
    var rFilter by remember { mutableStateOf("") }
    var gFilter by remember { mutableStateOf("") }
    var bFilter by remember { mutableStateOf("") }
    var whiteRef by remember { mutableStateOf("") }
    var limitMag by remember { mutableFloatStateOf(-1f) }
    var bgTol by remember { mutableStateOf("") }
    SirilDialogFrame(
        title = "SPCC - Spectroscopic Photometric Color Calibration", onClose = onClose, closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                val sb = StringBuilder("spcc")
                if (limitMag > 0f) sb.append(" -limitmag=").append("%.1f".format(limitMag))
                if (mono == 0) {
                    if (sensor.isNotBlank()) sb.append(" -oscsensor=").append(sensor.trim())
                    if (filter.isNotBlank()) sb.append(" -oscfilter=").append(filter.trim())
                } else {
                    if (sensor.isNotBlank()) sb.append(" -monosensor=").append(sensor.trim())
                    if (rFilter.isNotBlank()) sb.append(" -rfilter=").append(rFilter.trim())
                    if (gFilter.isNotBlank()) sb.append(" -gfilter=").append(gFilter.trim())
                    if (bFilter.isNotBlank()) sb.append(" -bfilter=").append(bFilter.trim())
                }
                if (whiteRef.isNotBlank()) sb.append(" -whiteref=").append(whiteRef.trim())
                if (bgTol.isNotBlank()) sb.append(" -bgtol=").append(bgTol.trim())
                controller.run(sb.toString(), false)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ChoiceRow("Sensor", sensors, mono) { mono = it }
            ParamField("Sensor name", sensor) { sensor = it }
            if (mono == 0) {
                ParamField("Filter", filter) { filter = it }
            } else {
                ParamField("R filter", rFilter) { rFilter = it }
                ParamField("G filter", gFilter) { gFilter = it }
                ParamField("B filter", bFilter) { bFilter = it }
            }
            ParamField("White reference", whiteRef) { whiteRef = it }
            ParamSlider("Limiting magnitude", limitMag, if (limitMag <= 0f) "auto" else "%.1f".format(limitMag), -1f..15f) {
                limitMag = it
            }
            ParamField("Background tolerance", bgTol) { bgTol = it }
            Text("Leave sensor/filter blank to use Siril's configured defaults.", fontSize = 9.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
fun LinearMatchDialog(controller: SirilController, onClose: () -> Unit) {
    var reference by remember { mutableStateOf("") }
    var low by remember { mutableFloatStateOf(0f) }
    var high by remember { mutableFloatStateOf(1f) }
    SirilDialogFrame(
        title = "Linear Match", onClose = onClose, closeLabel = "Cancel",
        actions = {
            TextButton(enabled = reference.isNotBlank(), onClick = {
                val ref = if (reference.contains('/')) reference else java.io.File(controller.workDir, reference).absolutePath
                controller.run("linear_match \"$ref\" %.3f %.3f".format(low, high), false)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text("Matches the current image to a reference using a linear fit.", fontSize = 10.sp)
            ParamField("Reference image", reference) { reference = it }
            ParamSlider("Low", low, "%.2f".format(low), 0f..1f) { low = it }
            ParamSlider("High", high, "%.2f".format(high), 0f..1f) { high = it }
        }
    }
}

@Composable
fun PlateSolveDialog(controller: SirilController, onClose: () -> Unit) {
    var focal by remember { mutableStateOf("") }
    var pixelSize by remember { mutableStateOf("") }
    var force by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    SirilDialogFrame(
        title = "Astrometry - Plate Solving", onClose = onClose, closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                val sb = StringBuilder("platesolve")
                if (force) sb.append(" -force")
                if (focal.toDoubleOrNull() != null) sb.append(" -focal=").append(focal.trim())
                if (pixelSize.toDoubleOrNull() != null) sb.append(" -pixelsize=").append(pixelSize.trim())
                controller.run(sb.toString(), false)
            }) { Text("Solve", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text("Adds WCS coordinates to the loaded image. Values are read from the FITS header when left blank.", fontSize = 10.sp)
            ParamField("Focal length (mm)", focal) { focal = it }
            ParamField("Pixel size (µm)", pixelSize) { pixelSize = it }
            DialogCheck("Force re-solve", force) { force = it }
            Text("Requires the astrometry catalog index files to be available on the device.", fontSize = 9.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
fun StarDesaturateDialog(controller: SirilController, onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    SirilDialogFrame(
        title = "Desaturate Stars", onClose = onClose, closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                scope.launch { controller.desaturateStars() }
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text(
                "Recovers colour in clipped (white) star cores using the surrounding " +
                    "star profile. Works on RGB images; the image itself is modified.",
                fontSize = 10.sp
            )
        }
    }
}

@Composable
fun SyntheticStarsDialog(controller: SirilController, onClose: () -> Unit) {
    var radius by remember { mutableFloatStateOf(4f) }
    var sigma by remember { mutableFloatStateOf(5f) }
    var roundness by remember { mutableFloatStateOf(0.7f) }
    var maxStars by remember { mutableIntStateOf(500) }
    SirilDialogFrame(
        title = "Synthetic Stars", onClose = onClose, closeLabel = "Close",
        actions = {
            TextButton(onClick = onClose) { Text("Close", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            SectionLabel("Star detection settings")
            ParamSlider("Detection radius", radius, "%.1f".format(radius), 2f..20f) { radius = it }
            ParamSlider("Detection sigma", sigma, "%.1f".format(sigma), 1f..20f) { sigma = it }
            ParamSlider("Roundness", roundness, "%.2f".format(roundness), 0.1f..1f) { roundness = it }
            ParamSlider("Max stars", maxStars.toFloat(), "$maxStars", 50f..5000f) {
                maxStars = it.toInt().coerceIn(50, 5000)
            }
            TextButton(onClick = {
                controller.run(
                    "setfindstar -radius=%.2f -sigma=%.2f -roundness=%.2f".format(radius, sigma, roundness),
                    false
                )
            }) { Text("Apply detection settings", fontSize = 11.sp) }
            TextButton(onClick = { controller.run("findstar -maxstars=$maxStars", false) }) {
                Text("Find stars", fontSize = 11.sp)
            }
            TextButton(onClick = { controller.run("clearstar", false) }) {
                Text("Clear star list", fontSize = 11.sp)
            }
            SectionLabel("Star synthesis")
            TextButton(onClick = { controller.run("synthstar", false) }) {
                Text("Full resynthesis", fontSize = 11.sp)
            }
            TextButton(onClick = { controller.run("unclipstars", false) }) {
                Text("Unclip stars", fontSize = 11.sp)
            }
            Text(
                "Full resynthesis replaces the detected stars with synthetic ones. " +
                    "Unclip stars only fixes saturated cores, leaving the rest untouched.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
fun StarRecomposeDialog(controller: SirilController, onClose: () -> Unit) {
    var starImage by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    SirilDialogFrame(
        title = "Star Recomposition", onClose = onClose, closeLabel = "Cancel",
        actions = {
            TextButton(enabled = starImage.isNotBlank(), onClick = {
                val path = if (starImage.contains('/')) starImage
                else java.io.File(controller.workDir, starImage).absolutePath
                scope.launch { controller.recomposeStars(path) }
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text(
                "Combines a star-only image (for example StarNet output) with the " +
                    "currently loaded starless image using a screen blend. Both images " +
                    "must have the same dimensions and number of layers.",
                fontSize = 10.sp
            )
            ParamField("Star image", starImage) { starImage = it }
            Text(
                "Enter a full path or a file name from the working directory.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
fun StarNetDialog(controller: SirilController, onClose: () -> Unit) {
    var stretch by remember { mutableStateOf(false) }
    var upscale by remember { mutableStateOf(false) }
    var stride by remember { mutableIntStateOf(64) }
    SirilDialogFrame(
        title = "StarNet Star Removal", onClose = onClose, closeLabel = "Cancel",
        actions = {
            TextButton(onClick = {
                val sb = StringBuilder("starnet")
                if (stretch) sb.append(" -stretch")
                if (upscale) sb.append(" -upscale")
                sb.append(" -stride=").append(stride)
                controller.run(sb.toString(), false)
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            DialogCheck("Stretch before processing", stretch) { stretch = it }
            DialogCheck("Upscale result", upscale) { upscale = it }
            ParamSlider("Stride", stride.toFloat(), "$stride", 2f..512f) {
                stride = it.toInt().coerceIn(2, 512)
            }
            Text(
                "StarNet requires an external StarNet executable and model to be " +
                    "configured in Siril preferences. Without it the engine will report an error.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}
/** Compact horizontal straighten scale: drag left/right to rotate. */
@Composable
private fun RotationDial(value: Float, onChange: (Float) -> Unit) {
    val currentValue by rememberUpdatedState(value)
    val currentOnChange by rememberUpdatedState(onChange)
    var startX by remember { mutableFloatStateOf(0f) }
    var startValue by remember { mutableFloatStateOf(0f) }

    Row(
        Modifier.fillMaxWidth().height(52.dp)
            .pointerInput(Unit) {
                awaitEachGesture {
                    val down = awaitFirstDown()
                    startX = down.position.x
                    startValue = currentValue
                    down.consume()
                    while (true) {
                        val event = awaitPointerEvent()
                        val change = event.changes.firstOrNull { it.pressed } ?: break
                        currentOnChange((startValue + (change.position.x - startX) / 4f).coerceIn(-45f, 45f))
                        change.consume()
                        if (event.changes.none { it.pressed }) break
                    }
                }
            },
        verticalAlignment = Alignment.CenterVertically
    ) {
        Canvas(Modifier.weight(1f).fillMaxHeight()) {
            val cx = size.width / 2f
            val rx = size.width * 0.46f
            val ry = 13.dp.toPx()
            val baseY = 12.dp.toPx()
            fun arc(t: Float) = androidx.compose.ui.geometry.Offset(cx + t * rx, baseY + (1f - t * t) * ry)
            for (deg in -45..45 step 5) {
                val p = arc(deg / 45f)
                val major = deg % 15 == 0
                val len = if (major) 8.dp.toPx() else 4.dp.toPx()
                drawLine(
                    if (major) Color(0xFFFFFFFF) else Color(0xFF888888),
                    androidx.compose.ui.geometry.Offset(p.x, p.y + 3.dp.toPx()),
                    androidx.compose.ui.geometry.Offset(p.x, p.y + 3.dp.toPx() - len),
                    if (major) 1.6.dp.toPx() else 1f
                )
            }
            val m = arc(currentValue / 45f)
            drawLine(
                Color(0xFFFF8C00),
                androidx.compose.ui.geometry.Offset(m.x, m.y + 5.dp.toPx()),
                androidx.compose.ui.geometry.Offset(m.x, m.y - 10.dp.toPx()),
                2.5.dp.toPx()
            )
        }
        Text(
            "%.1f°".format(value),
            fontSize = 11.sp, fontWeight = FontWeight.Bold,
            modifier = Modifier.width(52.dp), textAlign = TextAlign.End
        )
    }
}

@Composable
private fun IconAction(
    label: String,
    active: Boolean = false,
    onClick: () -> Unit
) {
    Box(
        Modifier.size(38.dp)
            .background(
                if (active) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.surfaceVariant,
                androidx.compose.foundation.shape.RoundedCornerShape(8.dp)
            )
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center
    ) {
        Text(label, fontSize = 16.sp,
            color = if (active) Color.White else MaterialTheme.colorScheme.onSurface)
    }
}

@Composable
private fun AspectChip(label: String, selected: Boolean, onClick: () -> Unit) {
    Box(
        Modifier.padding(end = 3.dp).height(28.dp)
            .background(
                if (selected) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.surfaceVariant,
                androidx.compose.foundation.shape.RoundedCornerShape(6.dp)
            )
            .clickable(onClick = onClick).padding(horizontal = 8.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(label, fontSize = 9.sp,
            color = if (selected) Color.White else MaterialTheme.colorScheme.onSurface)
    }
}

@Composable
fun GeometryDialog(
    controller: SirilController,
    onClose: () -> Unit,
    cropRect: IntArray? = null,
    onCropRectChanged: ((IntArray?) -> Unit)? = null
) {
    var angle by remember { mutableFloatStateOf(0f) }
    var noCrop by remember { mutableStateOf(false) }
    var bin by remember { mutableIntStateOf(2) }
    var factor by remember { mutableFloatStateOf(2f) }
    var ratio by remember { mutableIntStateOf(0) }
    var locked by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }
    var previewEpoch by remember { mutableIntStateOf(0) }
    var baseArea by remember { mutableFloatStateOf(0f) }

    val ratios = listOf("Original", "1:1", "4:3", "3:2", "16:9", "Free")

    fun rotateCommand(): String = "rotate %.2f%s".format(angle, if (noCrop) " -nocrop" else "")

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) {
            ready = true
            if (cropRect == null && onCropRectChanged != null) {
                val w = controller.imageWidth
                val h = controller.imageHeight
                // Full image by default: nothing is cropped until the handles move.
                onCropRectChanged?.invoke(intArrayOf(0, 0, w, h))
                baseArea = (w.toFloat() * h)
            }
        }
    }

    LaunchedEffect(ready, angle, noCrop, previewEpoch) {
        if (!ready) return@LaunchedEffect
        delay(80)
        if (angle < 0.01f) controller.restorePreview()
        else controller.updatePreviewCommand(rotateCommand())
    }

    fun commit(cmd: String) {
        controller.applyAndKeep(cmd, onComplete = {
            previewEpoch++
            angle = 0f; ratio = 0; locked = false; bin = 2; factor = 2f
            onCropRectChanged?.invoke(null)
        })
    }

    fun applyRatio(index: Int) {
        val r = cropRect ?: return
        val iw = controller.imageWidth
        val ih = controller.imageHeight
        val ar = when (index) {
            1 -> 1f; 2 -> 4f / 3f; 3 -> 3f / 2f; 4 -> 16f / 9f
            else -> iw.toFloat() / ih.coerceAtLeast(1)
        }
        // Keep the current selection's AREA constant; only change its shape.
        val area = if (baseArea > 0f) baseArea else (r[2].toFloat() * r[3])
        baseArea = area
        var nw = kotlin.math.sqrt(area * ar).toInt()
        var nh = kotlin.math.sqrt(area / ar).toInt()
        if (nw > iw) { nw = iw; nh = (nw / ar).toInt() }
        if (nh > ih) { nh = ih; nw = (nh * ar).toInt() }
        nw = nw.coerceIn(1, iw)
        nh = nh.coerceIn(1, ih)
        // Keep the selection centred on its current position.
        val cx = r[0] + r[2] / 2f
        val cy = r[1] + r[3] / 2f
        val nx = (cx - nw / 2f).toInt().coerceIn(0, iw - nw)
        val ny = (cy - nh / 2f).toInt().coerceIn(0, ih - nh)
        onCropRectChanged?.invoke(intArrayOf(nx, ny, nw, nh))
    }

    SirilDialogFrame(
        title = "Crop and geometry",
        onClose = { onClose(); controller.finishPreview() },
        closeLabel = "Cancel",
        actions = {}
    ) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            // Action row: rotations, mirrors, straighten lock, apply.
            Row(horizontalArrangement = Arrangement.spacedBy(5.dp),
                verticalAlignment = Alignment.CenterVertically) {
                IconAction("⟳") { commit("rotate 90") }
                IconAction("⟲") { commit("rotate 270") }
                IconAction("180°") { commit("rotate 180") }
                IconAction("↔") { commit("mirrorx") }
                IconAction("↕") { commit("mirrory") }
                IconAction(if (locked) "L" else "U", active = locked) {
                    locked = !locked
                    if (locked) { ratio = 0; applyRatio(0) }
                }
                Spacer(Modifier.weight(1f))
                IconAction("✓") { commit(rotateCommand()) }
            }
            // Straighten scale (also shows the angle value).
            RotationDial(angle) { angle = it }
            // Aspect presets.
            Row(horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                ratios.forEachIndexed { i, label ->
                    AspectChip(label, ratio == i) {
                        ratio = i
                        if (i < ratios.lastIndex) applyRatio(i)
                    }
                }
            }
            // Crop coordinates + commit button.
            val r = cropRect ?: intArrayOf(0, 0, 0, 0)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("x${r[0]} y${r[1]} ${r[2]}×${r[3]}", fontSize = 9.sp,
                    fontFamily = FontFamily.Monospace, modifier = Modifier.weight(1f))
                TextButton(onClick = {
                    org.siril.android.NativeBridge.clearSelection()
                    commit("crop ${r[0]} ${r[1]} ${r[2]} ${r[3]}")
                }, enabled = r[2] > 0 && r[3] > 0) {
                    Text("Crop ▢", fontSize = 10.sp)
                }
            }
            // Binning / resampling in two tight rows.
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Bin", fontSize = 10.sp, modifier = Modifier.width(34.dp))
                StepButton("\u2212") { bin = (bin - 1).coerceIn(1, 8) }
                Text("$bin", fontSize = 10.sp, fontFamily = FontFamily.Monospace,
                    modifier = Modifier.width(22.dp), textAlign = TextAlign.Center)
                StepButton("+") { bin = (bin + 1).coerceIn(1, 8) }
                TextButton(onClick = { commit("binxy $bin") }) { Text("Apply", fontSize = 10.sp) }
                Spacer(Modifier.weight(1f))
                Text("Scale", fontSize = 10.sp, modifier = Modifier.width(38.dp))
                StepButton("\u2212") { factor = (factor - 0.1f).coerceIn(0.1f, 10f) }
                Text("%.1f".format(factor), fontSize = 10.sp, fontFamily = FontFamily.Monospace,
                    modifier = Modifier.width(28.dp), textAlign = TextAlign.Center)
                StepButton("+") { factor = (factor + 0.1f).coerceIn(0.1f, 10f) }
                TextButton(onClick = { commit("resample %.3f".format(factor)) }) {
                    Text("Apply", fontSize = 10.sp)
                }
            }
            DialogCheck("Keep original size", noCrop) { noCrop = it }
        }
    }
}
/** Script manager: lists, imports and runs Siril (.ssf) and Python (.py) scripts. */
@Composable
fun ScriptsDialog(
    controller: SirilController,
    onClose: () -> Unit,
    onScriptsChanged: () -> Unit = {}
) {
    var scripts by remember { mutableStateOf(emptyList<java.io.File>()) }
    var selected by remember { mutableIntStateOf(-1) }
    var output by remember { mutableStateOf("") }
    var args by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()

    fun refresh() {
        val dir = java.io.File(controller.filesDir, "scripts")
        dir.mkdirs()
        scripts = dir.listFiles { f ->
            f.isFile && (f.name.endsWith(".ssf", true) || f.name.endsWith(".py", true))
        }?.sortedBy { it.name.lowercase() } ?: emptyList()
    }

    LaunchedEffect(Unit) { refresh() }

    val importLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments()
    ) { uris ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        scope.launch {
            val paths = controller.importFilesToWork(uris)
            val dir = java.io.File(controller.filesDir, "scripts")
            paths.forEach { src ->
                val f = java.io.File(src)
                val dest = java.io.File(dir, f.name)
                try { f.copyTo(dest, overwrite = true) } catch (_: Exception) {}
            }
            refresh()
            onScriptsChanged()
            output = "Imported ${paths.size} script(s)"
        }
    }
    val folderLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            try {
                val n = controller.importScriptTree(uri)
                refresh()
                onScriptsChanged()
                output = "Imported $n script file(s) from folder"
            } catch (e: Exception) {
                output = "ERROR: ${e.message}"
            }
        }
    }
    val moduleLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments()
    ) { uris ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        scope.launch {
            try {
                val n = controller.installPythonModules(uris)
                output = "Installed $n Python module(s)/wheel(s)"
            } catch (e: Exception) {
                output = "ERROR: ${e.message}"
            }
        }
    }

    SirilDialogFrame(
        title = "Scripts",
        onClose = onClose,
        wide = true,
        actions = {
            TextButton(onClick = { importLauncher.launch(arrayOf("*/*")) }) {
                Text("Import", fontSize = 11.sp)
            }
            TextButton(onClick = {
                val f = scripts.getOrNull(selected)
                if (f != null) {
                    output = "Running ${f.name}…"
                    if (f.name.endsWith(".py", true)) controller.runPython(f.absolutePath, args)
                    else controller.runSirilScript(f.absolutePath)
                }
            }, enabled = selected >= 0) { Text("Run", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                TextButton(onClick = { folderLauncher.launch(null) }) { Text("Folder", fontSize = 10.sp) }
                TextButton(onClick = { moduleLauncher.launch(arrayOf("*/*")) }) { Text("Modules", fontSize = 10.sp) }
            }
            if (scripts.isEmpty()) {
                Text("No scripts found. Import .ssf or .py files.", fontSize = 10.sp)
            } else {
                scripts.forEachIndexed { i, f ->
                    Row(
                        Modifier.fillMaxWidth().height(38.dp)
                            .background(
                                if (i == selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.25f)
                                else Color.Transparent
                            )
                            .clickable { selected = i },
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            if (f.name.endsWith(".py")) "Py " else "Ssf",
                            fontSize = 9.sp, fontWeight = FontWeight.Bold,
                            modifier = Modifier.width(30.dp)
                        )
                        Text(f.name, fontSize = 11.sp, modifier = Modifier.weight(1f))
                        TextButton(onClick = {
                            output = try { f.readText() } catch (e: Exception) { e.message ?: "" }
                        }) { Text("View", fontSize = 10.sp) }
                    }
                }
            }
            if (scripts.getOrNull(selected)?.name?.endsWith(".py", true) == true) {
                ParamField("Arguments", args, labelWidth = 64.dp) { args = it }
            }
            if (output.isNotEmpty()) {
                SectionLabel("Output / source")
                Box(
                    Modifier.fillMaxWidth().heightIn(min = 80.dp, max = 220.dp)
                        .background(Color(0xFF141414)).border(1.dp, Color(0xFF333333)).padding(6.dp)
                ) {
                    ScrollableColumn(Modifier.fillMaxSize()) {
                        Text(output, fontFamily = FontFamily.Monospace, fontSize = 10.sp,
                            color = Color(0xFFD0D0D0))
                    }
                }
            }
        }
    }
}

/** Star detection preferences shared by findstar, PSF, tilt and registration. */
@Composable
fun StarFinderSettingsDialog(controller: SirilController, onClose: () -> Unit) {
    var v by remember { mutableStateOf(FloatArray(12) { 0f }) }
    val profiles = listOf("Gaussian", "Moffat")

    LaunchedEffect(Unit) {
        org.siril.android.NativeBridge.getStarFinderSettings()?.let { v = it.copyOf() }
    }

    fun set(i: Int, value: Float) {
        val next = v.copyOf()
        next[i] = value
        v = next
    }

    SirilDialogFrame(
        title = "Star Detection Settings",
        onClose = onClose,
        actions = {
            TextButton(onClick = {
                org.siril.android.NativeBridge.setStarFinderSettings(v)
                controller.appendLog("Star detection settings updated")
            }) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            ChoiceRow("Profile", profiles, if (v[7] == 0f) 0 else 1) {
                set(7, if (it == 0) 0f else 1f)
            }
            ParamField("Detection radius", v[0].toInt().toString(), labelWidth = 110.dp) {
                set(0, it.toIntOrNull()?.toFloat() ?: v[0])
            }
            ParamField("Sigma", "%.2f".format(v[1]), labelWidth = 110.dp) {
                set(1, it.toFloatOrNull() ?: v[1])
            }
            ParamField("Roundness", "%.2f".format(v[2]), labelWidth = 110.dp) {
                set(2, it.toFloatOrNull() ?: v[2])
            }
            ParamField("Convergence", v[5].toInt().toString(), labelWidth = 110.dp) {
                set(5, it.toIntOrNull()?.toFloat() ?: v[5])
            }
            DialogCheck("Relax checks", v[6] != 0f) { set(6, if (it) 1f else 0f) }
            SectionLabel("Photometry")
            ParamField("Focal length", "%.1f".format(v[3]), labelWidth = 110.dp) {
                set(3, it.toFloatOrNull() ?: v[3])
            }
            ParamField("Pixel size", "%.2f".format(v[4]), labelWidth = 110.dp) {
                set(4, it.toFloatOrNull() ?: v[4])
            }
            ParamField("Min beta", "%.2f".format(v[8]), labelWidth = 110.dp) {
                set(8, it.toFloatOrNull() ?: v[8])
            }
            ParamField("Min area", "%.1f".format(v[9]), labelWidth = 110.dp) {
                set(9, it.toFloatOrNull() ?: v[9])
            }
            ParamField("Max area", "%.1f".format(v[10]), labelWidth = 110.dp) {
                set(10, it.toFloatOrNull() ?: v[10])
            }
            ParamField("Max radius", "%.1f".format(v[11]), labelWidth = 110.dp) {
                set(11, it.toFloatOrNull() ?: v[11])
            }
        }
    }
}

/** Photometry controls: star detection, magnitude reference and star-list clearing. */
@Composable
fun PhotometryDialog(controller: SirilController, onClose: () -> Unit) {
    var x by remember { mutableStateOf("0") }
    var y by remember { mutableStateOf("0") }
    var size by remember { mutableStateOf("40") }
    var magnitude by remember { mutableStateOf("") }
    var output by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()

    fun runCmd(cmd: String) {
        scope.launch { output = controller.captureCommand(cmd) }
    }

    SirilDialogFrame(
        title = "Photometry",
        onClose = onClose,
        actions = {
            TextButton(onClick = { runCmd("clearstar") }) { Text("Clear", fontSize = 11.sp) }
            TextButton(onClick = { runCmd("findstar") }) { Text("Find Stars", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text(
                "Enter a small rectangle around one star to set its magnitude reference.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                ParamField("x", x, labelWidth = 30.dp) { x = it }
                ParamField("y", y, labelWidth = 30.dp) { y = it }
                ParamField("size", size, labelWidth = 40.dp) { size = it }
            }
            ParamField("Magnitude", magnitude, labelWidth = 70.dp) { magnitude = it }
            TextButton(onClick = {
                val sx = x.toIntOrNull() ?: 0
                val sy = y.toIntOrNull() ?: 0
                val s = size.toIntOrNull()?.coerceIn(1, 300) ?: 40
                org.siril.android.NativeBridge.setSelection(sx, sy, s, s)
                val mag = magnitude.toFloatOrNull()
                if (mag != null) runCmd("setmag %.4f".format(mag))
                else output = "Enter a valid magnitude"
            }) { Text("Set Reference", fontSize = 11.sp) }
            if (output.isNotEmpty()) {
                SectionLabel("Result")
                Box(
                    Modifier.fillMaxWidth().heightIn(min = 80.dp, max = 200.dp)
                        .background(Color(0xFF141414)).border(1.dp, Color(0xFF333333)).padding(6.dp)
                ) {
                    ScrollableColumn(Modifier.fillMaxSize()) {
                        Text(output, fontFamily = FontFamily.Monospace, fontSize = 10.sp,
                            color = Color(0xFFD0D0D0))
                    }
                }
            }
        }
    }
}

/** Shared dialog that runs a CLI command and shows its captured console text. */
@Composable
private fun CommandOutputDialog(
    title: String,
    command: String,
    controller: SirilController,
    onClose: () -> Unit,
    runLabel: String = "Run",
    clearCommand: String? = null,
    wide: Boolean = false,
    help: String? = null
) {
    var output by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()

    fun execute(cmd: String) {
        scope.launch { output = controller.captureCommand(cmd) }
    }

    LaunchedEffect(command) { execute(command) }

    SirilDialogFrame(
        title = title,
        onClose = onClose,
        wide = wide,
        actions = {
            if (clearCommand != null) {
                TextButton(onClick = { execute(clearCommand) }) { Text("Clear", fontSize = 11.sp) }
            }
            TextButton(onClick = { execute(command) }) { Text(runLabel, fontSize = 11.sp) }
        }
    ) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (help != null) {
                Text(help, fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Box(
                Modifier.fillMaxWidth().heightIn(min = 120.dp, max = 280.dp)
                    .background(Color(0xFF141414))
                    .border(1.dp, Color(0xFF333333))
                    .padding(6.dp)
            ) {
                ScrollableColumn(Modifier.fillMaxWidth()) {
                    Text(
                        output.ifEmpty { "No data." },
                        fontFamily = FontFamily.Monospace,
                        fontSize = 10.sp,
                        color = Color(0xFFD0D0D0)
                    )
                }
            }
        }
    }
}

/** Evaluate Noise (Image Analysis -> Evaluate Noise): `bgnoise`. */
@Composable
fun EvaluateNoiseDialog(controller: SirilController, onClose: () -> Unit) {
    CommandOutputDialog(
        title = "Evaluate Noise",
        command = "bgnoise",
        controller = controller,
        onClose = onClose,
        runLabel = "Evaluate",
        help = "Estimates the background noise of the loaded image (per channel)."
    )
}

/** Tilt (Image Analysis -> Tilt): `tilt`, optionally `tilt clear`. */
@Composable
fun TiltDialog(controller: SirilController, onClose: () -> Unit) {
    CommandOutputDialog(
        title = "Tilt",
        command = "tilt",
        controller = controller,
        onClose = onClose,
        runLabel = "Evaluate",
        clearCommand = "tilt clear",
        help = "Computes the field tilt from the image WCS header. Requires a plate-solved image."
    )
}

/** Distortion (Image Analysis -> Distortion): `disto`, optionally `disto clear`. */
@Composable
fun DistoDialog(controller: SirilController, onClose: () -> Unit) {
    CommandOutputDialog(
        title = "Distortion",
        command = "disto",
        controller = controller,
        onClose = onClose,
        runLabel = "Evaluate",
        clearCommand = "disto clear",
        help = "Computes the optical distortion from the image WCS header. Requires a plate-solved image."
    )
}

/** Dynamic PSF: define a star ROI on the preview, then fit a PSF model. */
@Composable
fun DynamicPsfDialog(
    controller: SirilController,
    onClose: () -> Unit,
    roi: IntArray? = null,
    onRoiChanged: ((IntArray?) -> Unit)? = null
) {
    var channel by remember { mutableIntStateOf(0) }
    var output by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val channels = listOf("Layer 0 (Red / Mono)", "Layer 1 (Green)", "Layer 2 (Blue)")

    fun updateSelection() {
        val r = roi ?: return
        org.siril.android.NativeBridge.setSelection(r[0], r[1], r[2], r[3])
    }

    fun computePsf() {
        scope.launch {
            updateSelection()
            output = controller.captureCommand("psf $channel")
        }
    }

    fun detectStars() {
        scope.launch { output = controller.captureCommand("findstar") }
    }

    LaunchedEffect(Unit) {
        if (roi == null && onRoiChanged != null && controller.imageWidth > 0) {
            val w = controller.imageWidth
            val h = controller.imageHeight
            onRoiChanged?.invoke(intArrayOf(w / 2 - 40, h / 2 - 40, 80, 80))
        }
    }

    SirilDialogFrame(
        title = "Dynamic PSF",
        onClose = { onRoiChanged?.invoke(null); onClose() },
        wide = true,
        actions = {
            TextButton(onClick = { detectStars() }) { Text("Detect Stars", fontSize = 11.sp) }
            TextButton(onClick = { computePsf() }) { Text("PSF", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text(
                "Drag the cyan rectangle on the preview around a single star " +
                    "(at most 300×300 px), then press PSF.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            ChoiceRow("Channel", channels, channel) { channel = it }
            val r = roi ?: intArrayOf(0, 0, 0, 0)
            Text(
                "ROI  x=${r[0]}  y=${r[1]}  w=${r[2]}  h=${r[3]}",
                fontSize = 10.sp, fontFamily = FontFamily.Monospace
            )
            TextButton(onClick = {
                val w = controller.imageWidth
                val h = controller.imageHeight
                onRoiChanged?.invoke(intArrayOf(w / 2 - 40, h / 2 - 40, 80, 80))
            }) { Text("Centre 80×80 ROI", fontSize = 11.sp) }
            SectionLabel("Result")
            Box(
                Modifier.fillMaxWidth().heightIn(min = 100.dp, max = 220.dp)
                    .background(Color(0xFF141414))
                    .border(1.dp, Color(0xFF333333))
                    .padding(6.dp)
            ) {
                ScrollableColumn(Modifier.fillMaxWidth()) {
                    Text(
                        output.ifEmpty { "No PSF computed yet." },
                        fontFamily = FontFamily.Monospace,
                        fontSize = 10.sp,
                        color = Color(0xFFD0D0D0)
                    )
                }
            }
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Live Stacking, ICC, CCD Inspector and Wavelet dialogs.                    */
/* ------------------------------------------------------------------------- */

/** Live Stacking driven by Siril's headless start_ls/livestack/stop_ls CLI. */
@Composable
fun LiveStackingDialog(controller: SirilController, onClose: () -> Unit) {
    var started by remember { mutableStateOf(false) }
    var darkPath by remember { mutableStateOf("") }
    var flatPath by remember { mutableStateOf("") }
    var rotate by remember { mutableStateOf(false) }
    var bits32 by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("Not started") }
    var queued by remember { mutableIntStateOf(0) }
    val scope = rememberCoroutineScope()

    val frameLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments()
    ) { uris ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        scope.launch {
            val paths = controller.importFilesToWork(uris)
            paths.forEach { controller.run("livestack \"$it\"", false) }
            queued += paths.size
            status = "Queued $queued frame(s)"
        }
    }
    val darkLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) scope.launch {
            darkPath = controller.importFilesToWork(listOf(uri)).firstOrNull() ?: ""
        }
    }
    val flatLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) scope.launch {
            flatPath = controller.importFilesToWork(listOf(uri)).firstOrNull() ?: ""
        }
    }

    SirilDialogFrame(
        title = "Live Stacking",
        onClose = { if (started) controller.run("stop_ls", false); onClose() },
        actions = {
            TextButton(onClick = {
                val cmd = StringBuilder("start_ls")
                if (darkPath.isNotEmpty()) cmd.append(" -dark=\"$darkPath\"")
                if (flatPath.isNotEmpty()) cmd.append(" -flat=\"$flatPath\"")
                if (rotate) cmd.append(" -rotate")
                if (bits32) cmd.append(" -32bits")
                controller.run(cmd.toString(), false)
                started = true
                queued = 0
                status = "Running — add frames"
            }) { Text("Start", fontSize = 11.sp) }
            TextButton(onClick = { frameLauncher.launch(arrayOf("*/*")) }) {
                Text("Add Frames", fontSize = 11.sp)
            }
            TextButton(onClick = {
                controller.run("stop_ls", false)
                started = false
                status = "Stopped"
            }) { Text("Stop", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text("Status: $status", fontSize = 11.sp, fontWeight = FontWeight.Bold)
            Text(
                "Progress and per-frame messages appear in the Console tab.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            DialogCheck("Shift-register (rotate)", rotate) { rotate = it }
            DialogCheck("32-bit stacking", bits32) { bits32 = it }
            SectionLabel("Calibration frames (optional)")
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Dark", fontSize = 11.sp, modifier = Modifier.width(44.dp))
                Text(
                    darkPath.ifEmpty { "none" }, fontSize = 9.sp,
                    modifier = Modifier.weight(1f), maxLines = 1
                )
                TextButton(onClick = { darkLauncher.launch(arrayOf("*/*")) }) {
                    Text("…", fontSize = 11.sp)
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Flat", fontSize = 11.sp, modifier = Modifier.width(44.dp))
                Text(
                    flatPath.ifEmpty { "none" }, fontSize = 9.sp,
                    modifier = Modifier.weight(1f), maxLines = 1
                )
                TextButton(onClick = { flatLauncher.launch(arrayOf("*/*")) }) {
                    Text("…", fontSize = 11.sp)
                }
            }
        }
    }
}

/** ICC Tool: assign / convert / remove a colour profile on the loaded image. */
@Composable
fun IccToolDialog(controller: SirilController, onClose: () -> Unit) {
    val profiles = listOf("srgb", "srgblinear", "rec2020", "rec2020linear", "linear", "working")
    val intents = listOf("Perceptual", "Relative Colorimetric", "Saturation", "Absolute Colorimetric")
    var profile by remember { mutableIntStateOf(0) }
    var intent by remember { mutableIntStateOf(1) }

    SirilDialogFrame(title = "ICC Tool", onClose = onClose, actions = {
        TextButton(onClick = { controller.run("icc_remove", false) }) { Text("Remove", fontSize = 11.sp) }
        TextButton(onClick = { controller.run("icc_assign ${profiles[profile]}", false) }) {
            Text("Assign", fontSize = 11.sp)
        }
        TextButton(onClick = {
            controller.run("icc_convert_to ${profiles[profile]} $intent", false)
        }) { Text("Convert", fontSize = 11.sp) }
    }) {
        DialogBody {
            ChoiceRow("Profile", profiles, profile) { profile = it }
            ChoiceRow("Intent", intents, intent) { intent = it }
            Text(
                "Assign tags a profile without changing pixels. Convert transforms " +
                    "pixel values into the chosen colour space. Remove drops the profile.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

/** CCD Inspector: compact image-quality summary from several CLI analyses. */
@Composable
fun CcdInspectorDialog(controller: SirilController, onClose: () -> Unit) {
    var output by remember { mutableStateOf("") }
    var running by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun analyze() {
        scope.launch {
            running = true
            val sb = StringBuilder()
            for ((label, cmd) in listOf(
                "Background" to "bg",
                "Noise" to "bgnoise",
                "Stars" to "findstar",
                "Tilt" to "tilt",
                "Distortion" to "disto"
            )) {
                sb.append("=== $label ===\n")
                sb.append(controller.captureCommand(cmd)).append("\n\n")
                output = sb.toString()
            }
            running = false
        }
    }

    LaunchedEffect(Unit) { analyze() }

    SirilDialogFrame(
        title = "CCD Inspector",
        onClose = onClose,
        wide = true,
        actions = {
            TextButton(onClick = { analyze() }, enabled = !running) {
                Text(if (running) "Running…" else "Analyze", fontSize = 11.sp)
            }
        }
    ) {
        DialogBody {
            Box(
                Modifier.fillMaxWidth().heightIn(min = 140.dp, max = 300.dp)
                    .background(Color(0xFF141414))
                    .border(1.dp, Color(0xFF333333))
                    .padding(6.dp)
            ) {
                ScrollableColumn(Modifier.fillMaxWidth()) {
                    Text(
                        output.ifEmpty { "Analyzing…" },
                        fontFamily = FontFamily.Monospace,
                        fontSize = 10.sp,
                        color = Color(0xFFD0D0D0)
                    )
                }
            }
        }
    }
}

/** Wavelet decomposition and layer-weight editing with live preview. */
@Composable
fun WaveletDialog(controller: SirilController, onClose: () -> Unit) {
    val types = listOf("Linear", "B-Spline")
    var layers by remember { mutableIntStateOf(4) }
    var type by remember { mutableIntStateOf(1) }
    var weights by remember { mutableStateOf(List(7) { 1f }) }
    var decomposed by remember { mutableStateOf(false) }
    var previewReady by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    // wrecons' native coefficient array is fixed at 7 entries.
    val maxPlan = kotlin.math.min(7, kotlin.math.max(
        1, (kotlin.math.ln(min(controller.imageWidth, controller.imageHeight).toDouble()) /
            kotlin.math.ln(2.0) - 2).toInt()
    ))

    fun weightsCmd(): String =
        "wrecons " + (0 until layers).joinToString(" ") { "%.4f".format(weights[it]) }

    LaunchedEffect(Unit) {
        if (controller.beginPreview()) previewReady = true
    }

    // Live preview of the current layer weights. The coefficient files stay
    // on disk, so restoring the backup then running wrecons is enough.
    LaunchedEffect(previewReady, decomposed, layers, weights) {
        if (!previewReady || !decomposed) return@LaunchedEffect
        delay(80)
        controller.updatePreviewCommand(weightsCmd())
    }

    fun decompose() {
        scope.launch {
            val n = layers.coerceIn(1, maxPlan)
            val out = controller.captureCommand("wavelet $n ${type + 1}")
            if (out.contains("Error", ignoreCase = true)) {
                status = out.lines().first { it.contains("Error", ignoreCase = true) }
            } else {
                decomposed = true
                weights = List(7) { 1f }
                status = "Decomposed into $n layers"
                controller.refreshPreview()
            }
        }
    }

    SirilDialogFrame(
        title = "Wavelet Processing",
        onClose = { controller.finishPreview(); onClose() },
        closeLabel = "Cancel",
        actions = {
            TextButton(onClick = { decompose() }) { Text("Decompose", fontSize = 11.sp) }
            TextButton(onClick = {
                controller.applyAndKeep(weightsCmd(), onComplete = {
                    weights = List(7) { 1f }
                    status = "Applied"
                })
            }, enabled = decomposed) { Text("Apply", fontSize = 11.sp) }
        }
    ) {
        DialogBody {
            Text(
                "Decompose the image into wavelet layers, then adjust each layer's " +
                    "weight. Preview updates live; Apply commits and keeps the panel open.",
                fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            SpinParam("Layers", "$layers",
                onDec = { layers = (layers - 1).coerceIn(1, maxPlan); decomposed = false },
                onInc = { layers = (layers + 1).coerceIn(1, maxPlan); decomposed = false },
                slider = {
                    CompactSlider(layers.toFloat(), {
                        layers = it.toInt().coerceIn(1, maxPlan); decomposed = false
                    }, 1f..maxPlan.toFloat(), Modifier.fillMaxWidth())
                })
            ChoiceRow("Wavelet type", types, type) { type = it; decomposed = false }
            TextButton(onClick = { decompose() }) { Text("Decompose", fontSize = 11.sp) }
            if (decomposed) {
                SectionLabel("Layer weights")
                for (i in 0 until layers) {
                    Column(verticalArrangement = Arrangement.spacedBy(0.dp)) {
                        Text("Layer ${i + 1}", fontSize = 10.sp)
                        CompactSlider(weights[i], {
                            val next = weights.toMutableList()
                            next[i] = it
                            weights = next
                        }, 0f..3f, Modifier.fillMaxWidth())
                    }
                }
                TextButton(onClick = { weights = List(7) { 1f } }) {
                    Text("Reset weights", fontSize = 11.sp)
                }
            }
            if (status.isNotEmpty()) Text(status, fontSize = 10.sp, fontWeight = FontWeight.Bold)
        }
    }
}
/** Exports a sequence's statistics or FITS keywords to a CSV document. */
@Composable
fun SequenceExportDialog(controller: SirilController, onClose: () -> Unit) {
    var seqIndex by remember { mutableIntStateOf(0) }
    var kind by remember { mutableIntStateOf(0) }
    var keyword by remember { mutableStateOf("DATE-OBS") }
    val kinds = listOf("Statistics", "FITS Header")
    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("text/csv")
    ) { uri ->
        if (uri != null && controller.sequences.isNotEmpty()) {
            val name = controller.sequences[seqIndex.coerceIn(0, controller.sequences.lastIndex)]
            controller.exportSequenceCsv(uri, name, kinds[kind], keyword)
        }
    }

    SirilDialogFrame(title = "Export Sequence", onClose = onClose, actions = {
        TextButton(onClick = {
            launcher.launch(
                (controller.sequences.getOrNull(seqIndex) ?: "sequence") +
                    if (kind == 0) "_stats.csv" else "_header.csv"
            )
        }, enabled = controller.sequences.isNotEmpty()) { Text("Export", fontSize = 11.sp) }
    }) {
        DialogBody {
            if (controller.sequences.isEmpty()) {
                Text(
                    "No sequences found in the working directory. Convert or stack " +
                        "some images first.",
                    fontSize = 10.sp
                )
            } else {
                Text("Sequence", fontSize = 11.sp)
                ChoiceRow("Sequence", controller.sequences, seqIndex) { seqIndex = it }
                ChoiceRow("Export", kinds, kind) { kind = it }
                if (kind == 1) {
                    Text("FITS keyword", fontSize = 11.sp)
                    BasicTextField(
                        value = keyword,
                        onValueChange = { keyword = it },
                        singleLine = true,
                        textStyle = TextStyle(fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface),
                        modifier = Modifier.fillMaxWidth().height(28.dp)
                            .background(MaterialTheme.colorScheme.surface)
                            .border(1.dp, MaterialTheme.colorScheme.outline)
                            .padding(horizontal = 6.dp, vertical = 6.dp)
                    )
                }
                Text(
                    "Statistics writes one row per frame with mean/median/sigma/noise. " +
                        "FITS Header writes the selected keyword for every frame.",
                    fontSize = 9.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

/** Renders one or more series from a Siril profile .dat file. */
@Composable
private fun ProfilePlot(series: List<List<Float>>, channel: Int) {
    Canvas(
        Modifier.fillMaxWidth().height(170.dp)
            .background(Color(0xFF141414))
            .border(1.dp, Color(0xFF333333))
    ) {
        val rows = series.filter { it.size >= 2 }
        if (rows.isEmpty()) return@Canvas
        val xs = rows.map { it[0] }
        val ys = rows.mapNotNull { it.getOrNull(channel + 1) }
        if (ys.isEmpty()) return@Canvas
        val xmin = xs.minOrNull() ?: return@Canvas
        val xmax = xs.maxOrNull() ?: return@Canvas
        val ymin = ys.minOrNull() ?: return@Canvas
        val ymax = ys.maxOrNull() ?: return@Canvas
        val xspan = (xmax - xmin).coerceAtLeast(1e-6f)
        val yspan = (ymax - ymin).coerceAtLeast(1e-6f)
        val pad = 8.dp.toPx()

        // Grid lines
        for (i in 0..4) {
            val y = pad + (size.height - 2 * pad) * i / 4f
            drawLine(Color(0xFF333333), Offset(0f, y), Offset(size.width, y))
        }

        val path = Path()
        path.smoothThrough(rows.mapNotNull { row ->
            val yv = row.getOrNull(channel + 1) ?: return@mapNotNull null
            val x = pad + (row[0] - xmin) / xspan * (size.width - 2 * pad)
            val y = size.height - pad - (yv - ymin) / yspan * (size.height - 2 * pad)
            androidx.compose.ui.geometry.Offset(x, y)
        })
        val curveColor = when (channel) {
            0 -> Color(0xFFFF5252)
            1 -> Color(0xFF66BB6A)
            else -> Color(0xFF42A5F5)
        }
        drawPath(path, curveColor, style = Stroke(width = 2.dp.toPx()))
    }
}

/** Cut Profile: plots pixel intensity along a line drawn on the preview. */
@Composable
fun CutProfileDialog(controller: SirilController, onClose: () -> Unit) {
    var x1 by remember { mutableStateOf("0") }
    var y1 by remember { mutableStateOf("0") }
    var x2 by remember { mutableStateOf("0") }
    var y2 by remember { mutableStateOf("0") }
    var channel by remember { mutableIntStateOf(0) }
    var series by remember { mutableStateOf(emptyList<List<Float>>()) }
    var status by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val channels = listOf("Red / Mono", "Green", "Blue")

    LaunchedEffect(Unit) {
        x2 = (controller.imageWidth - 1).toString()
        y1 = (controller.imageHeight / 2).toString()
        y2 = (controller.imageHeight / 2).toString()
    }

    fun plot() {
        scope.launch {
            val tmp = java.io.File(controller.filesDir, "work/cut_profile_${System.currentTimeMillis()}.dat")
            val cmd = "profile -from=$x1,$y1 -to=$x2,$y2 -savedat -filename=\"${tmp.absolutePath}\""
            controller.captureCommand(cmd)
            series = try {
                tmp.readLines()
                    .filter { it.isNotBlank() && !it.startsWith("#") }
                    .map { line -> line.trim().split(Regex("\\s+")).mapNotNull { it.toFloatOrNull() } }
                    .filter { it.size >= 2 }
            } catch (e: Exception) { emptyList() }
            status = if (series.isEmpty()) "No profile data — check the coordinates." else "${series.size} samples"
        }
    }

    SirilDialogFrame(title = "Cut Profile", onClose = onClose, wide = true, actions = {
        TextButton(onClick = { plot() }) { Text("Plot", fontSize = 11.sp) }
    }) {
        DialogBody {
            ParamField("From x", x1, labelWidth = 64.dp) { x1 = it }
            ParamField("From y", y1, labelWidth = 64.dp) { y1 = it }
            ParamField("To x", x2, labelWidth = 64.dp) { x2 = it }
            ParamField("To y", y2, labelWidth = 64.dp) { y2 = it }
            ChoiceRow("Channel", channels, channel) { channel = it }
            if (status.isNotEmpty()) Text(status, fontSize = 10.sp, fontWeight = FontWeight.Bold)
            ProfilePlot(series, channel)
        }
    }
}

/**
 * Maps a Siril window id to its dialog. When composed inside the right-hand
 * processing pane, [LocalDockedDialog] makes the frames render inline.
 */
@Composable
fun PostProcessingDialogHost(
    id: String,
    controller: SirilController,
    onClose: () -> Unit,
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
    onScriptsChanged: () -> Unit = {}
) {
    when (id) {
        "win.asinh-processing" -> AsinhDialog(controller, onClose)
        "win.histo-processing" -> HistogramDialog(controller, onClose)
        "win.payne-processing" -> GhtDialog(controller, onClose)
        "win.curves-processing" -> CurvesDialog(controller, onClose)
        "win.pixel-math" -> PixelMathDialog(controller, onClose)
        "win.saturation-processing" -> SaturationDialog(controller, onClose)
        "win.remove-green-processing" -> RemoveGreenDialog(controller, onClose)
        "win.background-extr-processing" -> BackgroundExtractionDialog(
            controller, onClose, backgroundComputed, onBackgroundComputedChanged,
            backgroundEraseMode, onBackgroundEraseModeChanged,
            onBackgroundCommandChanged, onBackgroundSamplesChanged, onBackgroundSamplesPerLineChanged
        )
        "win.clahe-processing" -> ClaheDialog(controller, onClose)
        "win.cosmetic-processing" -> CosmeticCorrectionDialog(controller, onClose)
        "win.pcc-processing", "win.color-calib-processing" -> PccDialog(controller, onClose)
        "win.spcc-processing" -> SpccDialog(controller, onClose)
        "win.linearmatch-processing" -> LinearMatchDialog(controller, onClose)
        "win.astrometry" -> PlateSolveDialog(controller, onClose)
        "win.evaluate-noise" -> EvaluateNoiseDialog(controller, onClose)
        "win.ccd-inspector" -> CcdInspectorDialog(controller, onClose)
        "win.icc-tool" -> IccToolDialog(controller, onClose)
        "win.wavelets-processing", "win.split-wavelets-processing" -> WaveletDialog(controller, onClose)
        "win.show-tilt" -> TiltDialog(controller, onClose)
        "win.show-disto" -> DistoDialog(controller, onClose)
        "win.dyn-psf" -> DynamicPsfDialog(controller, onClose, roi, onRoiChanged)
        "win.star-desaturate" -> StarDesaturateDialog(controller, onClose)
        "win.star-synthetic" -> SyntheticStarsDialog(controller, onClose)
        "win.starnet-processing" -> StarNetDialog(controller, onClose)
        "win.star-remix-processing" -> StarRecomposeDialog(controller, onClose)
        "win.geometry-tools" -> GeometryDialog(controller, onClose, cropRect, onCropRectChanged)
        "win.fix-banding-processing" -> FixBandingDialog(controller, onClose)
        "win.unpurple-processing" -> UnpurpleDialog(controller, onClose)
        "win.resample-processing" -> ResampleDialog(controller, onClose)
        "win.binning-processing" -> BinningDialog(controller, onClose)
        "win.rotation-processing" -> RotationDialog(controller, onClose)
        "win.rgradient-processing" -> RgradientDialog(controller, onClose)
        "win.denoise-processing" -> DenoiseDialog(controller, onClose)
        "win.epf-processing" -> EpfDialog(controller, onClose)
        "win.deconvolution-processing" -> DeconvolutionDialog(controller, onClose)
        "win.medianfilter-processing" -> MedianDialog(controller, onClose)
        "win.split-channel-processing" -> SplitChannelsDialog(controller, onClose)
        "win.rgb-compositing-processing" -> RgbCompositingDialog(controller, onClose)
        "win.ccm-processing" -> CcmDialog(controller, onClose)
        "win.fft-processing" -> FftDialog(controller, onClose)
        "win.split-cfa-processing" -> SplitCfaDialog(controller, onClose)
        "win.merge-cfa-processing" -> MergeCfaDialog(controller, onClose)
        "save-as" -> SaveAsDialog(controller, onClose)
        "win.sequence-export" -> SequenceExportDialog(controller, onClose)
        "win.cut-profile" -> CutProfileDialog(controller, onClose)
        "scripts-manager" -> ScriptsDialog(controller, onClose) { onScriptsChanged() }
        "win.star-detection-settings" -> StarFinderSettingsDialog(controller, onClose)
        "win.photometry-controls" -> PhotometryDialog(controller, onClose)
        else -> NotPortedDialog(id, onClose)
    }
}
