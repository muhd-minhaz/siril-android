package org.siril.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONArray
import org.json.JSONObject

private fun props(node: JSONObject): JSONObject {
    val id = node.optInt("id")
    val base = node.optJSONObject("props") ?: JSONObject()
    val over = QtGuiServer.propsById[id] ?: return base
    // Property updates arrive one key at a time, so they have to be merged
    // over the widget's original props instead of replacing them.
    val merged = JSONObject()
    base.keys().forEach { merged.put(it, base.opt(it)) }
    over.keys().forEach { merged.put(it, over.opt(it)) }
    return merged
}

private fun pstr(p: JSONObject, key: String, def: String = "") = p.optString(key, def)
private fun pfloat(p: JSONObject, key: String, def: Float = 0f) =
    runCatching { p.optDouble(key, def.toDouble()).toFloat() }.getOrDefault(def)
private fun pbool(p: JSONObject, key: String, def: Boolean = false) =
    p.optBoolean(key, def)

/** One parsed rule from a Qt stylesheet. Descendant and state selectors are
 *  skipped; only "Type" and "Type#objectName" (plus a ::sub-control such as
 *  QGroupBox::title) are supported. */
data class CssRule(
    val qtype: String,
    val name: String?,
    val pseudo: String?,
    val props: Map<String, String>
)

private fun parseDecls(text: String): Map<String, String> {
    val out = LinkedHashMap<String, String>()
    for (part in text.split(';')) {
        val c = part.indexOf(':')
        if (c <= 0) continue
        val k = part.substring(0, c).trim().lowercase()
        val v = part.substring(c + 1).trim()
        if (k.isNotEmpty() && v.isNotEmpty()) out[k] = v
    }
    return out
}

private fun parseCss(css: String): List<CssRule> {
    val out = mutableListOf<CssRule>()
    var i = 0
    while (i < css.length) {
        val open = css.indexOf('{', i)
        if (open < 0) break
        val close = css.indexOf('}', open)
        if (close < 0) break
        val decls = parseDecls(css.substring(open + 1, close))
        for (raw in css.substring(i, open).split(',')) {
            val sel = raw.trim()
            if (sel.isEmpty() || sel.any { it == ' ' || it == '>' }) continue
            var pseudo: String? = null
            var base = sel
            val pp = base.indexOf("::")
            if (pp >= 0) {
                pseudo = base.substring(pp + 2)
                base = base.substring(0, pp)
            }
            val sp = base.indexOf(':')
            if (sp >= 0) {
                if (pseudo == null) pseudo = base.substring(sp + 1)
                base = base.substring(0, sp)
            }
            val hash = base.indexOf('#')
            val q = if (hash >= 0) base.substring(0, hash) else base
            val n = if (hash >= 0) base.substring(hash + 1) else null
            out.add(CssRule(q, n, pseudo, decls))
        }
        i = close + 1
    }
    return out
}

/** Merges matching stylesheet rules (in source order) with an inline style. */
private fun styleProps(
    rules: List<CssRule>,
    qt: String,
    objectName: String,
    inline: String
): Map<String, String> {
    val out = LinkedHashMap<String, String>()
    for (r in rules) {
        if (r.pseudo != null) continue
        if (r.qtype.isNotEmpty() && !r.qtype.equals(qt, ignoreCase = true)) continue
        if (r.name != null && r.name != objectName) continue
        out.putAll(r.props)
    }
    out.putAll(parseDecls(inline))
    return out
}

private fun subControlProps(
    rules: List<CssRule>,
    qt: String,
    objectName: String,
    sub: String
): Map<String, String> {
    val out = LinkedHashMap<String, String>()
    for (r in rules) {
        if (r.pseudo != sub) continue
        if (r.qtype.isNotEmpty() && !r.qtype.equals(qt, ignoreCase = true)) continue
        if (r.name != null && r.name != objectName) continue
        out.putAll(r.props)
    }
    return out
}

