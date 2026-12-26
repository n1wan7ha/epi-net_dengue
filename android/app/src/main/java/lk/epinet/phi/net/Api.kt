package lk.epinet.phi.net

import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import okhttp3.Credentials
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

/** The server answered, but not with success. [status] is the HTTP code. */
class ApiError(val status: Int, message: String) : IOException(message)

@Serializable
data class SignedIn(
    @SerialName("access_token") val token: String,
    @SerialName("expires_in") val expiresIn: Long,
    val role: String,
)

@Serializable
data class TaskDto(
    val id: String,
    val priority: String,
    @SerialName("due_at") val dueAt: String,
    val status: String,
    val category: String,
    @SerialName("moh_name") val mohName: String,
    val reports: Int,
    val lat: Double? = null,
    val lng: Double? = null,
    @SerialName("inspected_at") val inspectedAt: String? = null,
)

@Serializable
data class InspectionDto(
    @SerialName("client_mutation_uuid") val uuid: String,
    @SerialName("task_id") val taskId: String,
    @SerialName("inspected_at") val inspectedAt: String,
    @SerialName("larvicide_bti_g") val larvicideG: Double,
    @SerialName("wet_containers") val wetContainers: Int,
    @SerialName("positive_containers") val positiveContainers: Int,
    @SerialName("action_notes") val notes: String? = null,
)

@Serializable
data class Conflict(
    @SerialName("client_mutation_uuid") val uuid: String,
    val reason: String,
)

@Serializable
data class SyncReply(
    @SerialName("acknowledged_uuids") val acknowledged: List<String>,
    val conflicts: List<Conflict>,
)

@Serializable private data class SignInBody(val username: String, val password: String)
@Serializable private data class TaskList(val tasks: List<TaskDto>)
@Serializable private data class SyncBody(val mutations: List<InspectionDto>)
@Serializable private data class Problem(val detail: String? = null, val title: String? = null)

/**
 * The three calls the PHI app makes to the Track B demo API.
 * Every call can throw [IOException] (no network) or [ApiError] (the server said no).
 */
class Api(private val baseUrl: String, private val client: OkHttpClient = defaultClient()) {

    /** Sign in: the demo gate password (Basic) plus the PHI's own account. */
    fun signIn(gateUser: String, gatePassword: String, username: String, password: String): SignedIn {
        val request = Request.Builder()
            .url(url("/api/v1/demo/token"))
            .header("Authorization", Credentials.basic(gateUser, gatePassword))
            .post(JSON.encodeToString(SignInBody(username, password)).toRequestBody(MEDIA))
            .build()
        return JSON.decodeFromString(call(request))
    }

    fun tasks(token: String): List<TaskDto> {
        val request = Request.Builder().url(url("/api/v1/tasks")).bearer(token).get().build()
        return JSON.decodeFromString<TaskList>(call(request)).tasks
    }

    fun sync(token: String, inspections: List<InspectionDto>): SyncReply {
        val body = JSON.encodeToString(SyncBody(inspections)).toRequestBody(MEDIA)
        val request = Request.Builder().url(url("/api/v1/inspections/sync")).bearer(token)
            .post(body).build()
        return JSON.decodeFromString(call(request))
    }

    private fun call(request: Request): String = client.newCall(request).execute().use { response ->
        val text = response.body.string()
        if (!response.isSuccessful) {
            val problem = runCatching { JSON.decodeFromString<Problem>(text) }.getOrNull()
            throw ApiError(response.code, problem?.detail ?: problem?.title ?: "HTTP ${response.code}")
        }
        text
    }

    private fun url(path: String) = baseUrl.trimEnd('/') + path

    private fun Request.Builder.bearer(token: String) = header("Authorization", "Bearer $token")

    companion object {
        private val MEDIA = "application/json".toMediaType()
        val JSON = Json { ignoreUnknownKeys = true }

        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .build()
    }
}
