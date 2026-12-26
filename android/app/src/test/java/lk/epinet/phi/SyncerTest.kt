package lk.epinet.phi

import java.io.IOException
import java.util.UUID
import kotlin.random.Random
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import lk.epinet.phi.data.OutboxDao
import lk.epinet.phi.data.OutboxRow
import lk.epinet.phi.net.Api
import lk.epinet.phi.sync.Outcome
import lk.epinet.phi.sync.Syncer
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The outbox table, kept in memory. Same rules as the Room queries. */
class MemoryOutbox : OutboxDao {
    val rows = MutableStateFlow<Map<String, OutboxRow>>(emptyMap())

    override suspend fun add(row: OutboxRow) {
        check(row.uuid !in rows.value) { "uuid used twice" }
        rows.value = rows.value + (row.uuid to row)
    }

    override fun watch(username: String): Flow<List<OutboxRow>> =
        rows.map { all -> all.values.filter { it.username == username } }

    override suspend fun pending(username: String, limit: Int) = rows.value.values
        .filter { it.username == username && it.state == OutboxRow.PENDING }
        .sortedBy { it.savedAtMillis }
        .take(limit)

    override suspend fun markSent(uuids: List<String>, now: Long) {
        rows.value = rows.value.mapValues { (k, v) ->
            if (k in uuids) v.copy(state = OutboxRow.SENT, sentAtMillis = now) else v
        }
    }

    override suspend fun markRefused(uuid: String, reason: String) {
        rows.value = rows.value.mapValues { (k, v) ->
            if (k == uuid) v.copy(state = OutboxRow.REFUSED, reason = reason) else v
        }
    }
}

/**
 * The sync endpoint, faked inside OkHttp. It follows the real API: one row per uuid
 * ("on conflict do nothing"), and it names each uuid as acknowledged or a conflict.
 * Faults are injected at random: the connection drops before the server reads the
 * request, or after the server stored it but before the answer arrives, or the server
 * answers 503.
 */
class FlakyServer(private val random: Random, private val faultRate: Double) : Interceptor {
    val stored = mutableMapOf<String, String>() // uuid -> task id
    var receivedRows = 0
    var faults = 0
    var lostAnswers = 0 // stored on the server, but the phone never heard back

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (random.nextDouble() < faultRate / 3) {
            faults++
            throw IOException("connection dropped before sending")
        }
        if (random.nextDouble() < faultRate / 3) {
            faults++
            return reply(chain, 503, """{"title":"Service Unavailable"}""")
        }
        val buffer = Buffer().also { request.body!!.writeTo(it) }
        val mutations = Json.parseToJsonElement(buffer.readUtf8()).jsonObject["mutations"]!!.jsonArray
        val acknowledged = buildJsonArray {
            for (m in mutations) {
                val row = m.jsonObject
                val uuid = row["client_mutation_uuid"]!!.jsonPrimitive.content
                val task = row["task_id"]!!.jsonPrimitive.content
                receivedRows++
                if (positive(row) <= wet(row)) {
                    stored.putIfAbsent(uuid, task)
                    add(JsonPrimitive(uuid))
                }
            }
        }
        val conflicts = buildJsonArray {
            for (m in mutations) {
                val row = m.jsonObject
                if (positive(row) > wet(row)) {
                    add(buildJsonObject {
                        put("client_mutation_uuid", row["client_mutation_uuid"]!!.jsonPrimitive.content)
                        put("reason", "invalid values")
                    })
                }
            }
        }
        if (random.nextDouble() < faultRate / 3) {
            faults++
            lostAnswers++
            throw IOException("connection dropped after the server stored the records")
        }
        val body = buildJsonObject {
            put("demo_mode", true)
            put("acknowledged_uuids", acknowledged)
            put("conflicts", conflicts)
        }
        return reply(chain, 200, body.toString())
    }

    private fun wet(row: JsonObject) = row["wet_containers"]!!.jsonPrimitive.int
    private fun positive(row: JsonObject) = row["positive_containers"]!!.jsonPrimitive.int

    private fun reply(chain: Interceptor.Chain, code: Int, json: String) = Response.Builder()
        .request(chain.request())
        .protocol(Protocol.HTTP_1_1)
        .code(code)
        .message("fake")
        .body(json.toResponseBody("application/json".toMediaType()))
        .build()
}

