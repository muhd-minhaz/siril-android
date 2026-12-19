package org.siril.android

import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import androidx.documentfile.provider.DocumentFile
import android.util.Log
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.util.zip.ZipInputStream
import java.net.URL
import org.json.JSONArray

/**
 * Holds the engine session and the UI-visible state. All Siril calls go through
 * the native bridge; this class only marshals them to coroutines.
 */
class SirilController(
    private val context: Context,
    private val scope: CoroutineScope
) {
    val logs = mutableStateListOf<String>()

    var busy by mutableStateOf(false)
    var currentCommand by mutableStateOf("")
    private var lastUndoEpoch: Int = 0

    /** Snapshot of the recent console log lines for display in popups. */
    fun logsSnapshot(): List<String> = synchronized(logs) { logs.toList().takeLast(8) }

    var status by mutableStateOf("Initializing Siril…")
        private set
    var preview by mutableStateOf<Bitmap?>(null)
        private set
    var imageInfo by mutableStateOf("")
        private set
    var imageWidth by mutableStateOf(0)
        private set
    var imageHeight by mutableStateOf(0)
        private set
    var imageLayers by mutableStateOf(0)
        private set

    /** Absolute paths of image files available for conversion. */
    val importedFiles = mutableStateListOf<String>()

    /** Sequences (``.seq`` files) found in the working directory. */
    val sequences = mutableStateListOf<String>()

    /** Engine working directory (com.wd), refreshed with the sequence list. */
    var currentDir by mutableStateOf("")
        private set

    /** Name of the sequence currently loaded in the engine, or null. */
    var loadedSequence by mutableStateOf<String?>(null)
        private set

    private var initialized = false
    private val mainHandler = Handler(Looper.getMainLooper())

    val filesDir: File get() = context.filesDir
    val workDir: File get() = File(context.filesDir, "work").apply { mkdirs() }

    private val imageExtensions = setOf(
        "fit", "fits", "fts", "tif", "tiff", "png", "jpg", "jpeg", "xisf", "jxl",
        "heic", "heif", "avif", "ser", "avi", "bmp", "tga", "ppm", "pgm", "pnm",
        "cr2", "cr3", "nef", "arw", "dng", "raf", "rw2", "orf", "pef", "srw", "raw"
    )

    /** Called from the Compose entry point once. */
    fun init(startCmd: String?, startScript: String?) {
        if (initialized) return
        initialized = true
        Log.i("SirilNative", "init requested")
        NativeBridge.setLogCallback { line ->
            mainHandler.post {
                synchronized(logs) { logs.add(line.trimEnd()) }
            }
        }
        scope.launch {
            val err = withContext(Dispatchers.IO) {
                NativeBridge.init(context.filesDir.absolutePath)
            }
            if (err == null) {
                val qtPort = org.siril.android.ui.QtGuiServer.start()
                NativeBridge.configurePython(
                    context.filesDir.absolutePath,
                    context.applicationInfo.nativeLibraryDir,
                    qtPort
                )
                restoreStarnet()
                NativeBridge.setScriptPaths(
                    arrayOf(
                        File(filesDir, "scripts").absolutePath,
                        workDir.absolutePath
                    )
                )
            }
            val newStatus = err ?: (NativeBridge.version() ?: "Siril ready")
            if (err == null) {
                refreshWorkFiles()
                refreshSequences()
                if (startScript != null) run(startScript, true)
                else if (startCmd != null) run(startCmd, false)
            } else {
                appendLog("ERROR: $err")
            }
            status = newStatus
        }
    }

    fun appendLog(line: String) {
        synchronized(logs) { logs.add(line) }
    }

    fun run(text: String, isScript: Boolean) {
        if (busy) return
        appendLog(if (isScript) "> script $text" else "> $text")
        lastUndoEpoch = NativeBridge.getUndoEpoch()
        busy = true
        currentCommand = text
        scope.launch {
            val err = withContext(Dispatchers.IO) {
                if (isScript) NativeBridge.runScript(text)
                else NativeBridge.runCommand(text)
            }
            if (err != null) appendLog("ERROR: $err")
            busy = false
            currentCommand = ""
            refreshPreview()
            refreshSequences()
        }
    }

    /** Runs an operation that changes the preview while showing the same
     *  processing popup as a normal command (used by e.g. BGE Compute). */
    fun runPreviewWithPopup(
        label: String,
        block: suspend () -> Boolean,
        onDone: ((Boolean) -> Unit)? = null
    ) {
        if (busy) return
        busy = true
        currentCommand = label
        scope.launch {
            val ok = try {
                block()
            } catch (e: Exception) {
                appendLog("ERROR: ${e.message ?: e::class.simpleName}")
                false
            }
            busy = false
            currentCommand = ""
            withContext(Dispatchers.Main) { onDone?.invoke(ok) }
        }
    }

    /** Runs several command lines in order on the engine thread. */
    fun runAll(commands: List<String>) {
        if (commands.isEmpty() || busy) return
        lastUndoEpoch = NativeBridge.getUndoEpoch()
        busy = true
        scope.launch {
            for (cmd in commands) {
                appendLog("> $cmd")
                val err = withContext(Dispatchers.IO) { NativeBridge.runCommand(cmd) }
                if (err != null) {
                    appendLog("ERROR: $err")
                    break
                }
            }
            busy = false
            refreshPreview()
            refreshSequences()
        }
    }

    fun cancel() {
        NativeBridge.cancel()
        appendLog("Cancel requested")
        scope.launch {
            var waited = 0
            while (busy && waited < 100) { delay(100); waited += 100 }
            delay(200)
            if (NativeBridge.getUndoEpoch() > lastUndoEpoch) {
                undo()
                refreshPreview()
                appendLog("Cancelled command undone")
            }
        }
    }

    /** Runs a command and returns the console text it produced. Used by the
     *  text-based dialogs (Statistics, FITS Header, ...). */
    suspend fun captureCommand(cmd: String): String {
        if (busy) return "Another operation is running."
        busy = true
        appendLog("> $cmd")
        val out = withContext(Dispatchers.IO) {
            NativeBridge.runCommandCapture(cmd) ?: ""
        }
        busy = false
        // The command processor echoes "Running command: ..." into the log;
        // the dialogs show only the command's own output.
        return out.lineSequence()
            .filterNot { it.startsWith("Running command:") }
            .joinToString("\n")
            .trim()
    }

    /** Camera metadata used by the Information dialog. */
    suspend fun cameraInfo(): FloatArray? =
        withContext(Dispatchers.IO) { NativeBridge.getCameraInfo() }

    suspend fun setCameraInfo(
        focal: Float, pixelX: Float, pixelY: Float,
        binX: Int, binY: Int, binningUpdate: Boolean
    ) = withContext(Dispatchers.IO) {
        NativeBridge.setCameraInfo(focal, pixelX, pixelY, binX, binY, binningUpdate)
    }

    suspend fun saveCameraDefaults() =
        withContext(Dispatchers.IO) { NativeBridge.saveCameraDefaults() }

    suspend fun clearCameraInfo() =
        withContext(Dispatchers.IO) { NativeBridge.clearCameraInfo() }

    /** Rescans the engine's current working directory for Siril sequence
     *  files, and refreshes which sequence is loaded. */
    fun refreshSequences() {
        scope.launch {
            val (found, cwd, loaded) = withContext(Dispatchers.IO) {
                val cwd = NativeBridge.getCwd().ifEmpty { workDir.absolutePath }
                val names = File(cwd).listFiles { f -> f.isFile && f.name.endsWith(".seq", true) }
                    ?.sortedBy { it.name.lowercase() }
                    ?.map { it.nameWithoutExtension } ?: emptyList()
                Triple(names, cwd, NativeBridge.getSequenceName())
            }
            sequences.clear()
            sequences.addAll(found)
            currentDir = cwd
            loadedSequence = loaded
        }
    }

    /** Loads a .seq sequence like desktop Siril's open-sequence action. */
    fun loadSequence(nameOrPath: String) {
        if (busy || nameOrPath.isBlank()) return
        val full = if (nameOrPath.startsWith("/")) nameOrPath
        else File(currentDir.ifEmpty { workDir.absolutePath }, nameOrPath).absolutePath
        lastUndoEpoch = NativeBridge.getUndoEpoch()
        appendLog("> load_seq $full")
        busy = true
        currentCommand = "load_seq $nameOrPath"
        scope.launch {
            val err = withContext(Dispatchers.IO) { NativeBridge.loadSequence(full) }
            if (err != null) appendLog("ERROR: $err")
            busy = false
            currentCommand = ""
            refreshPreview()
            refreshSequences()
        }
    }

    /** Builds the conversion source list from the working directory, skipping
     *  frames that belong to an already existing sequence. */
    fun refreshWorkFiles() {
        scope.launch {
            val paths = withContext(Dispatchers.IO) { workImageFiles() }
            importedFiles.clear()
            importedFiles.addAll(paths)
        }
    }

    private fun workImageFiles(): List<String> {
        val seqNames = workDir.listFiles { f -> f.isFile && f.name.endsWith(".seq", true) }
            ?.map { it.nameWithoutExtension } ?: emptyList()
        return workDir.listFiles { f -> f.isFile }
            ?.filter { f ->
                f.extension.lowercase() in imageExtensions && !isSequenceFrame(f.name, seqNames)
            }
            ?.sortedBy { it.name.lowercase() }
            ?.map { it.absolutePath } ?: emptyList()
    }

    private fun isSequenceFrame(name: String, seqNames: List<String>): Boolean {
        val base = name.substringBeforeLast('.')
        return seqNames.any { seq ->
            base.startsWith(seq) && base.removePrefix(seq).all { it.isDigit() }
        }
    }

    /** Converts an explicit file list, like the desktop conversion dialog. */
    fun convert(
        files: List<String>,
        destroot: String,
        startIndex: Int,
        outputType: Int,
        debayer: Boolean,
        makeLink: Boolean
    ) {
        if (files.isEmpty() || busy) return
        if (!destroot.matches(Regex("[^/\\\\:*?\"<>|]+"))) {
            appendLog("ERROR: sequence name contains invalid characters")
            return
        }
        busy = true
        scope.launch {
            appendLog("> convert $destroot (${files.size} file(s))")
            val ret = withContext(Dispatchers.IO) {
                NativeBridge.runCommand("cd ${workDir.absolutePath}")
                NativeBridge.convertFiles(
                    files.toTypedArray(), destroot,
                    if (outputType == 0) startIndex.coerceAtLeast(1) else 0,
                    outputType, debayer, makeLink
                )
            }
            if (ret != 0) appendLog("ERROR: conversion failed (code $ret)")
            busy = false
            refreshPreview()
            refreshSequences()
            refreshWorkFiles()
        }
    }

    /** Selects which channel the preview renders (0 composite, 1..3 R/G/B). */
    fun setViewLayer(layer: Int) {
        NativeBridge.setViewLayer(layer)
        refreshPreview()
    }

    fun refreshPreview() {
        scope.launch {
            val (bmp, info, w, h, layers, hist) = withContext(Dispatchers.IO) {
                val iw = NativeBridge.getImageWidth()
                val ih = NativeBridge.getImageHeight()
                val il = NativeBridge.getImageLayers()
                val arr = if (iw > 0 && ih > 0) NativeBridge.getPreview(2048, 2048) else null
                val text = if (iw > 0 && ih > 0)
                    "$iw x $ih, ${if (il == 3) "RGB" else "mono"}"
                else ""
                PreviewResult(
                    arr.toPreviewBitmap(), text, iw, ih, il,
                    if (iw > 0 && ih > 0) NativeBridge.getHistogram() ?: IntArray(768)
                    else IntArray(768)
                )
            }
            preview = bmp
            imageInfo = info
            imageWidth = w
            imageHeight = h
            imageLayers = layers
            histogram = hist
        }
    }

    /** [width, height, ARGB...] as returned by getPreview -> Bitmap. */
    private fun IntArray?.toPreviewBitmap(): Bitmap? {
        if (this == null || size < 2) return null
        val w = this[0]
        val h = this[1]
        if (w <= 0 || h <= 0 || size < 2 + w * h) return null
        return Bitmap.createBitmap(this, 2, w, w, h, Bitmap.Config.ARGB_8888)
    }

    /** Serialises access to the engine's interactive preview backup. */
    private val previewMutex = kotlinx.coroutines.sync.Mutex()

    /** Live RGB histogram of the current engine image. Every preview update
     *  refreshes this, so all stretch dialogs see the channels shift exactly
     *  like desktop Siril while sliders move. */
    var histogram by mutableStateOf(IntArray(768))
        private set

    /** True while a dialog's Apply is committing and restarting the preview.
     *  Preview updates are rejected during this window: otherwise a queued
     *  slider update could stretch the just-committed image a second time. */
    var previewApplying by mutableStateOf(false)
        private set

    private suspend fun refreshHistogram() {
        val h = withContext(Dispatchers.IO) {
            NativeBridge.getHistogram() ?: IntArray(768)
        }
        withContext(Dispatchers.Main) { histogram = h }
    }

    fun histogram(): IntArray = NativeBridge.getHistogram() ?: IntArray(768)

    /** Changes Siril's display mode (view only, never modifies the image). */
    fun setDisplayMode(mode: Int) {
        scope.launch {
            withContext(Dispatchers.IO) { NativeBridge.setDisplayMode(mode) }
            refreshPreview()
        }
    }

    suspend fun beginPreview(): Boolean = previewMutex.withLock {
        val ok = withContext(Dispatchers.IO) { NativeBridge.beginPreview() == 0 }
        if (ok) refreshHistogram()
        ok
    }

    /** Fetches the current engine pixels into [preview] (must hold the mutex). */
    private suspend fun refreshBitmapUnlocked() {
        val bmp = withContext(Dispatchers.IO) {
            NativeBridge.getPreview(2048, 2048).toPreviewBitmap()
        }
        withContext(Dispatchers.Main) { preview = bmp }
    }

    /**
     * Re-applies an asinh stretch to the backup copy and updates the preview
     * bitmap. Called while a slider moves, so it must stay cheap.
     */
    suspend fun updateAsinhPreview(
        stretch: Float, blackPoint: Float, human: Boolean, clipMode: Int
    ): Boolean = previewMutex.withLock {
        if (previewApplying) return@withLock false
        val ok = withContext(Dispatchers.IO) {
            NativeBridge.updateAsinhPreview(stretch, blackPoint, human, clipMode) == 0
        }
        if (ok) {
            refreshBitmapUnlocked()
            refreshHistogram()
        }
        ok
    }

    /** Live MTF (Histogram Transformation) preview. */
    suspend fun updateMtfPreview(
        shadows: Float, midtones: Float, highlights: Float,
        red: Boolean, green: Boolean, blue: Boolean
    ): Boolean = previewMutex.withLock {
        if (previewApplying) return@withLock false
        val ok = withContext(Dispatchers.IO) {
            NativeBridge.updateMtfPreview(shadows, midtones, highlights, red, green, blue) == 0
        }
        if (ok) {
            refreshBitmapUnlocked()
            refreshHistogram()
        }
        ok
    }

    /** Live Generalised Hyperbolic Stretch preview. */
    suspend fun updateGhtPreview(
        B: Float, D: Float, LP: Float, SP: Float, HP: Float, BP: Float,
        stretchType: Int, colourModel: Int, clipMode: Int,
        red: Boolean, green: Boolean, blue: Boolean
    ): Boolean = previewMutex.withLock {
        if (previewApplying) return@withLock false
        val ok = withContext(Dispatchers.IO) {
            NativeBridge.updateGhtPreview(
                B, D, LP, SP, HP, BP, stretchType, colourModel, clipMode,
                red, green, blue
            ) == 0
        }
        if (ok) {
            refreshBitmapUnlocked()
            refreshHistogram()
        }
        ok
    }

    /** Live curve transformation preview. */
    suspend fun updateCurvePreview(
        xs: DoubleArray, ys: DoubleArray, algorithm: Int,
        red: Boolean, green: Boolean, blue: Boolean
    ): Boolean = previewMutex.withLock {
        if (previewApplying) return@withLock false
        val ok = withContext(Dispatchers.IO) {
            NativeBridge.updateCurvePreview(xs, ys, algorithm, red, green, blue) == 0
        }
        if (ok) {
            refreshBitmapUnlocked()
            refreshHistogram()
        }
        ok
    }

    /** Shows the untouched image while a preview session stays open. */
    suspend fun restorePreview(): Boolean = previewMutex.withLock {
        if (previewApplying) return@withLock false
        val ok = withContext(Dispatchers.IO) { NativeBridge.restorePreview() == 0 }
        if (ok) {
            refreshBitmapUnlocked()
            refreshHistogram()
        }
        ok
    }

    /** AutoStretch values computed from the original image, like the desktop
     *  histogram dialog's gear button. */
    suspend fun autostretchParams(): FloatArray? =
        withContext(Dispatchers.IO) { NativeBridge.autostretchParams() }

    /** Generic live preview: runs [cmd] on the restored backup. */
    suspend fun updatePreviewCommand(cmd: String): Boolean = previewMutex.withLock {
        if (previewApplying) return@withLock false
        applyPreviewCommandLocked(cmd)
    }

    /** Internal variant used by Apply, which must run even while applying. */
    private suspend fun applyPreviewCommandLocked(cmd: String): Boolean {
        val ok = withContext(Dispatchers.IO) {
            NativeBridge.updatePreviewCommand(cmd) == 0
        }
        if (ok) {
            refreshBitmapUnlocked()
            refreshHistogram()
        }
        return ok
    }

    /** Generates background extraction samples. Returns 0 on success. */
    suspend fun generateBackgroundSamples(samples: Int, tolerance: Double): Int =
        withContext(Dispatchers.IO) { NativeBridge.generateBackgroundSamples(samples, tolerance) }

    /** Returns the current background sample points as (x, y) pairs. */
    fun getBackgroundSamples(): List<Pair<Int, Int>> {
        val arr = NativeBridge.getBackgroundSamples() ?: return emptyList()
        val out = mutableListOf<Pair<Int, Int>>()
        var i = 0
        while (i + 1 < arr.size) {
            out.add(arr[i] to arr[i + 1])
            i += 2
        }
        return out
    }

    suspend fun addBackgroundSample(x: Int, y: Int): Int =
        withContext(Dispatchers.IO) { NativeBridge.addBackgroundSample(x, y) }

    suspend fun removeBackgroundSample(x: Int, y: Int): Int =
        withContext(Dispatchers.IO) { NativeBridge.removeBackgroundSample(x, y) }

    /** Desaturates clipped stars without changing the rest of the image. */
    suspend fun desaturateStars(): Int = withContext(Dispatchers.IO) {
        NativeBridge.desaturateStars()
    }.also { refreshPreview() }

    suspend fun recomposeStars(path: String): Int = withContext(Dispatchers.IO) {
        NativeBridge.recomposeStars(path)
    }.also { refreshPreview() }

    /** Frees the current sample list (the desktop "Clear" button). */
    suspend fun clearBackgroundSamples(): Int =
        withContext(Dispatchers.IO) { NativeBridge.clearBackgroundSamples() }

    /** Ends the preview session; keep=false restores the original pixels. */
    suspend fun endPreview(keep: Boolean) = previewMutex.withLock {
        withContext(Dispatchers.IO) { NativeBridge.endPreview(keep) }
    }

    /** Undo the last engine operation (same history as the desktop Ctrl+Z). */
    fun undo() = historyAction("undo") { NativeBridge.undoImage() }

    /** Redo the last undone engine operation. */
    fun redo() = historyAction("redo") { NativeBridge.redoImage() }

    private fun historyAction(label: String, call: () -> Int) {
        scope.launch {
            val ok = previewMutex.withLock {
                withContext(Dispatchers.IO) { call() == 0 }
            }
            if (ok) refreshPreview() else appendLog("No further ${label}s available")
        }
    }

    /**
     * Runs a command only for display: the engine snapshot is restored
     * immediately, so the change never touches the loaded image or its history.
     * Used by the AutoStretch display button.
     */
    suspend fun previewOnlyCommand(cmd: String) {
        if (!beginPreview()) return
        updatePreviewCommand(cmd)
        previewMutex.withLock {
            withContext(Dispatchers.IO) { NativeBridge.endPreview(false) }
        }
    }

    /** Commits a curve and keeps the dialog's preview session alive. */
    fun commitCurveAndKeep(
        xs: DoubleArray, ys: DoubleArray, algorithm: Int,
        red: Boolean, green: Boolean, blue: Boolean,
        onComplete: (() -> Unit)? = null
    ) {
        scope.launch {
            previewMutex.withLock {
                withContext(Dispatchers.IO) { NativeBridge.endPreview(false) }
            }
            withContext(Dispatchers.IO) {
                NativeBridge.applyCurve(xs, ys, algorithm, red, green, blue)
            }
            refreshPreview()
            val ok = previewMutex.withLock {
                withContext(Dispatchers.IO) { NativeBridge.beginPreview() } == 0
            }
            if (ok) updateCurvePreview(xs, ys, algorithm, red, green, blue)
            withContext(Dispatchers.Main) { onComplete?.invoke() }
        }
    }

    /**
     * Commits a dialog's command to the image once, then keeps the dialog open
     * by starting a fresh preview session on the updated image.
     */
    fun applyAndKeep(commit: String, previewCmd: String? = null, onComplete: (() -> Unit)? = null) {
        if (busy) return
        lastUndoEpoch = NativeBridge.getUndoEpoch()
        // Block slider-driven previews until the commit and the fresh backup
        // are in place; otherwise a queued update stretches the result twice.
        previewApplying = true
        busy = true
        currentCommand = commit
        scope.launch {
            previewMutex.withLock {
                withContext(Dispatchers.IO) { NativeBridge.endPreview(false) }
            }
            val err = withContext(Dispatchers.IO) { NativeBridge.runCommand(commit) }
            if (err == null) {
                refreshPreview()
                val ok = previewMutex.withLock {
                    withContext(Dispatchers.IO) { NativeBridge.beginPreview() } == 0
                }
                if (ok && previewCmd != null) {
                    previewMutex.withLock { applyPreviewCommandLocked(previewCmd) }
                }
                if (ok) refreshHistogram()
                withContext(Dispatchers.Main) {
                    onComplete?.invoke()
                    previewApplying = false
                    busy = false
                    currentCommand = ""
                }
            } else {
                appendLog("ERROR: $err")
                withContext(Dispatchers.Main) {
                    previewApplying = false
                    busy = false
                    currentCommand = ""
                }
            }
        }
    }

    /**
     * Ends an interactive preview session from outside the dialog's composition
     * (the dialog scope is cancelled as soon as it closes). When [commit] is
     * non-null the command is run afterwards on the restored image, so it is
     * applied exactly once and goes through the normal undo/statistics path.
     */
    fun finishPreview(commit: String? = null) {
        scope.launch {
            previewMutex.withLock {
                withContext(Dispatchers.IO) { NativeBridge.endPreview(false) }
            }
            if (commit != null) run(commit, false) else refreshPreview()
        }
    }

    /**
     * Commits a curve transformation: restores the backup, then writes the
     * curve once on the engine side (recording an undo state) and refreshes.
     */
    fun commitCurve(
        xs: DoubleArray, ys: DoubleArray, algorithm: Int,
        red: Boolean, green: Boolean, blue: Boolean
    ) {
        scope.launch {
            val ok = previewMutex.withLock {
                withContext(Dispatchers.IO) {
                    NativeBridge.endPreview(false)
                    NativeBridge.applyCurve(xs, ys, algorithm, red, green, blue) == 0
                }
            }
            if (ok) {
                appendLog("> curves (${xs.size} points)")
                refreshPreview()
            } else {
                appendLog("ERROR: curves transformation failed")
            }
        }
    }

    /**
     * Saves the current image into [uri] (Save As / Snapshot). Siril writes to
     * a temporary file in the working directory, then the bytes are copied to
     * the SAF document the user picked.
     */
    fun exportImage(uri: Uri, filename: String, format: String, quality: Int) {
        val ext = when (format) {
            "tif" -> ".tif"
            "png" -> ".png"
            "jpg" -> ".jpg"
            else -> ".fits"
        }
        val base = filename.substringAfterLast('/').substringBeforeLast('.')
            .ifBlank { "image" }
        val display = base + ext
        appendLog("> save $display")
        scope.launch {
            val result = withContext(Dispatchers.IO) {
                // The CLI save commands append their own extension (savepng
                // "x" writes x.png), so the engine path must not include it.
                val stem = File(workDir, "export_${System.currentTimeMillis()}_$base").absolutePath
                    .replace("\"", "")
                val tmp = File("$stem$ext")
                val cmd = when (format) {
                    "tif" -> "savetif \"$stem\""
                    "png" -> "savepng \"$stem\""
                    "jpg" -> "savejpg \"$stem\" ${quality.coerceIn(0, 100)}"
                    else -> "save \"$stem.fits\""
                }
                val err = NativeBridge.runCommand(cmd)
                if (err != null)
                    return@withContext err
                if (!tmp.exists())
                    return@withContext "the engine did not produce $display"
                try {
                    context.contentResolver.openOutputStream(uri)?.use { out ->
                        tmp.inputStream().use { it.copyTo(out) }
                    } ?: return@withContext "cannot write the selected document"
                    tmp.delete()
                    null
                } catch (e: Exception) {
                    Log.e("SirilNative", "export failed: $uri", e)
                    e.message ?: "export failed"
                }
            }
            if (result != null) {
                // SAF already created the empty document; remove it so a failed
                // export does not leave a 0-byte file behind.
                try { context.contentResolver.delete(uri, null, null) } catch (_: Exception) {}
                appendLog("ERROR: $result")
            } else appendLog("Saved $display")
        }
    }

    private data class PreviewResult(
        val bitmap: Bitmap?,
        val info: String,
        val width: Int,
        val height: Int,
        val layers: Int,
        val histogram: IntArray
    )

    /** Copies content URIs into filesDir/work and loads the first one. */
    fun importUris(uris: List<Uri>) {
        if (uris.isEmpty()) return
        scope.launch {
            val paths = withContext(Dispatchers.IO) { uris.mapNotNull { copyUriToWork(it) } }
            if (paths.isEmpty()) {
                appendLog("ERROR: could not import the selected files")
            } else {
                appendLog("Imported ${paths.size} file(s)")
                refreshWorkFiles()
                run("load ${paths.first()}", false)
            }
        }
    }

    /** Exports sequence statistics or FITS keywords as CSV to a SAF document. */
    fun exportSequenceCsv(uri: Uri, sequence: String, kind: String, keyword: String) {
        scope.launch {
            val result = withContext(Dispatchers.IO) {
                val tmp = File(workDir, "export_seq_${System.currentTimeMillis()}.csv")
                val cmd = if (kind == "Statistics")
                    "seqstat \"$sequence\" \"${tmp.absolutePath}\""
                else
                    "seqheader \"$sequence\" ${keyword.ifBlank { "DATE-OBS" }} -out=\"${tmp.absolutePath}\""
                val err = NativeBridge.runCommand(cmd)
                if (err != null) return@withContext err
                if (!tmp.exists()) return@withContext "the engine did not produce the CSV"
                try {
                    context.contentResolver.openOutputStream(uri)?.use { out ->
                        tmp.inputStream().use { it.copyTo(out) }
                    } ?: return@withContext "cannot write the selected document"
                    tmp.delete()
                    null
                } catch (e: Exception) {
                    Log.e("SirilNative", "sequence export failed: $uri", e)
                    e.message ?: "export failed"
                }
            }
            if (result != null) {
                try { context.contentResolver.delete(uri, null, null) } catch (_: Exception) {}
                appendLog("ERROR: $result")
            } else appendLog("Exported sequence $kind to $uri")
        }
    }

    data class RepoScript(
        val path: String,
        val name: String,
        val category: String,
        val isPython: Boolean
    )

    /** Lists scripts in Siril's official repository without downloading them. */
    suspend fun listSirilRepoScripts(): List<RepoScript> = withContext(Dispatchers.IO) {
        val api = "https://gitlab.com/api/v4/projects/free-astro%2Fsiril-scripts" +
            "/repository/tree?ref=main&recursive=true&per_page=500"
        val items = JSONArray(URL(api).readText())
        buildList {
            for (i in 0 until items.length()) {
                val o = items.getJSONObject(i)
                if (o.optString("type") != "blob") continue
                val path = o.optString("path")
                val isPy = path.endsWith(".py", true)
                if (!isPy && !path.endsWith(".ssf", true)) continue
                val category = if (path.contains('/')) path.substringBefore('/') else "Other"
                add(RepoScript(path, File(path).name, category, isPy))
            }
        }.sortedWith(compareBy({ it.category }, { it.name }))
    }

    /** Downloads one selected script, keeping its repository folder so the
     *  Scripts menu can group scripts by developer. */
    suspend fun downloadSirilRepoScript(path: String): Boolean = withContext(Dispatchers.IO) {
        val safe = path.split('/').filter { it.isNotBlank() && it != "." && it != ".." }
            .joinToString("/")
        if (safe.isBlank()) return@withContext false
        val url = "https://gitlab.com/free-astro/siril-scripts/-/raw/main/$safe"
        val target = File(File(filesDir, "scripts"), safe)
        target.parentFile?.mkdirs()
        URL(url).openStream().use { input ->
            FileOutputStream(target).use { output -> input.copyTo(output) }
        }
        true
    }

    /** Imports a whole custom/third-party script tree from SAF, preserving
     *  relative paths so scripts that reference siblings keep working. */
    suspend fun importScriptTree(uri: Uri): Int {
        val root = DocumentFile.fromTreeUri(context, uri)
            ?: throw Exception("cannot open selected folder")
        val dest = File(filesDir, "scripts")
        dest.mkdirs()
        var count = 0
        fun walk(dir: DocumentFile, target: File) {
            target.mkdirs()
            for (child in dir.listFiles()) {
                if (child.isDirectory) {
                    walk(child, File(target, child.name ?: continue))
                } else if (child.isFile && child.name?.let { name ->
                        name.endsWith(".ssf", true) || name.endsWith(".py", true) ||
                            name.endsWith(".txt", true) || name.endsWith(".csv", true) ||
                            name.endsWith(".json", true)
                    } == true
                ) {
                    context.contentResolver.openInputStream(child.uri)?.use { input ->
                        FileOutputStream(File(target, child.name)).use { out -> input.copyTo(out) }
                    }
                    count++
                }
            }
        }
        withContext(Dispatchers.IO) { walk(root, dest) }
        return count
    }

    /** Imports Python modules/wheels into a user site directory that precedes
     *  bundled packages on PYTHONPATH. */
    suspend fun installPythonModules(uris: List<Uri>): Int {
        val dest = File(filesDir, "python-user")
        dest.mkdirs()
        var count = 0
        withContext(Dispatchers.IO) {
            for (uri in uris) {
                val name = DocumentFile.fromSingleUri(context, uri)?.name ?: "module"
                when {
                    name.endsWith(".whl", true) -> {
                        context.contentResolver.openInputStream(uri)?.use { input ->
                            ZipInputStream(input).use { z ->
                                var e = z.nextEntry
                                while (e != null) {
                                    val target = File(dest, e.name)
                                    if (e.isDirectory) target.mkdirs()
                                    else {
                                        target.parentFile?.mkdirs()
                                        FileOutputStream(target).use { out -> z.copyTo(out) }
                                    }
                                    z.closeEntry()
                                    e = z.nextEntry
                                }
                            }
                        }
                        count++
                    }
                    name.endsWith(".py", true) || name.endsWith(".so", true) -> {
                        context.contentResolver.openInputStream(uri)?.use { input ->
                            FileOutputStream(File(dest, name)).use { out -> input.copyTo(out) }
                        }
                        count++
                    }
                }
            }
        }
        return count
    }

    /** Installs a user-supplied StarNet v2 Linux archive. Only AArch64 ELF
     *  executables can run on this device; Windows .exe and x86_64 Linux
     *  binaries are rejected with an explanatory log message. */
    fun installStarnet(uri: Uri) {
        scope.launch {
            val dir = File(filesDir, "starnet")
            dir.mkdirs()
            val zip = File(dir, "starnet.zip")
            try {
                context.contentResolver.openInputStream(uri)?.use { input ->
                    FileOutputStream(zip).use { output -> input.copyTo(output) }
                } ?: throw Exception("cannot open selected file")
                dir.listFiles { f -> f.isFile && f != zip }?.forEach { it.delete() }
                ZipInputStream(zip.inputStream()).use { z ->
                    var entry = z.nextEntry
                    while (entry != null) {
                        val target = File(dir, entry.name)
                        if (entry.isDirectory) {
                            target.mkdirs()
                        } else {
                            target.parentFile?.mkdirs()
                            FileOutputStream(target).use { out -> z.copyTo(out) }
                        }
                        z.closeEntry()
                        entry = z.nextEntry
                    }
                }
                val candidates = dir.walkTopDown().filter { f ->
                    f.isFile && f.name.contains("starnet", true) &&
                        !f.name.endsWith(".zip", true) && !f.name.endsWith(".py", true)
                }.toList()
                val exe = candidates.firstOrNull { f ->
                    !f.name.endsWith(".exe", true) && !f.name.endsWith(".so", true) &&
                        f.readBytes().take(4) == listOf(0x7f, 0x45, 0x4c, 0x46).map { it.toByte() }
                }
                if (exe == null) {
                    appendLog("ERROR: no AArch64 StarNet executable found in the archive")
                    return@launch
                }
                val bytes = exe.readBytes()
                val machine = if (bytes.size >= 20)
                    (bytes[18].toInt() and 0xff) or ((bytes[19].toInt() and 0xff) shl 8) else 0
                if (machine != 0xb7) {
                    val arch = when (machine) {
                        0x3e -> "x86_64 Linux"
                        0x28 -> "32-bit ARM"
                        else -> "unknown (0x%s)".format(machine.toString(16))
                    }
                    appendLog("ERROR: StarNet binary is $arch; this phone needs an AArch64 Linux build")
                    return@launch
                }
                android.system.Os.chmod(exe.absolutePath, 0x1ed) // 0755
                NativeBridge.setStarnetExe(exe.absolutePath)
                context.getSharedPreferences("siril_prefs", Context.MODE_PRIVATE)
                    .edit().putString("starnet_exe", exe.absolutePath).apply()
                appendLog("StarNet configured: ${exe.absolutePath}")
            } catch (e: Exception) {
                appendLog("ERROR: StarNet install failed: ${e.message}")
            }
        }
    }

    /** Restores a previously installed StarNet executable on startup. */
    fun restoreStarnet() {
        val path = context.getSharedPreferences("siril_prefs", Context.MODE_PRIVATE)
            .getString("starnet_exe", null) ?: return
        val f = File(path)
        if (f.exists()) NativeBridge.setStarnetExe(path)
    }

    /** Runs a Python script from the app's Scripts UI like desktop Siril's
     *  script menu: GUI mode (is_cli() is false), same busy/log/undo flow as
     *  [run]. [args] is parsed like a shell command line. */
    fun runPython(path: String, args: String = "") {
        if (busy) return
        val suffix = if (args.isBlank()) "" else " $args"
        appendLog("> python $path$suffix")
        lastUndoEpoch = NativeBridge.getUndoEpoch()
        busy = true
        currentCommand = "pyscript $path"
        scope.launch {
            val err = withContext(Dispatchers.IO) {
                NativeBridge.runPythonScript(path, args)
            }
            if (err != null) appendLog("ERROR: $err")
            busy = false
            currentCommand = ""
            refreshPreview()
            refreshSequences()
        }
    }

    /** Runs a Siril (.ssf) script file. Siril's script executor has no
     *  argument passing; only pyscript supports argv. */
    fun runSirilScript(path: String) = run(path, true)

    /** Copies content URIs into filesDir/work and returns their real paths,
     *  without loading any of them. Used by Live Stacking to queue frames. */
    suspend fun importFilesToWork(uris: List<Uri>): List<String> =
        withContext(Dispatchers.IO) { uris.mapNotNull { copyUriToWork(it) } }

    private fun copyUriToWork(uri: Uri): String? {
        return try {
            var name = "imported"
            context.contentResolver.query(uri, null, null, null, null)?.use { c ->
                val idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (idx >= 0 && c.moveToFirst() && !c.isNull(idx)) name = c.getString(idx)
            }
            val work = File(context.filesDir, "work")
            work.mkdirs()
            var dest = File(work, name)
            if (dest.exists()) dest = File(work, "${System.currentTimeMillis()}_$name")
            context.contentResolver.openInputStream(uri)?.use { input ->
                dest.outputStream().use { output -> input.copyTo(output) }
            } ?: return null
            dest.absolutePath
        } catch (e: Exception) {
            Log.e("SirilNative", "import failed: $uri", e)
            null
        }
    }
}