private fun parseColor(text: String?, def: Color = Color.Unspecified): Color {
    if (text.isNullOrBlank()) return def
    val v = text.trim().lowercase()
    return try {
        when {
            v.startsWith("#") -> {
                val h = v.substring(1)
                when (h.length) {
                    3 -> Color(
                        0xFF,
                        h[0].digitToInt(16) * 17,
                        h[1].digitToInt(16) * 17,
                        h[2].digitToInt(16) * 17
                    )
                    6 -> Color(0xFF000000.toInt() or h.toLong(16).toInt())
                    8 -> Color(h.substring(6, 8).toLong(16).toInt() shl 24 or h.substring(0, 6).toLong(16).toInt())
                    else -> def
                }
            }
            v.startsWith("rgba(") || v.startsWith("rgb(") -> {
                val body = v.substringAfter('(').substringBefore(')')
                val parts = body.split(',').map { it.trim() }
                if (parts.size >= 3) {
                    val a = if (parts.size >= 4) (parts[3].toFloat() * 255).toInt() else 255
                    Color(parts[0].toInt(), parts[1].toInt(), parts[2].toInt(), a)
                } else def
            }
            v == "white" -> Color.White
            v == "black" -> Color.Black
            v == "transparent" -> Color.Transparent
            v == "red" -> Color.Red
            v == "green" -> Color.Green
            v == "blue" -> Color.Blue
            else -> def
        }
    } catch (_: Exception) {
        def
    }
}

/** Rough Qt size hint used to distribute widths inside an HBox. */
private fun intrinsicWeight(node: JSONObject): Float {    val p = node.optJSONObject("props") ?: JSONObject()
    val text = p.optString("text")
    val chars = text.length * 7f
    return when (node.optString("type")) {
        "label" -> (chars + 8f).coerceAtLeast(12f)
        "button" -> (chars + 34f).coerceAtLeast(40f)
        "checkbox", "radio" -> (chars + 46f).coerceAtLeast(50f)
        "combo" -> 130f
        "spinbox" -> 120f
        "textfield", "textarea" -> 150f
        "progress" -> 110f
        "slider" -> 220f
        "stretch" -> 60f
        "spacing" -> (p.optDouble("h", 8.0).toFloat() * 0.6f).coerceAtMost(40f).coerceAtLeast(2f)
        "group", "frame", "widget", "scroll", "vbox", "hbox", "grid", "stack", "tabs", "list", "split" -> 320f
        else -> 140f
    }
}

/** Decodes and shows a preview PNG written by the Python shim. */
@Composable
private fun QtPixmapProp(p: JSONObject, modifier: Modifier = Modifier) {
    val path = pstr(p, "pixmapPath")
    if (path.isEmpty()) return
    val rev = p.optLong("pixmapRevision", 0L)
    val bmp = remember(path, rev) {
        runCatching { android.graphics.BitmapFactory.decodeFile(path) }.getOrNull()
            .also { android.util.Log.d("QtGui", "decode $path rev=$rev -> ${it?.width}x${it?.height}") }
    }
    if (bmp != null) {
        Image(
            bitmap = bmp.asImageBitmap(),
            contentDescription = null,
            contentScale = ContentScale.Fit,
            modifier = modifier.fillMaxWidth().heightIn(max = 300.dp).padding(vertical = 2.dp)
        )
    }
}

