package lk.epinet.dengue.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

private class Ready(val piece: Piece, val path: Path)

private fun ready(pieces: List<Piece>) = pieces.map { Ready(it, PathParser().parsePathString(it.path).toPath()) }

private fun DrawScope.paint(shapes: List<Ready>, water: Color) = shapes.forEach { (piece, path) ->
    if (piece.water) drawPath(path, water)
    piece.fill?.let { drawPath(path, Color(it)) }
    piece.line?.let { drawPath(path, Color(it), style = Stroke(piece.width, cap = StrokeCap.Round, join = StrokeJoin.Round)) }
}

private operator fun Ready.component1() = piece
private operator fun Ready.component2() = path

/** One of the three small pictures. Decoration only: the words beside it say the same. */
@Composable
fun Picture(pieces: List<Piece>, modifier: Modifier = Modifier) {
    val shapes = remember(pieces) { ready(pieces) }
    val water = LocalColours.current.water
    Canvas(modifier.aspectRatio(1f)) {
        scale(size.width / 64f, Offset.Zero) { paint(shapes, water) }
    }
}

// The part of the website's 800 x 560 drawing that fits a phone.
private const val LEFT = 120f
private const val TOP = 40f
private const val WIDE = 640f
private const val HIGH = 520f

/** The garden is the checklist: each thing that holds water is a tick box. */
@Composable
fun Garden(names: List<String>, cleared: Set<Int>, onFlip: (Int) -> Unit) {
    val scene = remember { ready(Art.garden) }
    val spots = remember { Art.spots.map { ready(it.pieces) } }
    val c = LocalColours.current
    BoxWithConstraints(Modifier.fillMaxWidth().aspectRatio(WIDE / HIGH).background(c.sky).clipToBounds()) {
        val unit = maxWidth / WIDE
        Canvas(Modifier.matchParentSize()) {
            scale(size.width / WIDE, Offset.Zero) {
                translate(-LEFT, -TOP) {
                    paint(scene, c.water)
                    spots.forEachIndexed { i, shapes ->
                        val done = i in cleared
                        paint(shapes, if (done) Color.White.copy(alpha = 0.25f) else c.water)
                        val at = Offset(Art.spots[i].x, Art.spots[i].y)
                        if (done) {
                            drawCircle(c.sun, 56f, at, style = Stroke(6f))
                            val tick = at + Offset(40f, -42f)
                            drawCircle(c.sun, 24f, tick)
                            val mark = Path().apply {
                                moveTo(tick.x - 11, tick.y)
                                relativeLineTo(8f, 8f)
                                relativeLineTo(14f, -16f)
                            }
                            drawPath(mark, Color(0xFF16302B), style = Stroke(6f))
                        } else {
                            drawCircle(Color.White, 56f, at, style = Stroke(4f, pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 8f))))
                        }
                    }
                }
            }
        }
        Art.spots.forEachIndexed { i, spot ->
            Box(
                Modifier
                    .offset(unit * (spot.x - LEFT - 56), unit * (spot.y - TOP - 56))
                    .size((unit * 112).coerceAtLeast(48.dp))
                    .clip(CircleShape)
                    .toggleable(i in cleared, role = Role.Checkbox) { onFlip(i) }
                    .semantics { contentDescription = names[i] },
            )
        }
    }
}
