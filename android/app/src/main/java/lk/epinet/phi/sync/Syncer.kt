package lk.epinet.phi.sync

import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import lk.epinet.phi.data.OutboxDao
import lk.epinet.phi.data.OutboxRow
import lk.epinet.phi.net.Api
import lk.epinet.phi.net.ApiError
import lk.epinet.phi.net.InspectionDto

/** What one sending attempt ended with. */
sealed interface Outcome {
    /** Nothing left to send (some may have been refused by the server). */
    data class Done(val sent: Int, val refused: Int) : Outcome

    /** No network, or the server had a problem: try again later. Nothing was lost. */
    data object TryLater : Outcome

    /** The token is missing or expired. Records wait until the PHI signs in again. */
    data object NeedsSignIn : Outcome
}

/**
 * Sends waiting inspections from the outbox to the server.
 *
 * The rule that makes it safe: a record leaves the PENDING state only after the server
 * names its uuid, as received (SENT) or as refused with a reason (REFUSED). If the
 * connection drops at any moment, the record stays PENDING and is sent again later with
 * the same uuid; the server stores each uuid once. So nothing is lost and nothing doubles.
 */
class Syncer(
    private val outbox: OutboxDao,
    private val api: Api,
    private val username: String,
    private val token: () -> String?,
    private val tokenRejected: () -> Unit,
    private val now: () -> Long = System::currentTimeMillis,
) {
    suspend fun run(): Outcome {
        var sent = 0
        var refused = 0
        while (true) {
            val batch = outbox.pending(username, BATCH)
            if (batch.isEmpty()) return Outcome.Done(sent, refused)
            val key = token() ?: return Outcome.NeedsSignIn
            val step = try {
                send(key, batch)
            } catch (e: ApiError) {
                when {
                    e.status == 401 || e.status == 403 -> {
                        tokenRejected()
                        return Outcome.NeedsSignIn
                    }
                    e.status == 429 || e.status >= 500 -> return Outcome.TryLater
                    batch.size > 1 -> sendOneByOne(key, batch) // find the one bad record
                    else -> {
                        outbox.markRefused(batch[0].uuid, "refused: ${e.message}")
                        Step(0, 1)
                    }
                }
            } catch (_: IOException) {
                return Outcome.TryLater
            }
            sent += step.sent
            refused += step.refused
            if (step.sent + step.refused == 0) return Outcome.TryLater // no progress: stop looping
        }
    }

    private data class Step(val sent: Int, val refused: Int)

    private suspend fun send(key: String, batch: List<OutboxRow>): Step {
        val reply = withContext(Dispatchers.IO) { api.sync(key, batch.map { it.toDto() }) }
        val ours = batch.map { it.uuid }.toSet()
        val acknowledged = reply.acknowledged.filter { it in ours }
        if (acknowledged.isNotEmpty()) outbox.markSent(acknowledged, now())
        val conflicts = reply.conflicts.filter { it.uuid in ours }
        conflicts.forEach { outbox.markRefused(it.uuid, it.reason) }
        return Step(acknowledged.size, conflicts.size)
    }

    /** The server refused the whole batch as malformed: send each alone to keep the good ones. */
    private suspend fun sendOneByOne(key: String, batch: List<OutboxRow>): Step {
        var sent = 0
        var refused = 0
        for (row in batch) {
            try {
                val step = send(key, listOf(row))
                sent += step.sent
                refused += step.refused
            } catch (e: ApiError) {
                if (e.status == 401 || e.status == 403 || e.status == 429 || e.status >= 500) throw e
                outbox.markRefused(row.uuid, "refused: ${e.message}")
                refused += 1
            }
        }
        return Step(sent, refused)
    }

    companion object {
        /** The server takes at most 200 records per call. */
        const val BATCH = 200
    }
}

fun OutboxRow.toDto() = InspectionDto(
    uuid = uuid,
    taskId = taskId,
    inspectedAt = inspectedAt,
    larvicideG = larvicideG,
    wetContainers = wetContainers,
    positiveContainers = positiveContainers,
    notes = notes,
)
