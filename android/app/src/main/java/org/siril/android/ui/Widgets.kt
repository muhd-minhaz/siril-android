package org.siril.android.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.abs

/**
 * A compact slider for the dense Siril panels. Only dragging the thumb changes
 * the value: tapping the track is ignored so scrolling a panel never moves a
 * slider by accident.
 */
@Composable
fun CompactSlider(
    value: Float,
    onValueChange: (Float) -> Unit,
    valueRange: ClosedFloatingPointRange<Float>,
    modifier: Modifier = Modifier,
    trackColor: Color = MaterialTheme.colorScheme.outline,
    activeColor: Color = MaterialTheme.colorScheme.primary,
    thumbColor: Color = MaterialTheme.colorScheme.primary,
    trackHeight: Dp = 5.dp,
    thumbRadius: Dp = 7.dp
) {
    val span = (valueRange.endInclusive - valueRange.start).takeIf { it != 0f } ?: 1f
    val currentValue by rememberUpdatedState(value)
    val currentOnChange by rememberUpdatedState(onValueChange)

    fun valueAt(x: Float, width: Float): Float {
        if (width <= 0f) return value
        val t = (x / width).coerceIn(0f, 1f)
        return valueRange.start + t * span
    }

    Box(
        modifier
            .height(22.dp)
            .pointerInput(valueRange) {
                val radiusPx = thumbRadius.toPx()
                val slop = 8.dp.toPx()
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    val w = size.width.toFloat()
                    val t = ((currentValue - valueRange.start) / span).coerceIn(0f, 1f)
                    val thumbX = radiusPx + t * (w - 2f * radiusPx)
                    // Ignore presses away from the thumb: do not consume, so the
                    // enclosing column can scroll normally.
                    if (abs(down.position.x - thumbX) > radiusPx + slop) return@awaitEachGesture
                    down.consume()
                    while (true) {
                        val event = awaitPointerEvent()
                        val change = event.changes.firstOrNull { it.pressed } ?: break
                        currentOnChange(valueAt(change.position.x, w))
                        change.consume()
                        if (event.changes.none { it.pressed }) break
                    }
                }
            }
    ) {
        Canvas(Modifier.fillMaxSize()) {
            val cy = size.height / 2f
            val th = trackHeight.toPx()
            val radius = thumbRadius.toPx()
            val t = ((value - valueRange.start) / span).coerceIn(0f, 1f)
            val thumbX = radius + t * (size.width - 2f * radius)
            drawRoundRect(
                color = trackColor,
                topLeft = Offset(radius, cy - th / 2f),
                size = Size((size.width - 2f * radius).coerceAtLeast(0f), th),
                cornerRadius = CornerRadius(th / 2f)
            )
            drawRoundRect(
                color = activeColor,
                topLeft = Offset(radius, cy - th / 2f),
                size = Size((thumbX - radius).coerceAtLeast(0f), th),
                cornerRadius = CornerRadius(th / 2f)
            )
            drawCircle(thumbColor, radius = radius, center = Offset(thumbX, cy))
        }
    }
}

/** A thin, unobtrusive scroll-position bar drawn at the right edge of a
 *  scrollable container. It only appears when there is something to scroll. */
@Composable
fun ScrollIndicator(scrollState: ScrollState, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val max = scrollState.maxValue
        if (max <= 0) return@Canvas
        val viewport = size.height
        val thumbH = (viewport * viewport / (max + viewport)).coerceAtLeast(10f)
            .coerceAtMost(viewport)
        val y = (scrollState.value.toFloat() / max) * (viewport - thumbH)
        drawRoundRect(
            color = Color(0x99FFFFFF),
            topLeft = Offset(0f, y),
            size = Size(size.width, thumbH),
            cornerRadius = CornerRadius(size.width / 2f)
        )
    }
}

/** A vertically scrollable column with a thin scroll indicator on its right.
 *  Used for console output, dialog bodies and control-centre tabs. */
@Composable
fun ScrollableColumn(
    modifier: Modifier = Modifier,
    state: ScrollState = rememberScrollState(),
    verticalArrangement: Arrangement.Vertical = Arrangement.Top,
    content: @Composable ColumnScope.() -> Unit
) {
    Box(modifier) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(state).padding(end = 6.dp),
            verticalArrangement = verticalArrangement,
            content = content
        )
        ScrollIndicator(
            state,
            Modifier.align(Alignment.CenterEnd).fillMaxHeight().width(2.dp)
                .padding(vertical = 2.dp)
        )
    }
}

/** Draws a globally smooth Catmull-Rom spline through the given points.
 *  Kept here so every transfer/plot curve in the app uses the same shape. */
fun Path.smoothThrough(points: List<Offset>) {
    if (points.isEmpty()) return
    // Drop repeated endpoints (MTF defaults produce several). Duplicate points
    // give degenerate segments whose tangents fling the curve outside the box.
    val pts = points.filterIndexed { i, p ->
        i == 0 || kotlin.math.abs(p.x - points[i - 1].x) > 0.01f ||
            kotlin.math.abs(p.y - points[i - 1].y) > 0.01f
    }
    if (pts.size < 2) {
        moveTo(pts[0].x, pts[0].y)
        lineTo(pts[0].x, pts[0].y)
        return
    }
    val minX = pts.minOf { it.x }
    val maxX = pts.maxOf { it.x }
    val minY = pts.minOf { it.y }
    val maxY = pts.maxOf { it.y }
    moveTo(pts[0].x, pts[0].y)
    for (i in 0 until pts.size - 1) {
        val p0 = pts.getOrNull(i - 1) ?: pts[i]
        val p1 = pts[i]
        val p2 = pts[i + 1]
        val p3 = pts.getOrNull(i + 2) ?: p2
        cubicTo(
            (p1.x + (p2.x - p0.x) / 6f).coerceIn(minX, maxX),
            (p1.y + (p2.y - p0.y) / 6f).coerceIn(minY, maxY),
            (p2.x - (p3.x - p1.x) / 6f).coerceIn(minX, maxX),
            (p2.y - (p3.y - p1.y) / 6f).coerceIn(minY, maxY),
            p2.x, p2.y
        )
    }
}
