package org.siril.android.ui

import org.siril.android.SirilDarkColors
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.ui.Modifier

/** Full-screen host for Python script GUIs that need more room than the
 *  docked panel. Uses the same QtGuiServer/Compose renderer as the panel. */
class QtGuiActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = SirilDarkColors) {
                Surface(Modifier.fillMaxSize()) {
                    QtGuiScreen(onClose = { finish() })
                }
            }
        }
    }
}
