package org.siril.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.zIndex
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Compact processing overlay: translucent tint, live log tail, progress and cancel. */
@Composable
fun ProcessingPopup(
    command: String,
    logs: List<String>,
    onMinimize: () -> Unit = {},
    onCancel: () -> Unit
) {
    Box(
        // Low-opacity dark tint: the main window stays clearly visible behind.
        Modifier.fillMaxSize().background(Color(0x99222222)).zIndex(10f),
        contentAlignment = Alignment.Center
    ) {
        Card(
            Modifier.widthIn(max = 340.dp).padding(16.dp),
            colors = CardDefaults.cardColors(containerColor = Color(0xFF1B1B1B)),
            elevation = CardDefaults.cardElevation(defaultElevation = 0.dp)
        ) {
            Column(
                Modifier.padding(10.dp),
                verticalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                Text(
                    "Applying: $command",
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1
                )
                LinearProgressIndicator(Modifier.fillMaxWidth())
                Text(
                    logs.lastOrNull() ?: "Processing...",
                    fontSize = 10.sp,
                    color = Color(0xFFD0D0D0),
                    maxLines = 2
                )
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                    TextButton(onClick = onCancel) { Text("Cancel", fontSize = 11.sp) }
                }
            }
        }
    }
}