/** Recursively renders a widget tree produced by the PyQt6 shim. */
@Composable
fun QtWidget(
    node: JSONObject,
    rules: List<CssRule> = emptyList(),
    modifier: Modifier = Modifier
) {
    val type = node.optString("type")
    val id = node.optInt("id")
    val p = props(node)
    val children = node.optJSONArray("children") ?: JSONArray()
    val visible = pbool(p, "visible", true)
    if (!visible) return
    val qt = node.optString("qt")
    val st = styleProps(rules, qt, pstr(p, "objectName"), pstr(p, "style"))

    when (type) {
        "vbox" -> Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            for (i in 0 until children.length()) QtWidget(children.optJSONObject(i) ?: continue, rules)
        }
        "hbox" -> Row(modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            // Qt gives each widget its size hint inside a row. A child that
            // renders several siblings (e.g. a group box draws its title and
            // its bordered body) has to stay in a single slot, or the row
            // splits that widget across multiple cells.
            for (i in 0 until children.length()) {
                val child = children.optJSONObject(i) ?: continue
                Column(Modifier.weight(intrinsicWeight(child))) { QtWidget(child, rules) }
            }
        }
        "split" -> BoxWithConstraints(modifier.fillMaxWidth()) {
            // QSplitter: render its panes side by side when there is room.
            // On a phone the docked GUI pane is too narrow for half-width
            // columns (buttons and lists get clipped), so stack the panes.
            val vertical = p.optInt("orientation", 1) == 2
            val stack = vertical || maxWidth < 560.dp
            if (stack) {
                Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    for (i in 0 until children.length()) {
                        val child = children.optJSONObject(i) ?: continue
                        Column(Modifier.fillMaxWidth()) { QtWidget(child, rules) }
                    }
                }
            } else {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    for (i in 0 until children.length()) {
                        val child = children.optJSONObject(i) ?: continue
                        Column(Modifier.weight(1f)) { QtWidget(child, rules) }
                    }
                }
            }
        }
        "grid" -> BoxWithConstraints(modifier.fillMaxWidth()) {
            // QGridLayout: place widgets by their (row, column) insertion.
            // Without this the preview column ended up underneath the
            // controls instead of beside them. Narrow panes stack cells so
            // boxed lists keep their full width and buttons stay visible.
            val rows = LinkedHashMap<Int, MutableList<JSONObject>>()
            for (i in 0 until children.length()) {
                val c = children.optJSONObject(i) ?: continue
                val r = c.optInt("gridRow", i)
                rows.getOrPut(r) { mutableListOf() }.add(c)
            }
            val stack = maxWidth < 480.dp
            Column(Modifier.fillMaxWidth()) {
                for (row in rows.keys.sorted()) {
                    val cells = rows[row]!!.sortedBy { it.optInt("gridCol", 0) }
                    if (stack) {
                        for (cell in cells) {
                            Column(Modifier.fillMaxWidth()) { QtWidget(cell, rules) }
                        }
                    } else {
                        Row(Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            for (cell in cells) {
                                Column(Modifier.weight(1f)) { QtWidget(cell, rules) }
                            }
                        }
                    }
                }
            }
        }
        "label" -> {
            val imgPath = pstr(p, "pixmapPath")
            val text = pstr(p, "text")
            if (imgPath.isNotEmpty()) {
                Column(modifier.fillMaxWidth()) {
                    QtPixmapProp(p)
                    if (text.isNotBlank() && p.optBoolean("showText", true)) {
                        Text(text, fontSize = 10.sp,
                            color = parseColor(st["color"], MaterialTheme.colorScheme.onSurface),
                            maxLines = 4, overflow = TextOverflow.Ellipsis)
                    }
                }
            } else {
                Text(text, fontSize = 10.sp,
                    color = parseColor(st["color"], MaterialTheme.colorScheme.onSurface),
                    maxLines = 6, overflow = TextOverflow.Ellipsis,
                    modifier = modifier.padding(vertical = 1.dp))
            }
        }
        "button" -> {
            val bg = parseColor(st["background-color"] ?: st["background"])
            val fg = parseColor(st["color"], MaterialTheme.colorScheme.onPrimary)
            Button(
                onClick = { QtGuiServer.event(id, "clicked", pbool(p, "checked")) },
                modifier = modifier.fillMaxWidth().height(34.dp),
                contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 4.dp),
                colors = androidx.compose.material3.ButtonDefaults.buttonColors(
                    containerColor = if (bg == Color.Unspecified) MaterialTheme.colorScheme.primary else bg,
                    contentColor = fg
                )
            ) {
                Text(pstr(p, "text"), fontSize = 9.sp, maxLines = 2,
                    textAlign = TextAlign.Center, overflow = TextOverflow.Ellipsis)
            }
        }
        "checkbox", "radio" -> Row(
            modifier.fillMaxWidth().clickable { QtGuiServer.event(id, "clicked", !pbool(p, "checked")) },
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (type == "checkbox") Checkbox(
                checked = pbool(p, "checked"),
                onCheckedChange = { QtGuiServer.event(id, "clicked", it) }
            ) else RadioButton(
                selected = pbool(p, "checked"),
                onClick = { QtGuiServer.event(id, "clicked", true) }
            )
            Text(pstr(p, "text"), fontSize = 9.sp, maxLines = 2,
                overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        }
        "combo" -> {
            var open by remember { mutableStateOf(false) }
            val items = p.optJSONArray("items") ?: JSONArray()
            val idx = pfloat(p, "currentIndex", -1f).toInt()
            Box(modifier.fillMaxWidth()) {
                TextButton(onClick = { open = true },
                    modifier = Modifier.fillMaxWidth().height(30.dp),
                    contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 6.dp)
                ) {
                    Text(
                        (if (idx in 0 until items.length()) items.optString(idx) else pstr(p, "text", "Select")) + " ▾",
                        fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis
                    )
                }
                DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                    for (i in 0 until items.length()) {
                        DropdownMenuItem(text = { Text(items.optString(i), fontSize = 10.sp) }, onClick = {
                            QtGuiServer.event(id, "currentIndexChanged", i)
                            open = false
                        })
                    }
                }
            }
        }
        "spinbox" -> Row(modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(pstr(p, "text"), fontSize = 10.sp, maxLines = 1,
                overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            QtStepButton("−") {
                QtGuiServer.event(id, "valueChanged", pfloat(p, "value") - pfloat(p, "step", 1f))
            }
            Text("%.3g".format(pfloat(p, "value")), fontSize = 10.sp,
                textAlign = TextAlign.End, modifier = Modifier.width(44.dp))
            QtStepButton("+") {
                QtGuiServer.event(id, "valueChanged", pfloat(p, "value") + pfloat(p, "step", 1f))
            }
        }
        "slider" -> {
            val lo = pfloat(p, "min")
            val hi = pfloat(p, "max", 100f).coerceAtLeast(lo + 0.001f)
            CompactSlider(
                value = pfloat(p, "value").coerceIn(lo, hi),
                onValueChange = { QtGuiServer.event(id, "valueChanged", it) },
                valueRange = lo..hi,
                modifier = modifier.fillMaxWidth()
            )
        }
        "progress" -> LinearProgressIndicator(
            progress = { (pfloat(p, "value") / pfloat(p, "max", 100f).coerceAtLeast(1f)).coerceIn(0f, 1f) },
            modifier = modifier.fillMaxWidth().height(6.dp)
        )
        "textfield", "textarea" -> Text(
            pstr(p, "text"), fontSize = 10.sp,
            modifier = modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface)
                .border(1.dp, MaterialTheme.colorScheme.outline).padding(6.dp)
        )
        "group", "frame", "widget", "window", "dialog", "scroll", "toolbar", "graphics" -> {
            val caption = pstr(p, "title", pstr(p, "text"))
            if (caption.isNotBlank()) {
                val titleSt = subControlProps(rules, qt, pstr(p, "objectName"), "title")
                Text(caption, fontSize = 11.sp, fontWeight = FontWeight.SemiBold,
                    color = parseColor(titleSt["color"], MaterialTheme.colorScheme.primary))
            }
            Column(modifier.fillMaxWidth().border(1.dp, MaterialTheme.colorScheme.outline).padding(4.dp)) {
                if (type == "graphics") QtPixmapProp(p)
                for (i in 0 until children.length()) QtWidget(children.optJSONObject(i) ?: continue, rules)
            }
        }
        "stack" -> {
            val idx = pfloat(p, "currentIndex").toInt().coerceAtLeast(0)
            if (idx < children.length()) QtWidget(children.optJSONObject(idx) ?: return, rules)
        }
        "tabs" -> {
            val idx = pfloat(p, "currentIndex").toInt().coerceAtLeast(0)
            val labels = p.optJSONArray("tabLabels") ?: JSONArray()
            Row(modifier.fillMaxWidth()) {
                for (i in 0 until labels.length()) {
                    TextButton(onClick = { QtGuiServer.event(id, "currentIndexChanged", i) }) {
                        Text(labels.optString(i), fontSize = 9.sp,
                            color = if (i == idx) MaterialTheme.colorScheme.primary else Color.Unspecified)
                    }
                }
            }
            if (idx < children.length()) QtWidget(children.optJSONObject(idx) ?: return, rules)
        }
        "list" -> Column(modifier.fillMaxWidth()) {
            val items = p.optJSONArray("items") ?: JSONArray()
            for (i in 0 until items.length()) {
                Text(items.optString(i), fontSize = 10.sp,
                    modifier = Modifier.fillMaxWidth().clickable {
                        QtGuiServer.event(id, "currentIndexChanged", i)
                    }.padding(4.dp))
            }
        }
        "stretch", "spacing" -> Box(modifier.height(pfloat(p, "h", 8f).dp))
        else -> Text("[${type}]", fontSize = 9.sp, color = Color.Gray)
    }
}

