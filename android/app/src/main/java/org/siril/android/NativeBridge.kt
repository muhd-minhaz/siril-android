package org.siril.android

object NativeBridge {
    init {
        System.loadLibrary("siril")
    }

    @JvmStatic
    external fun init(appFilesDir: String): String?

    @JvmStatic
    external fun version(): String?

    // Runs a single Siril command line. Returns null on success, else error text.
    @JvmStatic
    external fun runCommand(cmd: String): String?

    /** Loads a sequence into the engine, as desktop Siril's Open Sequence does. */
    @JvmStatic
    external fun loadSequence(seqPath: String): String?

    /** Engine's current working directory (com.wd). */
    @JvmStatic
    external fun getCwd(): String

    /** Currently loaded sequence name, or null. */
    @JvmStatic
    external fun getSequenceName(): String?

    // Runs a command and returns the console text it produced.
    @JvmStatic
    external fun runCommandCapture(cmd: String): String?

    // Runs a Siril script file. Returns null on success, else error text.
    @JvmStatic
    external fun runScript(scriptPath: String): String?

    /** Configures the bundled CPython runtime and the sirilpy module path. */
    external fun configurePython(filesDir: String, nativeLibDir: String, qtPort: Int): String?

    /** Points Siril at a user-supplied StarNet v2 executable. */
    external fun setStarnetExe(path: String)

    /** Directories searched by `pyscript`/`script` when given a bare name. */
    external fun setScriptPaths(paths: Array<String>)

    /** Runs a Python script with desktop Scripts-menu semantics (GUI mode,
     *  not CLI mode); [args] is split like a shell command line. */
    external fun runPythonScript(scriptPath: String, args: String): String?

    // Runs the conversion worker on an explicit file list (desktop dialog
    // behaviour). outputType: 0 = FITS images, 1 = SER, 2 = FITS sequence.
    // Returns 0 on success, negative on failure.
    @JvmStatic
    external fun convertFiles(
        files: Array<String>,
        destroot: String,
        startIndex: Int,
        outputType: Int,
        debayer: Boolean,
        makeLink: Boolean
    ): Int

    @JvmStatic
    external fun cancel()

    // Returns [width, height, ARGB pixels...] for the loaded image, or null.
    @JvmStatic
    external fun getPreview(maxWidth: Int, maxHeight: Int): IntArray?

    @JvmStatic
    external fun getImageWidth(): Int

    @JvmStatic
    external fun getImageHeight(): Int

    @JvmStatic
    external fun getImageLayers(): Int

    external fun getHistogram(): IntArray

    external fun getUndoEpoch(): Int

    /** Increments whenever a Python `iface.cmd()` runs; cheap refresh check. */
    external fun getEngineEpoch(): Int

    /** Siril display (rendering) mode for the preview only: 0 linear, 1 log, 2 sqrt, 3 squared, 4 asinh, 5 STF, 6 histeq. */
    external fun setDisplayMode(mode: Int)

    /** Sets the active image selection rectangle used by psf/bg/profile. */
    external fun setSelection(x: Int, y: Int, w: Int, h: Int)

    /** Clears the selection so commands with explicit coordinates use them. */
    external fun clearSelection()

    /** 0 = RGB composite preview, 1..3 = single R/G/B channel preview. */
    external fun setViewLayer(layer: Int)

    /** Transfer curves used by the stretch dialog histograms (Siril's own
     *  GHT / MTF functions), sampled at n points over 0..1. */
    external fun ghtCurve(type: Int, b: Float, d: Float, lp: Float, sp: Float, hp: Float, bp: Float, n: Int): FloatArray?
    external fun mtfCurve(midtones: Float, shadows: Float, highlights: Float, n: Int): FloatArray?

    /** MTF (shadows, midtones, highlights) computed by Siril's AutoStretch. */
    external fun autostretchParams(): FloatArray?

    external fun getStarFinderSettings(): FloatArray?
    external fun setStarFinderSettings(values: FloatArray)

    // Non-destructive interactive preview used by stretching dialogs.
    // beginPreview() snapshots the loaded image; endPreview(keep=false)
    // restores it, endPreview(keep=true) keeps the current data.
    @JvmStatic
    external fun beginPreview(): Int

    @JvmStatic
    external fun updateAsinhPreview(
        stretch: Float, blackPoint: Float, human: Boolean, clipMode: Int
    ): Int

    @JvmStatic
    external fun endPreview(keep: Boolean): Int

    // Restores the original pixels but keeps the preview backup alive (used
    // when the Preview checkbox is switched off).
    @JvmStatic
    external fun restorePreview(): Int

    // Undo / redo an entry of the engine's undo history (no CLI equivalent).
    @JvmStatic
    external fun undoImage(): Int

    @JvmStatic
    external fun redoImage(): Int

    // Live MTF / Histogram Transformation preview.
    @JvmStatic
    external fun updateMtfPreview(
        shadows: Float, midtones: Float, highlights: Float,
        red: Boolean, green: Boolean, blue: Boolean
    ): Int

    // Live Generalised Hyperbolic Stretch preview.
    // stretchType: 0 normal, 1 inverse, 2 modified asinh, 3 inverse mod.
    // asinh, 4 linear. colourModel: 0 independent, 1 human, 2 even, 3 sat.
    @JvmStatic
    external fun updateGhtPreview(
        B: Float, D: Float, LP: Float, SP: Float, HP: Float, BP: Float,
        stretchType: Int, colourModel: Int, clipMode: Int,
        red: Boolean, green: Boolean, blue: Boolean
    ): Int

    // Live curve transformation preview and commit.
    @JvmStatic
    external fun updateCurvePreview(
        xs: DoubleArray, ys: DoubleArray, algorithm: Int,
        red: Boolean, green: Boolean, blue: Boolean
    ): Int

    @JvmStatic
    external fun applyCurve(
        xs: DoubleArray, ys: DoubleArray, algorithm: Int,
        red: Boolean, green: Boolean, blue: Boolean
    ): Int

    // Generic live preview: runs a plain Siril command on the restored backup.
    @JvmStatic
    external fun updatePreviewCommand(cmd: String): Int

    // Background extraction: sample points (x, y) on the image.
    @JvmStatic
    external fun generateBackgroundSamples(samples: Int, tolerance: Double): Int

    @JvmStatic
    external fun getBackgroundSampleCount(): Int

    @JvmStatic
    external fun getBackgroundSamples(): IntArray?

    @JvmStatic
    external fun addBackgroundSample(x: Int, y: Int): Int

    @JvmStatic
    external fun removeBackgroundSample(x: Int, y: Int): Int

    external fun desaturateStars(): Int

    external fun recomposeStars(path: String): Int

    external fun clearBackgroundSamples(): Int

    // Camera information for the Information dialog:
    // [focal length, pixel size X, pixel size Y, binning X, binning Y, binning_update]
    @JvmStatic
    external fun getCameraInfo(): FloatArray?

    @JvmStatic
    external fun setCameraInfo(
        focal: Float, pixelX: Float, pixelY: Float,
        binX: Int, binY: Int, binningUpdate: Boolean
    )

    @JvmStatic
    external fun saveCameraDefaults()

    @JvmStatic
    external fun clearCameraInfo()

    fun interface LogCallback {
        fun onLog(line: String)
    }

    @JvmStatic
    external fun setLogCallback(cb: LogCallback?)
}