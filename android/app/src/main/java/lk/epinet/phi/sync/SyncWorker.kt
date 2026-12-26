package lk.epinet.phi.sync

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit
import lk.epinet.phi.PhiApp

/**
 * Sends the outbox in the background. Android runs it once a network is there, even if
 * the app was closed or the phone restarted, and retries with growing waits after failures.
 */
class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val syncer = (applicationContext as PhiApp).syncer() ?: return Result.success()
        return when (syncer.run()) {
            is Outcome.Done, Outcome.NeedsSignIn -> Result.success()
            Outcome.TryLater -> Result.retry()
        }
    }

    companion object {
        private const val NAME = "send-outbox"

        /** Ask for a send. Called after each save, at start-up and after sign-in. */
        fun request(context: Context) {
            val work = OneTimeWorkRequestBuilder<SyncWorker>()
                .setConstraints(Constraints(requiredNetworkType = NetworkType.CONNECTED))
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build()
            // Only one sender at a time; a new request runs after the current one finishes.
            WorkManager.getInstance(context)
                .enqueueUniqueWork(NAME, ExistingWorkPolicy.APPEND_OR_REPLACE, work)
        }
    }
}