/** Small +/- step button used by spin boxes. */
@Composable
private fun QtStepButton(label: String, onClick: () -> Unit) {
    TextButton(
        onClick = onClick,
        modifier = Modifier.width(24.dp).height(28.dp),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(0.dp)
    ) {
        Text(label, fontSize = 13.sp)
    }
}

/** Renders a widget tree produced by the PyQt6 shim. */
@Composable
fun QtGuiScreen(onClose: () -> Unit, compact: Boolean = false) {
    val tree = QtGuiServer.tree
    val rules = remember(QtGuiServer.styleSheet) { parseCss(QtGuiServer.styleSheet) }
    // Closing the panel must tell the script too, otherwise its event loop
    // keeps waiting for a window that is no longer on screen.
    val closeRequest = {
        if (QtGuiServer.windowId != 0) QtGuiServer.event(QtGuiServer.windowId, "close")
        else { QtGuiServer.close(); onClose() }
    }
    androidx.activity.compose.BackHandler { closeRequest() }
    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Row(Modifier.fillMaxWidth().padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(QtGuiServer.title, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
                modifier = Modifier.weight(1f))
            TextButton(onClick = { closeRequest() }) { Text("Close", fontSize = 11.sp) }
        }
        Box(Modifier.fillMaxSize().padding(horizontal = 6.dp)) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                if (tree != null) QtWidget(tree!!, rules)
            }
        }
    }
    val m = QtGuiServer.message
    if (m != null) {
        val dismiss = {
            if (m.id != 0) QtGuiServer.event(m.id, "accepted")
            QtGuiServer.clearMessage()
        }
        AlertDialog(
            onDismissRequest = { dismiss() },
            title = { Text(m.title, fontSize = 12.sp) },
            text = { Text(m.text, fontSize = 11.sp) },
            confirmButton = {
                TextButton(onClick = { dismiss() }) { Text("OK") }
            }
        )
    }

    val fd = QtGuiServer.pendingFile
    if (fd != null) {
        QtFilePicker(fd) { paths ->
            QtGuiServer.sendFiles(fd.requestId, paths)
            QtGuiServer.clearPendingFile()
            // The panel was only opened to host the picker if the script had
            // no window of its own; close it again in that case.
            if (QtGuiServer.tree == null) {
                QtGuiServer.close()
                onClose()
            }
        }
    }
}
