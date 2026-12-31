package lk.epinet.dengue

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat

/** The four kinds of message. Each has its own Android channel, so it can also be muted there. */
object Messages {
    private const val WEEKLY = "weekly"
    private const val UP = "level-up"
    private const val RAIN = "rain"
    private const val HERE = "here"
    private const val HERE_QUIET = "here-quiet"

    fun allowed(context: Context): Boolean =
        NotificationManagerCompat.from(context).areNotificationsEnabled() &&
            (Build.VERSION.SDK_INT < 33 ||
                ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED)

    fun channels(base: Context) {
        val c = Language.wrap(base)
        val manager = base.getSystemService(NotificationManager::class.java)
        for ((id, name) in listOf(WEEKLY to R.string.clean_title, UP to R.string.up_title, RAIN to R.string.rain_title)) {
            manager.createNotificationChannel(NotificationChannel(id, c.getString(name), NotificationManager.IMPORTANCE_DEFAULT))
        }
        // A high level makes a sound and shows on top. The lower ones arrive silently.
        manager.createNotificationChannel(NotificationChannel(HERE, c.getString(R.string.here_channel_high), NotificationManager.IMPORTANCE_HIGH))
        manager.createNotificationChannel(NotificationChannel(HERE_QUIET, c.getString(R.string.here_channel_low), NotificationManager.IMPORTANCE_LOW))
    }

    fun weekly(base: Context) {
        val c = Language.wrap(base)
        show(base, 1, WEEKLY, c.getString(R.string.note_weekly_title), c.getString(R.string.note_weekly_text), tab = 1)
    }

    fun levelUp(base: Context, rises: List<Rise>, site: Site) {
        val c = Language.wrap(base)
        val levels = c.resources.getStringArray(R.array.levels)
        val lines = rises.joinToString("\n") {
            val name = site.district(it.code)?.name?.of(Language.code(c)).orEmpty()
            c.getString(R.string.note_up_line, name, levels[it.to], levels[it.from])
        }
        show(base, 2, UP, c.getString(R.string.note_up_title), lines, tab = 0)
    }

    fun rain(base: Context, advisory: Advisory) {
        val c = Language.wrap(base)
        show(base, 3, RAIN, c.getString(R.string.note_rain_title, warningName(c, advisory.kind)), c.getString(R.string.note_rain_text), tab = 0)
    }

    /** Never says a place is safe: a low level still comes with "there can still be dengue here". */
    fun here(base: Context, arrival: Arrival, site: Site) {
        val c = Language.wrap(base)
        val name = site.district(arrival.code)?.name?.of(Language.code(c)) ?: return
        val level = arrival.level
        val title = c.getString(R.string.note_here_title, name, c.resources.getStringArray(R.array.levels)[level])
        val say = c.resources.getStringArray(R.array.say)[level].format(name, c.getString(R.string.in_this_week))
        val advice = if (level == 0) c.getString(R.string.why_low) else c.resources.getStringArray(R.array.todo_help)[1]
        // One number for all of them: on a long trip the newest place replaces the one before.
        show(base, 4, if (level >= 2) HERE else HERE_QUIET, title, "$say. $advice", tab = 0)
    }

    private fun show(context: Context, id: Int, channel: String, title: String, text: String, tab: Int) {
        if (!allowed(context)) return
        channels(context)
        val note = NotificationCompat.Builder(context, channel)
            .setSmallIcon(R.drawable.ic_note)
            .setColor(0xFFA8432A.toInt())
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(open(context, tab))
            .setAutoCancel(true)
            .build()
        try {
            NotificationManagerCompat.from(context).notify(id, note)
        } catch (_: SecurityException) {
            // permission was taken away a moment ago
        }
    }

    /** Opens the app on one of its three tabs. */
    fun open(context: Context, tab: Int): PendingIntent = PendingIntent.getActivity(
        context,
        tab,
        Intent(context, MainActivity::class.java).putExtra(MainActivity.TAB, tab)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
}

private val KINDS = listOf("cyclone", "flood", "heavy_rain", "thunderstorm", "wind", "special")

/** The kind of warning in the reader's language. An unknown kind reads as "special". */
fun warningName(context: Context, kind: String): String =
    context.resources.getStringArray(R.array.warnings)[KINDS.indexOf(kind).takeIf { it >= 0 } ?: KINDS.lastIndex]
