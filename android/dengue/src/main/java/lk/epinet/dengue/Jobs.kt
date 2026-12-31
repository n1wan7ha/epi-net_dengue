package lk.epinet.dengue

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.Duration
import java.time.Instant
import java.time.ZonedDateTime

/**
 * Twice a day: download the public files, compare them with the saved places on the phone, and
 * tell the person when a level went up. Android decides the exact moment and may delay it.
 */
class CheckWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val store = Store.of(applicationContext)
        store.refresh()
        val site = store.site.value
        if (site != null) {
            var rises = emptyList<Rise>()
            store.change { mine -> levelCheck(mine, site, today()).also { rises = it.first }.second }
            if (rises.isNotEmpty()) Messages.levelUp(applicationContext, rises, site)
        }
        store.alerts.value?.let { alerts ->
            var found: Advisory? = null
            store.change { mine -> rainCheck(mine, alerts, Instant.now()).also { found = it.first }.second }
            found?.let { Messages.rain(applicationContext, it) }
        }
        // The phone may have arrived somewhere before there was a forecast for this week.
        var arrival: Arrival? = null
        store.change { mine -> areaCheck(mine, site, mine.area, today()).also { arrival = it.first }.second }
        if (site != null) arrival?.let { Messages.here(applicationContext, it, site) }
        return Result.success()
    }

    companion object {
        fun schedule(context: Context) {
            // No network condition: without internet it still moves the widget to the new week.
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "check",
                ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<CheckWorker>(Duration.ofHours(12)).build(),
            )
        }
    }
}

/** The weekly reminder. One alarm at a time; each one sets the next. */
class Reminder : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        // Also called after a restart, an update or a clock change, when alarms must be set again.
        if (intent.action == DUE && Store.of(context).mine.value.weekly) Messages.weekly(context)
        schedule(context)
        Here.schedule(context)
    }

    companion object {
        private const val DUE = "lk.epinet.dengue.REMIND"

        fun schedule(context: Context) {
            val alarms = context.getSystemService(AlarmManager::class.java)
            val alarm = PendingIntent.getBroadcast(
                context,
                0,
                Intent(context, Reminder::class.java).setAction(DUE),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
            val mine = Store.of(context).mine.value
            alarms.cancel(alarm)
            // An ordinary alarm: a few minutes late is fine, and it needs no special permission.
            if (mine.weekly) {
                val due = nextReminder(ZonedDateTime.now(), mine.day, mine.hour, mine.minute)
                alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, due.toInstant().toEpochMilli(), alarm)
            }
        }
    }
}
