package lk.epinet.dengue

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import androidx.core.graphics.PathParser
import androidx.core.graphics.createBitmap
import lk.epinet.dengue.ui.Art
import lk.epinet.dengue.ui.Piece

/** The garden's own drawings as round buttons: a widget can only show ready pictures. */
object WidgetArt {
    /** The drawing is 132 wide; pictures are made twice as large so they stay sharp on a large widget. */
    private const val SIZE = 132
    private const val SHARP = 2
    private const val WATER = 0xFF2B8FC0

    // The gutter is a thin line without a piece of roof above it.
    private val roof = Piece("M250 262l34-52h74v52z", fill = 0xFFC4512F)
    private val done = mutableMapOf<Pair<Int, Boolean>, Bitmap>()

    @Synchronized
    fun tile(item: Int, cleared: Boolean): Bitmap = done.getOrPut(item to cleared) { draw(item, cleared) }

    private fun draw(item: Int, cleared: Boolean): Bitmap {
        val bitmap = createBitmap(SIZE * SHARP, SIZE * SHARP)
        val canvas = Canvas(bitmap).apply { scale(SHARP.toFloat(), SHARP.toFloat()) }
        val paint = Paint(Paint.ANTI_ALIAS_FLAG)
        val middle = SIZE / 2f
        paint.color = if (cleared) 0xFF1F5B43.toInt() else 0xFFFFF6DC.toInt()
        canvas.drawCircle(middle, middle, middle - 2, paint)
        if (cleared) {
            paint.color = 0xFFFFFFFF.toInt()
            paint.style = Paint.Style.STROKE
            // A thin edge keeps the green button visible on the dark red level.
            paint.strokeWidth = 4f
            canvas.drawCircle(middle, middle, middle - 4, paint)
            paint.strokeWidth = 13f
            paint.strokeCap = Paint.Cap.ROUND
            paint.strokeJoin = Paint.Join.ROUND
            canvas.drawPath(PathParser.createPathFromPathData("M40 69l18 18l35 -39"), paint)
            return bitmap
        }
        val pieces = (if (item == 0) listOf(roof) else emptyList()) + Art.spots[item].pieces
        val paths = pieces.map { PathParser.createPathFromPathData(it.path) }
        val all = Path().also { sum -> paths.forEach(sum::addPath) }
        val bounds = RectF().also { @Suppress("DEPRECATION") all.computeBounds(it, true) }
        val room = RectF(24f, 24f, SIZE - 24f, SIZE - 24f)
        val fit = Matrix().apply { setRectToRect(bounds, room, Matrix.ScaleToFit.CENTER) }
        pieces.forEachIndexed { i, piece ->
            paint.color = (if (piece.water) WATER else piece.fill ?: return@forEachIndexed).toInt()
            paths[i].transform(fit)
            canvas.drawPath(paths[i], paint)
        }
        return bitmap
    }
}
