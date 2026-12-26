package lk.epinet.phi.map

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.security.MessageDigest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import lk.epinet.phi.net.Api
import okhttp3.OkHttpClient
import okhttp3.Request

/** What the server says about its offline map (GET /api/v1/basemap). */
@Serializable
data class BasemapInfo(
    val build: String,
    @SerialName("max_zoom") val maxZoom: Int,
    val bytes: Long,
    val sha256: String,
    val attribution: String,
    val url: String = "/api/v1/basemap/sri-lanka.pmtiles",
)

sealed interface MapState {
    data object Missing : MapState
    data class Downloading(val done: Long, val total: Long) : MapState
    data class Ready(val info: BasemapInfo) : MapState
    data class Failed(val problem: MapProblem, val previous: BasemapInfo?) : MapState
}

/** Why a download failed. The screen turns it into text in the chosen language. */
sealed interface MapProblem {
    data class NoSpace(val mbNeeded: Long) : MapProblem
    data object Damaged : MapProblem
    data object NotSaved : MapProblem
    data object StoppedEarly : MapProblem
    data object SignInEnded : MapProblem
    data object NoMapOnServer : MapProblem
    data class Http(val code: Int) : MapProblem
    data object Network : MapProblem
}

private class MapError(val problem: MapProblem) : IOException(problem.toString())

/**
 * Keeps one offline map file on the phone: downloads it once, resumes a broken download,
 * and only accepts it when its SHA-256 matches what the server said. No Android code, so
 * it is tested on the laptop.
 */
@Suppress("UsableSpace") // free space without clearable caches: the cautious answer, and no Android code
class MapDownload(
    private val folder: File,
    private val client: OkHttpClient = Api.defaultClient(),
    private val freeBytes: (File) -> Long = { it.usableSpace },
) {
    val file = File(folder, "sri-lanka.pmtiles")
    private val part = File(folder, "sri-lanka.pmtiles.part")
    private val about = File(folder, "sri-lanka.json")
    private val current = MutableStateFlow(installed()?.let { MapState.Ready(it) } ?: MapState.Missing)
    val state: StateFlow<MapState> = current.asStateFlow()

    /** Download (or finish downloading) the server's map. Safe to call again after a failure. */
    suspend fun download(serverUrl: String, token: String) = withContext(Dispatchers.IO) {
        val before = installed()
        try {
            folder.mkdirs()
            val info = fetchInfo(serverUrl, token)
            if (before?.sha256 == info.sha256 && file.isFile) {
                current.value = MapState.Ready(before)
                return@withContext
            }
            val still = info.bytes - (if (part.isFile) part.length() else 0L)
            if (freeBytes(folder) < still + SPARE) {
                throw MapError(MapProblem.NoSpace(mb(still + SPARE)))
            }
            fetchFile(serverUrl + info.url, token, info.bytes)
            if (sha256(part) != info.sha256) {
                part.delete()
                throw MapError(MapProblem.Damaged)
            }
            if (file.exists()) file.delete()
            if (!part.renameTo(file)) throw MapError(MapProblem.NotSaved)
            about.writeText(Api.JSON.encodeToString(BasemapInfo.serializer(), info))
            current.value = MapState.Ready(info)
        } catch (e: MapError) {
            current.value = MapState.Failed(e.problem, before)
        } catch (_: IOException) {
            current.value = MapState.Failed(MapProblem.Network, before)
        }
    }

    fun delete() {
        file.delete()
        part.delete()
        about.delete()
        current.value = MapState.Missing
    }

    private fun installed(): BasemapInfo? {
        if (!file.isFile || !about.isFile) return null
        return runCatching { Api.JSON.decodeFromString(BasemapInfo.serializer(), about.readText()) }
            .getOrNull()
    }

    private fun fetchInfo(serverUrl: String, token: String): BasemapInfo {
        val request = Request.Builder().url(serverUrl.trimEnd('/') + "/api/v1/basemap")
            .header("Authorization", "Bearer $token").build()
        client.newCall(request).execute().use { r ->
            if (!r.isSuccessful) {
                throw MapError(problemFor(r.code))
            }
            return Api.JSON.decodeFromString(BasemapInfo.serializer(), r.body.string())
        }
    }

    /** Append to the .part file from where it stopped (HTTP Range), reporting progress. */
    private suspend fun fetchFile(url: String, token: String, total: Long) {
        var have = if (part.isFile) part.length() else 0L
        if (have > total) {
            part.delete()
            have = 0
        }
        val builder = Request.Builder().url(url).header("Authorization", "Bearer $token")
        if (have > 0) builder.header("Range", "bytes=$have-")
        client.newCall(builder.build()).execute().use { r ->
            if (!r.isSuccessful) throw MapError(problemFor(r.code))
            val resumed = r.code == 206
            if (!resumed) have = 0 // the server sent the whole file: start again
            FileOutputStream(part, resumed).use { out ->
                val input = r.body.byteStream()
                val buffer = ByteArray(64 * 1024)
                current.value = MapState.Downloading(have, total)
                while (true) {
                    currentCoroutineContext().ensureActive()
                    val n = input.read(buffer)
                    if (n < 0) break
                    out.write(buffer, 0, n)
                    have += n
                    current.value = MapState.Downloading(have, total)
                }
            }
        }
        if (have != total) throw MapError(MapProblem.StoppedEarly)
    }

    companion object {
        private const val SPARE = 20L * 1024 * 1024 // keep some room free on the phone

        private fun problemFor(code: Int) = when (code) {
            401, 403 -> MapProblem.SignInEnded
            404 -> MapProblem.NoMapOnServer
            else -> MapProblem.Http(code)
        }

        fun mb(bytes: Long) = (bytes + 999_999) / 1_000_000

        fun sha256(file: File): String {
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { input ->
                val buffer = ByteArray(1 shl 20)
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    digest.update(buffer, 0, n)
                }
            }
            return digest.digest().joinToString("") { "%02x".format(it) }
        }
    }
}
