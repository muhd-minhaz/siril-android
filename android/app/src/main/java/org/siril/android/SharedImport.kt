package org.siril.android

import android.net.Uri
import androidx.compose.runtime.mutableStateOf

// Holds URIs received via the system share sheet so StackScreen can import them.
object SharedImport {
    val uris = mutableStateOf(emptyList<Uri>())
    fun set(list: List<Uri>) { uris.value = list }
    fun clear() { uris.value = emptyList() }
}