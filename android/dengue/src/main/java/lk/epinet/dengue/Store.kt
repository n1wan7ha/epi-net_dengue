package lk.epinet.dengue

import android.annotation.SuppressLint
import android.content.Context
import androidx.core.content.edit
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

fun today(): LocalDate = LocalDate.now(COLOMBO)

/** The person's choices and the newest downloaded files, all kept on this phone. */
class Store private constructor(private val context: Context) {
    private val prefs = context.getSharedPreferences("mine", Context.MODE_PRIVATE)
    private val siteFile = File(context.filesDir, "latest.json")
    private val alertFile = File(context.filesDir, "alerts.json")
    private val loading = Mutex()

    private val mineFlow = MutableStateFlow(
        prefs.getString("mine", null)?.let { runCatching { json.decodeFromString<Mine>(it) }.getOrNull() } ?: Mine(),
    )
    private val siteFlow = MutableStateFlow(saved(siteFile, ::readSite))
    private val alertFlow = MutableStateFlow(saved(alertFile, ::readAdvisories))
    private val offlineFlow = MutableStateFlow(false)

    val mine: StateFlow<Mine> = mineFlow.asStateFlow()
    val site: StateFlow<Site?> = siteFlow.asStateFlow()
    val alerts: StateFlow<Advisories?> = alertFlow.asStateFlow()

    /** The last download failed, so the screen shows the saved copy. */
    val offline: StateFlow<Boolean> = offlineFlow.asStateFlow()

    val hospitals: Hospitals by lazy {
        json.decodeFromString(context.assets.open("hospitals.json").use { it.reader().readText() })
    }

    val borders: Borders by lazy {
        Borders.read(context.assets.open("districts.geojson").use { it.reader().readText() })
    }

    @Synchronized
    fun change(edit: (Mine) -> Mine) {
        mineFlow.value = edit(mineFlow.value)
        prefs.edit { putString("mine", json.encodeToString(Mine.serializer(), mineFlow.value)) }
        LevelWidget.refresh(context)
    }

    /** Download both files. The saved copies stay in use when a download fails. */
    suspend fun refresh(): Boolean = loading.withLock {
        withContext(Dispatchers.IO) {
            val site = runCatching { download("latest.json", siteFile, ::readSite) }
            site.getOrNull()?.let { siteFlow.value = it }
            runCatching { download("alerts.json", alertFile, ::readAdvisories) }.getOrNull()?.let { alertFlow.value = it }
            offlineFlow.value = site.isFailure
            LevelWidget.refresh(context)
            site.isSuccess
        }
    }

    private fun <T> saved(file: File, read: (String) -> T): T? =
        runCatching { read(file.readText()) }.getOrNull()

    /** Check the file before it replaces the saved one, so a broken download changes nothing. */
    private fun <T> download(name: String, file: File, read: (String) -> T): T {
        val connection = URL(BASE + name).openConnection() as HttpURLConnection
        try {
            connection.connectTimeout = 15_000
            connection.readTimeout = 20_000
            if (connection.responseCode != 200) throw IOException("HTTP ${connection.responseCode}")
            val text = connection.inputStream.use { it.reader().readText() }
            val value = read(text)
            val fresh = File(file.path + ".new")
            fresh.writeText(text)
            if (!fresh.renameTo(file)) throw IOException("could not save $name")
            return value
        } finally {
            connection.disconnect()
        }
    }

    companion object {
        private const val BASE = "https://raw.githubusercontent.com/n1wan7ha/epi-net_dengue/live-forecasts/site/"

        // Holds the application context, which lives as long as the app, so nothing leaks.
        @SuppressLint("StaticFieldLeak")
        @Volatile
        private var only: Store? = null

        fun of(context: Context): Store = only ?: synchronized(this) {
            only ?: Store(context.applicationContext).also { only = it }
        }
    }
}
