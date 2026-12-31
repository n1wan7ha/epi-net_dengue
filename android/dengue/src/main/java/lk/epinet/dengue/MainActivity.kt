package lk.epinet.dengue

import android.Manifest
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import lk.epinet.dengue.ui.Choice
import lk.epinet.dengue.ui.CleanUpScreen
import lk.epinet.dengue.ui.DengueTheme
import lk.epinet.dengue.ui.FeverScreen
import lk.epinet.dengue.ui.HomeScreen
import lk.epinet.dengue.ui.LocalColours
import lk.epinet.dengue.ui.MainButton
import lk.epinet.dengue.ui.Round
import lk.epinet.dengue.ui.Soft
import lk.epinet.dengue.ui.sorted

class MainActivity : ComponentActivity() {
    private val store by lazy { Store.of(this) }
    private var tab by mutableIntStateOf(0)
    private var allowed by mutableStateOf(true)
    private var loading by mutableStateOf(false)

    private val ask = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        allowed = Messages.allowed(this)
        // Android stops asking after two refusals; its settings page is then the only way.
        if (!granted && !shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS) && asked) settings()
        asked = true
    }
    private var asked = false

    private var where by mutableStateOf(HereAllowed.NONE)
    private var switchedOn by mutableStateOf(true)
    private val askHere = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val before = where
        here()
        when {
            granted -> {
                change { it.copy(here = true) }
                // Android wants this as a second, separate question; it opens the settings page.
                if (where == HereAllowed.OPEN) askAlways.launch(Here.BACKGROUND)
                else if (Build.VERSION.SDK_INT >= 33 && !allowed) ask.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            // Android stops asking after two refusals; its settings page is then the only way.
            before == where && !shouldShowRequestPermissionRationale(Manifest.permission.ACCESS_COARSE_LOCATION) && askedHere -> appSettings()
        }
        askedHere = true
    }
    private var askedHere = false
    private val askAlways = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        here()
        if (Build.VERSION.SDK_INT >= 33 && !allowed) ask.launch(Manifest.permission.POST_NOTIFICATIONS)
    }

    /** Look at the permission again and start or stop listening. */
    private fun here() {
        where = Here.allowed(this)
        switchedOn = Here.switchedOn(this)
        Here.schedule(this)
    }

    private fun allowHere() = when (Here.allowed(this)) {
        HereAllowed.NONE -> askHere.launch(Manifest.permission.ACCESS_COARSE_LOCATION)
        HereAllowed.OPEN -> {
            change { it.copy(here = true) }
            askAlways.launch(Here.BACKGROUND)
        }
        HereAllowed.ALWAYS -> change { it.copy(here = true) }
    }

    private fun appSettings() = startActivity(
        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.fromParts("package", packageName, null)),
    )

    override fun attachBaseContext(newBase: Context) = super.attachBaseContext(Language.wrap(newBase))

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        tab = savedInstanceState?.getInt(TAB) ?: intent.getIntExtra(TAB, 0)
        enableEdgeToEdge()
        Messages.channels(this)
        CheckWorker.schedule(this)
        Reminder.schedule(this)
        setContent { DengueTheme(Language.code(this)) { Surface(Modifier.fillMaxSize()) { App() } } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        tab = intent.getIntExtra(TAB, tab)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putInt(TAB, tab)
    }

    override fun onStart() {
        super.onStart()
        allowed = Messages.allowed(this)
        here()
        load()
    }

    private fun load() {
        loading = true
        lifecycleScope.launch {
            store.refresh()
            // The person is looking at the levels now, so no message about them is needed later.
            if (tab == 0) store.site.value?.let { site -> store.change { looked(it, site, today()) } }
            loading = false
        }
    }

    private fun allow() {
        if (Build.VERSION.SDK_INT >= 33 && !allowed) ask.launch(Manifest.permission.POST_NOTIFICATIONS) else settings()
    }

    private fun settings() = startActivity(
        Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName),
    )

    private fun change(edit: (Mine) -> Mine) {
        val before = store.mine.value
        store.change(edit)
        val now = store.mine.value
        if (listOf(before.weekly, before.day, before.hour, before.minute) != listOf(now.weekly, now.day, now.hour, now.minute)) Reminder.schedule(this)
        if (before.here != now.here) Here.schedule(this)
    }

    @Composable
    private fun App() {
        val mine by store.mine.collectAsStateWithLifecycle()
        val site by store.site.collectAsStateWithLifecycle()
        val alerts by store.alerts.collectAsStateWithLifecycle()
        val offline by store.offline.collectAsStateWithLifecycle()
        val language = Language.code(this)
        val c = LocalColours.current
        val data = site
        val district = mine.district
        // Fever advice must open even before a district is chosen or a forecast has loaded.
        val first = tab == 0 && (district == null || data == null)

        // White clock and icons on the red fever screen, also in light mode.
        val dark = isSystemInDarkTheme()
        SideEffect { WindowCompat.getInsetsController(window, window.decorView).isAppearanceLightStatusBars = !dark && tab != 2 }
        BackHandler(tab != 0) { tab = 0 }
        Column(Modifier.background(if (tab == 2) c.red else c.sky)) {
            Box(
                Modifier.weight(1f).windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Top + WindowInsetsSides.Horizontal))
                    .fillMaxWidth().background(if (first) c.sky else c.page),
            ) {
                when {
                    first -> First(data, language)
                    tab == 0 -> HomeScreen(mine, data!!, alerts, offline, language, { Languages() }, ::change)
                    tab == 1 -> CleanUpScreen(mine, allowed, where, switchedOn, language, ::allow, ::allowHere, ::change)
                    else -> FeverScreen(
                        district?.let(store.hospitals::of).orEmpty(),
                        district?.let { data?.district(it)?.name?.of(language) },
                        language,
                    )
                }
            }
            Tabs()
        }
    }

    /** The first opening: language, district, start. */
    @Composable
    private fun First(site: Site?, language: String) {
        var picked by remember { mutableStateOf<String?>(null) }
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp), Arrangement.spacedBy(18.dp)) {
            Image(painterResource(R.drawable.ic_logo), null, Modifier.padding(top = 20.dp).size(84.dp).clip(Round))
            Languages()
            if (site == null) {
                if (loading) {
                    Text(stringResource(R.string.loading), style = MaterialTheme.typography.titleLarge)
                    CircularProgressIndicator()
                } else {
                    Text(stringResource(R.string.no_data), style = MaterialTheme.typography.titleLarge)
                    MainButton(stringResource(R.string.try_again)) { load() }
                }
                return@Column
            }
            Text(stringResource(R.string.first_question), style = MaterialTheme.typography.headlineMedium)
            val names = sorted(site.districts, language)
            Choice(
                stringResource(R.string.my_district),
                names.firstOrNull { it.first == picked }?.second ?: stringResource(R.string.choose),
                names.map { (code, name) -> name to { picked = code } },
            )
            MainButton(stringResource(R.string.start), enabled = picked != null) {
                change { it.copy(district = picked) }
                if (Build.VERSION.SDK_INT >= 33 && !allowed) ask.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            Soft(stringResource(R.string.on_phone))
            Soft(stringResource(R.string.not_safe))
        }
    }

    @Composable
    private fun Languages() {
        val now = Language.code(this)
        // Moved left by the button's own padding, so the first name lines up with the rest.
        Row(Modifier.offset(x = (-12).dp)) {
            Language.NAMES.forEach { (code, name) ->
                TextButton(
                    {
                        if (code != now) {
                            Language.choose(this@MainActivity, code)
                            Messages.channels(this@MainActivity)
                            LevelWidget.refresh(this@MainActivity)
                            recreate()
                        }
                    },
                    Modifier.semantics {
                        role = Role.RadioButton
                        selected = code == now
                    },
                ) {
                    Text(
                        name,
                        color = LocalColours.current.ink,
                        fontWeight = if (code == now) FontWeight.Bold else FontWeight.Normal,
                        textDecoration = if (code == now) TextDecoration.Underline else null,
                    )
                }
            }
        }
    }

    @Composable
    private fun Tabs() {
        val c = LocalColours.current
        val tabs = listOf(R.string.tab_home to R.drawable.tab_home, R.string.tab_clean to R.drawable.tab_clean, R.string.tab_fever to R.drawable.tab_fever)
        NavigationBar(containerColor = c.panel) {
            tabs.forEachIndexed { i, (name, icon) ->
                val ink = if (i == 2) c.feverTab else c.ink
                NavigationBarItem(
                    selected = tab == i,
                    onClick = { tab = i },
                    icon = { Icon(painterResource(icon), null, Modifier.size(24.dp)) },
                    label = { Text(stringResource(name)) },
                    colors = NavigationBarItemDefaults.colors(
                        selectedIconColor = ink, selectedTextColor = ink, unselectedIconColor = ink, unselectedTextColor = ink, indicatorColor = c.tint,
                    ),
                )
            }
        }
    }

    companion object {
        const val TAB = "tab"
    }
}
