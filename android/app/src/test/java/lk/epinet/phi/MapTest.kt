package lk.epinet.phi

import java.io.File
import java.nio.file.Files
import java.security.MessageDigest
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import lk.epinet.phi.data.TaskRow
import lk.epinet.phi.map.MapDownload
import lk.epinet.phi.map.MapProblem
import lk.epinet.phi.map.MapState
import lk.epinet.phi.map.MapStyle
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The map endpoints, faked: serves [file], honours Range, and can break or damage it. */
class MapServer(private val file: ByteArray) : Interceptor {
    var breakAfter: Int? = null // send only this many bytes, then drop the connection
    var damage = false
    var supportsRange = true
    val ranges = mutableListOf<String?>()

    private val sha = MessageDigest.getInstance("SHA-256").digest(file).joinToString("") { "%02x".format(it) }

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (request.header("Authorization") != "Bearer good") return reply(chain, 401, ByteArray(0))
        if (request.url.encodedPath == "/api/v1/basemap") {
            val json = """{"build":"20261226","max_zoom":14,"bytes":${file.size},"sha256":"$sha",
                "attribution":"© OpenStreetMap contributors","url":"/api/v1/basemap/sri-lanka.pmtiles"}"""
            return reply(chain, 200, json.toByteArray())
        }
        val range = request.header("Range")
        ranges += range
        val from = if (supportsRange) range?.removePrefix("bytes=")?.removeSuffix("-")?.toInt() ?: 0 else 0
        var body = file.copyOfRange(from, file.size)
        if (damage) body = body.copyOf().also { it[it.size / 2] = (it[it.size / 2] + 1).toByte() }
        breakAfter?.let { limit ->
            breakAfter = null
            body = body.copyOf(minOf(limit, body.size)) // a short body, as when the line drops
        }
        return reply(chain, if (from > 0) 206 else 200, body)
    }

    private fun reply(chain: Interceptor.Chain, code: Int, bytes: ByteArray) = Response.Builder()
        .request(chain.request()).protocol(Protocol.HTTP_1_1).code(code).message("fake")
        .body(bytes.toResponseBody("application/octet-stream".toMediaType()))
        .build()
}

class MapTest {
    private val file = ByteArray(300_000) { (it * 31 % 251).toByte() }

    private fun setup(server: MapServer, free: Long = Long.MAX_VALUE): Pair<File, MapDownload> {
        val folder = Files.createTempDirectory("map").toFile()
        val client = OkHttpClient.Builder().addInterceptor(server).build()
        return folder to MapDownload(folder, client) { free }
    }

    @Test
    fun downloadsAndChecksTheMap() = runBlocking {
        val (_, map) = setup(MapServer(file))
        map.download("http://test.invalid", "good")
        assertTrue(map.state.value is MapState.Ready)
        assertTrue(file.contentEquals(map.file.readBytes()))
    }

    @Test
    fun aBrokenDownloadContinuesWhereItStopped() = runBlocking {
        val server = MapServer(file).apply { breakAfter = 120_000 }
        val (_, map) = setup(server)
        map.download("http://test.invalid", "good")
        assertTrue("first try stops early", map.state.value is MapState.Failed)
        assertFalse(map.file.exists())
        map.download("http://test.invalid", "good")
        assertEquals(listOf(null, "bytes=120000-"), server.ranges)
        assertTrue(map.state.value is MapState.Ready)
        assertTrue(file.contentEquals(map.file.readBytes()))
    }

    @Test
    fun aServerWithoutRangeSendsAgainFromTheStart() = runBlocking {
        val server = MapServer(file).apply { breakAfter = 50_000; supportsRange = false }
        val (_, map) = setup(server)
        map.download("http://test.invalid", "good")
        map.download("http://test.invalid", "good")
        assertTrue(file.contentEquals(map.file.readBytes()))
    }

    @Test
    fun aDamagedFileIsRefused() = runBlocking {
        val (folder, map) = setup(MapServer(file).apply { damage = true })
        map.download("http://test.invalid", "good")
        val state = map.state.value
        assertTrue(state is MapState.Failed && state.problem == MapProblem.Damaged)
        assertFalse(map.file.exists())
        assertEquals("nothing half-written is kept", 0, folder.listFiles()!!.size)
    }

    @Test
    fun notEnoughSpaceStopsBeforeDownloading() = runBlocking {
        val server = MapServer(file)
        val (_, map) = setup(server, free = 1_000)
        map.download("http://test.invalid", "good")
        val state = map.state.value
        assertTrue(state is MapState.Failed && state.problem is MapProblem.NoSpace)
        assertTrue(server.ranges.isEmpty())
    }

    @Test
    fun anEndedSignInIsExplained() = runBlocking {
        val (_, map) = setup(MapServer(file))
        map.download("http://test.invalid", "expired")
        val state = map.state.value
        assertTrue(state is MapState.Failed && state.problem == MapProblem.SignInEnded)
    }

    @Test
    fun styleIsValidAndUsesOnlyFilesOnThePhone() {
        val style = Json.parseToJsonElement(MapStyle.json("/data/x/sri-lanka.pmtiles", "© OSM \"quoted\"")).jsonObject
        val base = style["sources"]!!.jsonObject["base"]!!.jsonObject
        assertEquals("pmtiles://file:///data/x/sri-lanka.pmtiles", base["url"]!!.jsonPrimitive.content)
        assertTrue(style["glyphs"]!!.jsonPrimitive.content.startsWith("asset://"))
        val ids = style["layers"]!!.jsonArray.map { it.jsonObject["id"]!!.jsonPrimitive.content }
        assertEquals(ids.size, ids.toSet().size)
        assertEquals("tasks are drawn last, on top", MapStyle.TASKS, ids.last())
    }

    @Test
    fun taskPointsCarryTheirState() {
        fun task(id: String, priority: String, status: String, lat: Double? = 9.3) = TaskRow(
            id = id, username = "u", priority = priority, dueAt = "", status = status, category = "tyre",
            mohName = "m", reports = 1, lat = lat, lng = 80.4, inspectedAt = null,
        )
        val json = MapStyle.tasks(
            listOf(task("a", "HIGH", "ASSIGNED"), task("b", "ROUTINE", "ASSIGNED"),
                task("c", "ROUTINE", "DONE"), task("d", "HIGH", "ASSIGNED"), task("e", "ROUTINE", "ASSIGNED", lat = null)),
            recordedHere = setOf("d"),
        )
        val features = Json.parseToJsonElement(json).jsonObject["features"]!!.jsonArray
        val states = features.associate {
            val p = it.jsonObject["properties"]!!.jsonObject
            p["task"]!!.jsonPrimitive.content to p["state"]!!.jsonPrimitive.content
        }
        assertEquals(mapOf("a" to "urgent", "b" to "routine", "c" to "done", "d" to "recorded"), states)
        val first = features[0].jsonObject["geometry"]!!.jsonObject["coordinates"]!!.jsonArray
        assertEquals("GeoJSON is longitude first", 80.4, first[0].jsonPrimitive.content.toDouble(), 0.0)
    }
}
