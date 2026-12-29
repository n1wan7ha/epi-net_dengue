package lk.epinet.dengue

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.util.TypedValue
import android.view.View
import android.widget.RemoteViews
import java.time.LocalDate

/** Which widget fits: buttons need 48 dp, so a very small widget only shows how far the checklist has come. */
enum class WidgetShape {
    LARGE, WIDE, SQUARE, SMALL;

    companion object {
        /** Sizes in dp. The launcher gives 0 when it does not know them yet. */
        fun of(width: Int, height: Int): WidgetShape = when {
            width == 0 || height == 0 -> WIDE
            width >= 250 && height >= 300 -> LARGE
            width >= 300 && height >= 130 -> WIDE
            width >= 160 && height >= 180 -> SQUARE
            else -> SMALL
        }
    }
}

/** A different tip each day, the same all day. */
fun <T> List<T>.ofDay(day: LocalDate): T = this[Math.floorMod(day.toEpochDay(), size.toLong()).toInt()]

/** This week's level for my district, and the garden checklist to tap on the home screen. */
class LevelWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        ids.forEach { update(context, manager, it) }
    }

    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, options: Bundle) =
        update(context, manager, id)

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != FLIP) return super.onReceive(context, intent)
        val item = intent.getIntExtra(ITEM, -1)
        // The store draws the widget again after each change.
        if (item in ITEMS.indices) Store.of(context).change { it.flip(item, today()) }
    }

    companion object {
        private const val FLIP = "lk.epinet.dengue.FLIP"
        private const val ITEM = "item"
        private const val CLEAN_UP = 1
        private val BACKS = intArrayOf(R.drawable.widget_0, R.drawable.widget_1, R.drawable.widget_2, R.drawable.widget_3)
        private val BARS = intArrayOf(R.id.bar0, R.id.bar1, R.id.bar2, R.id.bar3, R.id.bar4, R.id.bar5)
        private val NAMES = intArrayOf(R.id.name0, R.id.name1, R.id.name2, R.id.name3, R.id.name4, R.id.name5)
        private val ITEMS = intArrayOf(R.id.item0, R.id.item1, R.id.item2, R.id.item3, R.id.item4, R.id.item5)

        fun refresh(context: Context) {
            val manager = AppWidgetManager.getInstance(context) ?: return
            manager.getAppWidgetIds(ComponentName(context, LevelWidget::class.java)).forEach { update(context, manager, it) }
        }

        private fun update(context: Context, manager: AppWidgetManager, id: Int) {
            // Upright, a widget is as wide as the smallest width and as high as the largest height.
            val size = manager.getAppWidgetOptions(id)
            val shape = WidgetShape.of(
                size.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH), size.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT),
            )
            manager.updateAppWidget(id, draw(context, shape))
        }

        /** Whether to offer the widget: the launcher can place it, and it is not there yet. */
        fun canAdd(context: Context): Boolean {
            val manager = AppWidgetManager.getInstance(context) ?: return false
            return manager.isRequestPinAppWidgetSupported && manager.getAppWidgetIds(ComponentName(context, LevelWidget::class.java)).isEmpty()
        }

        /** Android asks the person first, and shows them the real widget. */
        fun add(context: Context) {
            val preview = Bundle().apply { putParcelable(AppWidgetManager.EXTRA_APPWIDGET_PREVIEW, draw(context, WidgetShape.WIDE)) }
            AppWidgetManager.getInstance(context)?.requestPinAppWidget(ComponentName(context, LevelWidget::class.java), preview, null)
        }

        private fun flip(context: Context, item: Int): PendingIntent = PendingIntent.getBroadcast(
            context, item, Intent(context, LevelWidget::class.java).setAction(FLIP).putExtra(ITEM, item),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        /** A sentence takes the place of the level when there is none, so it is smaller. */
        private fun levelSize(shape: WidgetShape, known: Boolean): Float = when {
            !known -> 16f
            shape == WidgetShape.LARGE -> 34f
            shape == WidgetShape.SMALL -> 26f
            else -> 22f
        }

        private fun draw(base: Context, shape: WidgetShape): RemoteViews {
            val c = Language.wrap(base)
            val store = Store.of(base)
            val mine = store.mine.value
            val district = mine.district?.let { store.site.value?.district(it) }
            val level = district?.now(today())?.level
            val cleared = mine.clearedNow(today())
            // Dark letters on the two light levels, white on the two dark ones.
            val ink = c.getColor(if (level != null && level > 1) R.color.white else R.color.ink)
            val layout = when (shape) {
                WidgetShape.LARGE -> R.layout.widget_large
                WidgetShape.WIDE -> R.layout.widget_wide
                WidgetShape.SQUARE -> R.layout.widget_square
                WidgetShape.SMALL -> R.layout.widget_level
            }
            return RemoteViews(base.packageName, layout).apply {
                setInt(R.id.root, "setBackgroundResource", level?.let { BACKS[it] } ?: R.drawable.widget_none)
                setTextViewText(R.id.place, district?.let { "${it.name.of(Language.code(c))} · ${c.getString(R.string.this_week)}" } ?: c.getString(R.string.app_name))
                setTextViewText(R.id.level, level?.let { c.resources.getStringArray(R.array.levels)[it] } ?: c.getString(if (district == null) R.string.widget_empty else R.string.no_forecast))
                setTextViewTextSize(R.id.level, TypedValue.COMPLEX_UNIT_SP, levelSize(shape, level != null))
                listOf(R.id.place, R.id.level, R.id.cleared).forEach { setTextColor(it, ink) }
                setOnClickPendingIntent(R.id.root, Messages.open(base, CLEAN_UP))
                if (shape == WidgetShape.SMALL) {
                    setTextViewText(R.id.cleared, c.getString(R.string.widget_cleared, cleared.size))
                    BARS.forEachIndexed { i, bar ->
                        setInt(bar, "setColorFilter", ink)
                        setInt(bar, "setImageAlpha", if (i in cleared) 255 else 75)
                    }
                    setViewVisibility(R.id.garden, if (district == null) View.GONE else View.VISIBLE)
                } else {
                    val names = c.resources.getStringArray(R.array.items)
                    val next = names.indices.firstOrNull { it !in cleared }
                    setTextViewText(
                        R.id.cleared,
                        when {
                            next == null -> c.resources.getStringArray(R.array.tips).toList().ofDay(today())
                            cleared.isEmpty() -> c.getString(R.string.widget_start)
                            else -> c.getString(R.string.tap_some, "${cleared.size}", names[next])
                        },
                    )
                    if (shape == WidgetShape.LARGE) NAMES.forEachIndexed { i, view ->
                        setTextViewText(view, names[i])
                        setTextColor(view, ink)
                    }
                    ITEMS.forEachIndexed { i, view ->
                        setImageViewBitmap(view, WidgetArt.tile(i, i in cleared))
                        setContentDescription(view, if (i in cleared) c.getString(R.string.widget_done, names[i]) else names[i])
                        setOnClickPendingIntent(view, flip(base, i))
                    }
                }
            }
        }
    }
}
