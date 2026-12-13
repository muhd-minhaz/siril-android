package org.siril.android.ui

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.InsertDriveFile
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

private var lastDir: File? = null

/** Splits a Qt name filter ("Images (*.fit *.fits);;All (*)") into extensions. */
private fun filterExtensions(filter: String): List<String> {
    if (filter.isBlank()) return emptyList()
    val out = LinkedHashSet<String>()
    val groups = filter.split(";;")
    for (group in groups) {
        val open = group.indexOf('(')
        val close = group.lastIndexOf(')')
        if (open >= 0 && close > open) {
            group.substring(open + 1, close).split(' ', ';').forEach { raw ->
                val p = raw.trim().lowercase()
                if (p.startsWith("*.")) out.add(p.removePrefix("*."))
            }
        }
    }
    return out.toList()
}

private fun rootCandidates(context: Context): List<File> {
    val list = mutableListOf<File>()
    if (Build.VERSION.SDK_INT >= 30 && Environment.isExternalStorageManager()) {
        Environment.getExternalStorageDirectory()?.let { list.add(it) }
    }
    list.add(File(context.filesDir, "work"))
    list.add(context.filesDir)
    return list
}

private fun initialDir(context: Context, requested: String): File {
    lastDir?.takeIf { it.isDirectory }?.let { return it }
    if (requested.isNotBlank()) {
        val f = File(requested)
        if (f.isDirectory) return f
    }
    for (root in rootCandidates(context)) {
        if (root.isDirectory && (root.listFiles()?.isNotEmpty() == true)) return root
    }
    return context.filesDir
}

private data class Entry(val file: File, val isDir: Boolean)

/** Real-filesystem picker used to answer QFileDialog calls from scripts.
 *
 *  SAF paths are content URIs that Python cannot open, so scripts get real
 *  filesystem paths instead. All-files access is requested once; without it
 *  the picker simply starts inside the app's own writable directories, which
 *  is enough for the sirilpy workflow (working dir, sequences, exports).
 */
@Composable
fun QtFilePicker(req: QtMsg.FileDialog, onResult: (List<String>) -> Unit) {
    val context = LocalContext.current
    var dir by remember { mutableStateOf(initialDir(context, req.startDir)) }
    var selected by remember { mutableStateOf<Set<String>>(emptySet()) }
    var saveName by remember { mutableStateOf("output") }
    var granted by remember { mutableStateOf(
        Build.VERSION.SDK_INT < 30 || Environment.isExternalStorageManager()
    ) }

    val settingsLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) {
        granted = Build.VERSION.SDK_INT < 30 || Environment.isExternalStorageManager()
        if (granted) {
            val root = Environment.getExternalStorageDirectory()
            if (root != null && root.isDirectory) dir = root
        }
    }

    val extensions = remember(req.filter) { filterExtensions(req.filter) }
    val entries by produceState<List<Entry>>(emptyList(), dir, extensions, granted) {
        value = withContext(Dispatchers.IO) {
            val files = dir.listFiles()?.toList() ?: emptyList()
            val filtered = if (req.mode == "dir") files.filter { it.isDirectory }
            else files.filter { it.isDirectory || extensions.isEmpty() ||
                extensions.any { ext -> it.name.lowercase().endsWith(".$ext") } }
            filtered
                .sortedWith(compareBy({ !it.isDirectory }, { it.name.lowercase() }))
                .map { Entry(it, it.isDirectory) }
        }
    }

    val parent = dir.parentFile
    val canGoUp = parent != null && parent.canRead() && dir.absolutePath != "/"

    fun finish(paths: List<String>) {
        lastDir = if (req.mode == "save") dir else
            paths.firstOrNull()?.let { File(it).parentFile } ?: dir
        onResult(paths)
    }

    AlertDialog(
        onDismissRequest = { finish(emptyList()) },
        title = {
            Text(
                if (req.caption.isNotBlank()) req.caption else
                    when (req.mode) { "save" -> "Save File"; "dir" -> "Select Folder"; else -> "Open File" },
                fontSize = 13.sp, fontWeight = FontWeight.SemiBold
            )
        },
        text = {
            Column(Modifier.fillMaxWidth()) {
                Text(dir.absolutePath, fontSize = 10.sp, maxLines = 2,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)

                if (!granted) {
                    TextButton(onClick = {
                        if (Build.VERSION.SDK_INT >= 30) {
                            val intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                                Uri.parse("package:${context.packageName}"))
                            try { settingsLauncher.launch(intent) } catch (_: Exception) {
                                settingsLauncher.launch(Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION))
                            }
                        }
                    }) { Text("Grant storage access (view all folders)", fontSize = 10.sp) }
                }

                HorizontalDivider()
                LazyColumn(Modifier.fillMaxWidth().heightIn(min = 120.dp, max = 340.dp)) {
                    if (canGoUp) {
                        item {
                            PickerRow("..", true, false, false) { dir = parent!!; selected = emptySet() }
                        }
                    }
                    items(entries, key = { it.file.absolutePath }) { e ->
                        val checked = selected.contains(e.file.absolutePath)
                        PickerRow(e.file.name, e.isDir, checked, req.multiple) {
                            if (e.isDir) {
                                dir = e.file; selected = emptySet()
                            } else if (req.multiple) {
                                selected = if (checked) selected - e.file.absolutePath
                                else selected + e.file.absolutePath
                            } else {
                                finish(listOf(e.file.absolutePath))
                            }
                        }
                    }
                }
                HorizontalDivider()

                if (req.mode == "save") {
                    Spacer(Modifier.height(6.dp))
                    OutlinedTextField(
                        value = saveName,
                        onValueChange = { saveName = it },
                        label = { Text("File name", fontSize = 11.sp) },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                when (req.mode) {
                    "dir" -> finish(listOf(dir.absolutePath))
                    "save" -> {
                        var name = saveName.trim()
                        if (name.isEmpty()) return@TextButton
                        val ext = extensions.firstOrNull()
                        if (ext != null && !name.lowercase().endsWith(".$ext") &&
                            !File(name).name.contains('.')) name = "$name.$ext"
                        finish(listOf(File(dir, name).absolutePath))
                    }
                    else -> finish(selected.toList())
                }
            }) {
                Text(
                    when (req.mode) { "dir" -> "Use folder"; "save" -> "Save"; else -> "Select" },
                    fontSize = 12.sp
                )
            }
        },
        dismissButton = {
            TextButton(onClick = { finish(emptyList()) }) { Text("Cancel", fontSize = 12.sp) }
        }
    )
}

@Composable
private fun PickerRow(name: String, isDir: Boolean, checked: Boolean, multiple: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable { onClick() }.padding(vertical = 6.dp, horizontal = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Start
    ) {
        Icon(
            if (isDir) Icons.Filled.Folder else Icons.AutoMirrored.Filled.InsertDriveFile,
            contentDescription = null,
            modifier = Modifier.size(16.dp),
            tint = if (isDir) MaterialTheme.colorScheme.primary
            else MaterialTheme.colorScheme.onSurfaceVariant
        )
        Spacer(Modifier.size(8.dp))
        Text(name, fontSize = 12.sp, maxLines = 1, modifier = Modifier.weight(1f))
        if (multiple && !isDir) {
            Checkbox(checked = checked, onCheckedChange = { onClick() })
        }
    }
}
