package lk.epinet.phi

import android.app.Application
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import java.io.File
import java.time.OffsetDateTime
import java.time.temporal.ChronoUnit
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import lk.epinet.phi.data.Account
import lk.epinet.phi.data.OutboxRow
import lk.epinet.phi.data.PhiDatabase
import lk.epinet.phi.data.Session
import lk.epinet.phi.data.TaskRow
import lk.epinet.phi.data.Vault
import lk.epinet.phi.map.MapDownload
import lk.epinet.phi.map.MapState
import lk.epinet.phi.net.Api
import lk.epinet.phi.net.ApiError
import lk.epinet.phi.sync.SyncWorker
import lk.epinet.phi.sync.Syncer
import org.maplibre.android.MapLibre

/** The values a PHI types for one inspection. */
data class InspectionInput(
    val wetContainers: Int,
    val positiveContainers: Int,
    val larvicideG: Double,
    val notes: String?,
)

/** Made once when the app starts; the screens and the background sender share it. */
class PhiApp : Application() {
    val vault by lazy { Vault(this) }
    val database by lazy { PhiDatabase.open(this, vault) }
    val session by lazy { Session(this, vault) }
    val offlineMap by lazy { MapDownload(File(filesDir, "basemap")) }

    /** Work that should outlive one screen, such as the map download. */
    private val background = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val onlineNow = MutableStateFlow(false)
    val online: StateFlow<Boolean> = onlineNow

    override fun onCreate() {
        super.onCreate()
        MapLibre.getInstance(this)
        watchNetwork()
        if (session.account.value != null) SyncWorker.request(this)
    }

    /** A sender for the signed-in PHI, or null when nobody is signed in. */
    fun syncer(): Syncer? {
        val account = session.account.value ?: return null
        return Syncer(
            outbox = database.outbox(),
            api = Api(account.serverUrl),
            username = account.username,
            token = session::token,
            tokenRejected = session::tokenRejected,
        )
    }

    suspend fun signIn(
        server: String,
        gateUser: String,
        gatePassword: String,
        username: String,
        password: String,
    ) = withContext(Dispatchers.IO) {
        val reply = Api(server).signIn(gateUser, gatePassword, username, password)
        if (reply.role != "phi") throw ApiError(403, "This app is for PHI accounts only.")
        session.signedIn(Account(server, username), gateUser, reply.token, reply.expiresIn)
        SyncWorker.request(this@PhiApp) // records saved before the token ran out go now
        refreshTasks()
    }

    /** Download the task list and keep a copy for offline use. Throws when offline. */
    suspend fun refreshTasks() = withContext(Dispatchers.IO) {
        val account = session.account.value ?: return@withContext
        val token = session.token() ?: throw ApiError(401, "Sign in again to refresh tasks.")
        val tasks = try {
            Api(account.serverUrl).tasks(token)
        } catch (e: ApiError) {
            if (e.status == 401) session.tokenRejected()
            throw e
        }
        database.tasks().replace(
            account.username,
            tasks.map {
                TaskRow(
                    id = it.id, username = account.username, priority = it.priority,
                    dueAt = it.dueAt, status = it.status, category = it.category,
                    mohName = it.mohName, reports = it.reports, lat = it.lat, lng = it.lng,
                    inspectedAt = it.inspectedAt,
                )
            },
        )
    }

    /** Save an inspection on the phone first (works offline), then ask for it to be sent. */
    suspend fun save(taskId: String, input: InspectionInput) {
        val account = session.account.value ?: return
        database.outbox().add(
            OutboxRow(
                uuid = UUID.randomUUID().toString(),
                username = account.username,
                taskId = taskId,
                inspectedAt = OffsetDateTime.now().truncatedTo(ChronoUnit.SECONDS).toString(),
                larvicideG = input.larvicideG,
                wetContainers = input.wetContainers,
                positiveContainers = input.positiveContainers,
                notes = input.notes?.trim()?.ifEmpty { null },
                savedAtMillis = System.currentTimeMillis(),
            ),
        )
        SyncWorker.request(this)
    }

    /** Start (or continue) the offline map download. An ended sign-in shows as a message. */
    fun downloadMap() {
        val account = session.account.value ?: return
        if (offlineMap.state.value is MapState.Downloading) return
        background.launch { offlineMap.download(account.serverUrl, session.token().orEmpty()) }
    }

    fun signOut() = session.signOut()

    private fun watchNetwork() {
        val manager = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val request = NetworkRequest.Builder()
            .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .build()
        val live = mutableSetOf<Network>()
        manager.registerNetworkCallback(
            request,
            object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) {
                    synchronized(live) { live += network; onlineNow.value = true }
                }

                override fun onLost(network: Network) {
                    synchronized(live) { live -= network; onlineNow.value = live.isNotEmpty() }
                }
            },
        )
    }
}