class SyncerTest {
    private fun row(username: String, task: String, wet: Int, positive: Int, at: Long) = OutboxRow(
        uuid = UUID.randomUUID().toString(),
        username = username,
        taskId = task,
        inspectedAt = "2026-12-26T10:15:00+05:30",
        larvicideG = 1.5,
        wetContainers = wet,
        positiveContainers = positive,
        notes = null,
        savedAtMillis = at,
    )

    private fun syncer(outbox: OutboxDao, server: FlakyServer, token: () -> String? = { "t" }) =
        Syncer(
            outbox = outbox,
            api = Api("http://test.invalid", OkHttpClient.Builder().addInterceptor(server).build()),
            username = "phi.test.1a",
            token = token,
            tokenRejected = {},
        )

    /**
     * The NFR4 target: 100 runs with faults, 0 records lost and 0 stored twice.
     * Records are saved while sending is going on, as on a real phone.
     */
    @Test
    fun hundredFaultyRunsLoseNothingAndDoubleNothing() = runBlocking {
        var totalFaults = 0
        var totalLostAnswers = 0
        repeat(100) { run ->
            val random = Random(20261226 + run)
            val outbox = MemoryOutbox()
            val server = FlakyServer(random, faultRate = 0.5)
            val sender = syncer(outbox, server)
            val saved = mutableListOf<OutboxRow>()
            var clock = 0L
            repeat(40) {
                val record = row("phi.test.1a", "task-${random.nextInt(5)}", 3, 1, clock++)
                outbox.add(record)
                saved += record
                if (random.nextInt(4) == 0) sender.run() // sending while still recording
            }
            var attempts = 0
            while (outbox.pending("phi.test.1a", 1).isNotEmpty()) {
                sender.run()
                attempts++
                check(attempts < 500) { "run $run never finished" }
            }
            totalFaults += server.faults
            totalLostAnswers += server.lostAnswers

            val final = outbox.rows.value
            assertEquals("run $run: every record is marked sent", saved.size, final.values.count { it.state == OutboxRow.SENT })
            assertEquals("run $run: none lost on the server", saved.map { it.uuid }.toSet(), server.stored.keys)
            assertEquals("run $run: stored once each", saved.size, server.stored.size)
            saved.forEach { assertEquals(it.taskId, server.stored[it.uuid]) }
        }
        println("100 runs: $totalFaults faults injected, $totalLostAnswers answers lost after storing")
        assertTrue("faults were really injected ($totalFaults)", totalFaults >= 300)
        assertTrue("the hard case happened ($totalLostAnswers)", totalLostAnswers >= 100)
    }

    @Test
    fun aRefusedRecordDoesNotBlockTheOthers() = runBlocking {
        val outbox = MemoryOutbox()
        val good = row("phi.test.1a", "a", 3, 1, 1)
        val bad = row("phi.test.1a", "a", 1, 5, 2) // more positive than wet
        outbox.add(good)
        outbox.add(bad)
        val outcome = syncer(outbox, FlakyServer(Random(1), 0.0)).run()
        assertEquals(Outcome.Done(sent = 1, refused = 1), outcome)
        assertEquals(OutboxRow.REFUSED, outbox.rows.value.getValue(bad.uuid).state)
        assertEquals("invalid values", outbox.rows.value.getValue(bad.uuid).reason)
    }

    @Test
    fun withoutATokenRecordsWaitSafely() = runBlocking {
        val outbox = MemoryOutbox()
        outbox.add(row("phi.test.1a", "a", 2, 0, 1))
        val server = FlakyServer(Random(1), 0.0)
        assertEquals(Outcome.NeedsSignIn, syncer(outbox, server, token = { null }).run())
        assertEquals(1, outbox.pending("phi.test.1a", 10).size)
        assertEquals(0, server.receivedRows)
    }

    @Test
    fun anotherPhisRecordsAreNotSent() = runBlocking {
        val outbox = MemoryOutbox()
        outbox.add(row("phi.other.2b", "a", 2, 0, 1))
        val server = FlakyServer(Random(1), 0.0)
        assertEquals(Outcome.Done(0, 0), syncer(outbox, server).run())
        assertEquals(0, server.receivedRows)
    }
}
