package lk.epinet.dengue

import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews

/** This week's level for my district, and how far the garden checklist has come. */
class LevelWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        ids.forEach { manager.updateAppWidget(it, draw(context)) }
    }

    companion object {
        private val BACKS = intArrayOf(R.drawable.widget_0, R.drawable.widget_1, R.drawable.widget_2, R.drawable.widget_3)
        private val BARS = intArrayOf(R.id.bar0, R.id.bar1, R.id.bar2, R.id.bar3, R.id.bar4, R.id.bar5)

        fun refresh(context: Context) {
            val manager = AppWidgetManager.getInstance(context) ?: return
            val ids = manager.getAppWidgetIds(ComponentName(context, LevelWidget::class.java))
            if (ids.isNotEmpty()) manager.updateAppWidget(ids, draw(context))
        }

        /** Whether to offer the widget: the launcher can place it, and it is not there yet. */
        fun canAdd(context: Context): Boolean {
            val manager = AppWidgetManager.getInstance(context) ?: return false
            return manager.isRequestPinAppWidgetSupported && manager.getAppWidgetIds(ComponentName(context, LevelWidget::class.java)).isEmpty()
        }

        /** Android asks the person first, and shows them the real widget. */
        fun add(context: Context) {
            val preview = Bundle().apply { putParcelable(AppWidgetManager.EXTRA_APPWIDGET_PREVIEW, draw(context)) }
            AppWidgetManager.getInstance(context)?.requestPinAppWidget(ComponentName(context, LevelWidget::class.java), preview, null)
        }

        private fun draw(base: Context): RemoteViews {
            val c = Language.wrap(base)
            val store = Store.of(base)
            val mine = store.mine.value
            val district = mine.district?.let { store.site.value?.district(it) }
            val level = district?.now(today())?.level
            val cleared = mine.clearedNow(today())
            // Dark letters on the two light levels, white on the two dark ones.
            val ink = c.getColor(if (level != null && level > 1) R.color.white else R.color.ink)
            return RemoteViews(base.packageName, R.layout.widget_level).apply {
                setInt(R.id.root, "setBackgroundResource", level?.let { BACKS[it] } ?: R.drawable.widget_none)
                setTextViewText(R.id.place, district?.let { "${it.name.of(Language.code(c))} · ${c.getString(R.string.this_week)}" } ?: c.getString(R.string.app_name))
                setTextViewText(R.id.level, level?.let { c.resources.getStringArray(R.array.levels)[it] } ?: c.getString(if (district == null) R.string.widget_empty else R.string.no_forecast))
                setTextViewTextSize(R.id.level, android.util.TypedValue.COMPLEX_UNIT_SP, if (level == null) 16f else 26f)
                setTextViewText(R.id.cleared, c.getString(R.string.widget_cleared, cleared.size))
                listOf(R.id.place, R.id.level, R.id.cleared).forEach { setTextColor(it, ink) }
                BARS.forEachIndexed { i, bar ->
                    setInt(bar, "setColorFilter", ink)
                    setInt(bar, "setImageAlpha", if (i in cleared) 255 else 75)
                }
                setViewVisibility(R.id.garden, if (district == null) View.GONE else View.VISIBLE)
                setOnClickPendingIntent(R.id.root, Messages.open(base, 0))
            }
        }
    }
}
