package org.siril.android.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONArray
import org.json.JSONObject
import java.net.ServerSocket
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.io.PrintWriter

/** Messages sent by the bundled PyQt6 compatibility shim. */
sealed class QtMsg {
    data class Show(val title: String, val root: JSONObject) : QtMsg()
    data class Tree(val root: JSONObject) : QtMsg()
    data class Update(val id: Int, val props: JSONObject) : QtMsg()
    data class Draw(val id: Int, val ops: JSONArray) : QtMsg()
    data class Message(val kind: String, val title: String, val text: String, val id: Int = 0) : QtMsg()
    data class FileDialog(
        val requestId: Int,
        val mode: String,          // open | save | dir
        val caption: String,
        val filter: String,
        val multiple: Boolean,
        val startDir: String
    ) : QtMsg()
    data object Hello : QtMsg()
}

/** Local JSON bridge between Python script GUIs and the Compose renderer. */
object QtGuiServer {
    var port: Int = 0
        private set
    var tree by mutableStateOf<JSONObject?>(null)
        private set
    var title by mutableStateOf("Script")
        private set
    var propsById by mutableStateOf<Map<Int, JSONObject>>(emptyMap())
        private set
    var drawingsById by mutableStateOf<Map<Int, JSONArray>>(emptyMap())
        private set
    var lastMessage by mutableStateOf<QtMsg?>(null)
        private set
    /** Dialog messages are kept apart from widget traffic: a static
     *  QMessageBox.information() is non-blocking in the shim, so the script
     *  usually updates widgets right after it and those updates must not
     *  silently dismiss the dialog. */
    var message by mutableStateOf<QtMsg.Message?>(null)
        private set
    var pendingFile by mutableStateOf<QtMsg.FileDialog?>(null)
        private set
    var styleSheet by mutableStateOf("")
        private set
    var visible by mutableStateOf(false)
        private set
    var windowId: Int = 0
        private set
    var onShow: ((String) -> Unit)? = null
    var onClose: (() -> Unit)? = null

    private var server: ServerSocket? = null
    @Volatile private var writer: PrintWriter? = null
    private val outQueue = java.util.concurrent.LinkedBlockingQueue<String>(256)
    private var writerThread: Thread? = null

    /** Network I/O must never happen on the UI thread, so UI events are
     *  queued here and written by a single background thread. */
    private fun ensureWriterThread() {
        if (writerThread != null) return
        synchronized(outQueue) {
            if (writerThread != null) return
            writerThread = Thread {
                while (true) {
                    val line = try {
                        outQueue.take()
                    } catch (e: InterruptedException) {
                        break
                    }
                    try {
                        writer?.println(line)
                        writer?.flush()
                    } catch (_: Exception) {
                    }
                }
            }.apply { isDaemon = true; start() }
        }
    }

    fun start(): Int {
        if (server != null) return port
        try {
            server = ServerSocket(0, 5, java.net.InetAddress.getByName("127.0.0.1"))
            port = server!!.localPort
        } catch (e: Exception) {
            return 0
        }
        Thread {
            while (true) {
                try {
                    val client = server?.accept() ?: break
                    val reader = BufferedReader(InputStreamReader(client.getInputStream()))
                    writer = PrintWriter(OutputStreamWriter(client.getOutputStream()), true)
                    var line: String?
                    while (reader.readLine().also { line = it } != null) {
                        try {
                            handle(JSONObject(line))
                        } catch (_: Exception) {
                        }
                    }
                } catch (_: Exception) {
                }
            }
        }.apply { isDaemon = true }.start()
        return port
    }

    private fun handle(msg: JSONObject) {
        when (msg.optString("t")) {
            "hello" -> {
                // A new script process: ids restart at 1, so drop any state
                // left by the previous GUI.
                propsById = emptyMap()
                drawingsById = emptyMap()
                message = null
                lastMessage = QtMsg.Hello
            }
            "show" -> {
                tree = msg.optJSONObject("root")
                title = msg.optString("title", "Script")
                windowId = msg.optInt("windowId")
                // Do NOT reset propsById here: a script may set a preview
                // pixmap before show(), and those updates must survive.
                styleSheet = tree?.optJSONObject("props")?.optString("style") ?: ""
                visible = true
                lastMessage = tree?.let { QtMsg.Show(title, it) }
                onShow?.invoke(title)
            }
            "closed" -> {
                visible = false
                onClose?.invoke()
            }
            "tree" -> {
                tree = msg.optJSONObject("root")
                lastMessage = tree?.let { QtMsg.Tree(it) }
            }
            "update" -> {
                val id = msg.optInt("id")
                val p = msg.optJSONObject("props") ?: JSONObject()
                // Build a fresh object: propsById is a Compose state map with
                // structural equality, and mutating the stored JSONObject in
                // place makes the new map compare equal to the old one, so
                // every update after the first to a widget was dropped.
                val merged = JSONObject()
                propsById[id]?.let { old ->
                    old.keys().forEach { merged.put(it, old.opt(it)) }
                }
                p.keys().forEach { merged.put(it, p.opt(it)) }
                propsById = propsById + (id to merged)
                if (p.has("pixmapPath")) android.util.Log.d("QtGui", "pixmap id=$id path=${p.optString("pixmapPath")}")
                if (id == windowId && p.has("style")) styleSheet = p.optString("style")
                lastMessage = QtMsg.Update(id, p)
            }
            "draw" -> {
                val id = msg.optInt("id")
                val ops = msg.optJSONArray("ops") ?: JSONArray()
                drawingsById = drawingsById + (id to ops)
                lastMessage = QtMsg.Draw(id, drawingsById[id] ?: JSONArray())
            }
            "message" -> {
                val m = QtMsg.Message(
                    msg.optString("kind", "info"), msg.optString("title", ""),
                    msg.optString("text", ""), msg.optInt("id")
                )
                message = m
                lastMessage = m
            }
            "filedialog" -> {
                val mode = msg.optString("mode", "open")
                pendingFile = QtMsg.FileDialog(
                    msg.optInt("requestId"),
                    mode,
                    msg.optString("caption", if (mode == "save") "Save File" else "Open File"),
                    msg.optString("filter", ""),
                    msg.optBoolean("multiple", false),
                    msg.optString("directory", "")
                )
                // Many scripts ask for a folder/file before they build any
                // window. The picker lives in the Qt panel, so open it.
                if (!visible) {
                    visible = true
                    onShow?.invoke("Select file")
                }
            }
        }
    }

    /** Sends a UI event back into the Python shim. */
    fun event(id: Int, name: String, value: Any? = null) {
        val out = JSONObject().put("t", "event").put("id", id).put("e", name)
        if (value != null) out.put("value", value)
        ensureWriterThread()
        outQueue.offer(out.toString())
    }

    fun close() {
        visible = false
        message = null
        tree = null
    }

    fun clearPendingFile() {
        pendingFile = null
    }

    /** Answers a pending QFileDialog request. */
    fun sendFiles(requestId: Int, paths: List<String>) {
        val out = JSONObject().put("t", "filedialog_result")
            .put("requestId", requestId)
            .put("paths", JSONArray(paths))
        ensureWriterThread()
        outQueue.offer(out.toString())
    }

    fun clearMessage() {
        message = null
        lastMessage = null
    }
}
