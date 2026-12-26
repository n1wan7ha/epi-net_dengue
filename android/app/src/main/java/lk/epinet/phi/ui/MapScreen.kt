package lk.epinet.phi.ui

import android.graphics.RectF
import android.os.Bundle
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.graphics.toColorInt
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import lk.epinet.phi.PhiApp
import lk.epinet.phi.data.TaskRow
import lk.epinet.phi.map.MapDownload
import lk.epinet.phi.map.MapState
import lk.epinet.phi.map.MapStyle
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import org.maplibre.android.style.sources.GeoJsonSource

/** Sri Lanka, so the map cannot be dragged away from the downloaded area. */
private val ISLAND = LatLngBounds.from(9.95, 82.0, 5.8, 79.4)

@Composable
fun MapScreen(app: PhiApp, username: String, openTask: (String) -> Unit, close: () -> Unit) {
    BackHandler(onBack = close)
    val state by app.offlineMap.state.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = close) { Text("‹ Tasks") }
            Text("Offline map", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
        }
        when (val now = state) {
            is MapState.Ready -> TaskMap(app, username, now.info.attribution, openTask)
            else -> DownloadCard(app, now)
        }
    }
}

@Composable
private fun DownloadCard(app: PhiApp, state: MapState) {
    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Download the map once, use it with no network", style = MaterialTheme.typography.titleSmall)
                Text(
                    "Streets, buildings and town names for all of Sri Lanka (about 70 MB, " +
                        "from OpenStreetMap). Use Wi-Fi if you can. A broken download continues " +
                        "where it stopped.",
                )
                when (state) {
                    is MapState.Downloading -> {
                        val share = if (state.total > 0) state.done.toFloat() / state.total else 0f
                        LinearProgressIndicator(progress = { share }, modifier = Modifier.fillMaxWidth())
                        Text("${MapDownload.mb(state.done)} of ${MapDownload.mb(state.total)} MB")
                    }
                    is MapState.Failed -> {
                        Text(state.message, color = MaterialTheme.colorScheme.error)
                        Button(onClick = app::downloadMap) { Text("Try again") }
                    }
                    else -> Button(onClick = app::downloadMap) { Text("Download map") }
                }
            }
        }
    }
}

@Composable
private fun TaskMap(app: PhiApp, username: String, attribution: String, openTask: (String) -> Unit) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    // null until the database has answered, so the camera waits for the real list
    val tasks by remember(username) { app.database.tasks().watch(username) }
        .collectAsStateWithLifecycle(null)
    val outbox by remember(username) { app.database.outbox().watch(username) }
        .collectAsStateWithLifecycle(emptyList())
    val recorded = outbox.map { it.taskId }.toSet()
    var loaded by remember { mutableStateOf<Pair<MapLibreMap, Style>?>(null) }
    var placed by remember { mutableStateOf(false) }

    val mapView = remember {
        MapView(context).apply {
            onCreate(Bundle())
            getMapAsync { map ->
                map.setLatLngBoundsForCameraTarget(ISLAND)
                map.setMinZoomPreference(6.0)
                map.setMaxZoomPreference(18.0)
                map.uiSettings.isRotateGesturesEnabled = false
                map.uiSettings.isTiltGesturesEnabled = false
                val style = Style.Builder()
                    .fromJson(MapStyle.json(app.offlineMap.file.absolutePath, attribution))
                map.setStyle(style) { loaded = map to it }
                map.addOnMapClickListener { at ->
                    val p = map.projection.toScreenLocation(at)
                    val hit = map.queryRenderedFeatures(RectF(p.x - 30, p.y - 30, p.x + 30, p.y + 30), MapStyle.TASKS)
                    val id = hit.firstOrNull()?.getStringProperty("task") ?: return@addOnMapClickListener false
                    openTask(id)
                    true
                }
            }
        }
    }

    // The map view has its own life: start, pause and free it with the screen.
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> mapView.onStart()
                Lifecycle.Event.ON_RESUME -> mapView.onResume()
                Lifecycle.Event.ON_PAUSE -> mapView.onPause()
                Lifecycle.Event.ON_STOP -> mapView.onStop()
                else -> Unit
            }
        }
        lifecycle.addObserver(observer)
        onDispose {
            lifecycle.removeObserver(observer)
            mapView.onPause()
            mapView.onStop()
            mapView.onDestroy()
        }
    }

    // Draw the tasks, and on the first draw move the camera to them.
    LaunchedEffect(loaded, tasks, recorded) {
        val (map, style) = loaded ?: return@LaunchedEffect
        val list = tasks ?: return@LaunchedEffect
        style.getSourceAs<GeoJsonSource>(MapStyle.TASKS)?.setGeoJson(MapStyle.tasks(list, recorded))
        if (!placed) {
            placed = true
            map.moveCamera(cameraFor(list))
        }
    }

    Box(Modifier.fillMaxSize()) {
        AndroidView(factory = { mapView }, modifier = Modifier.fillMaxSize())
        Surface(
            Modifier.align(Alignment.BottomStart).navigationBarsPadding().padding(8.dp),
            shape = MaterialTheme.shapes.small,
            tonalElevation = 2.dp,
        ) {
            Column(Modifier.padding(8.dp)) {
                Legend("#c62828", "Urgent")
                Legend("#1565c0", "Routine")
                Legend("#2e7d32", "Recorded on this phone")
                Legend("#8a8a8a", "Done")
                Text("Tap a point to record", style = MaterialTheme.typography.labelSmall)
            }
        }
        // Buttons as well as pinching: one finger is enough to zoom (WCAG 2.5.1).
        Column(
            Modifier.align(Alignment.CenterEnd).padding(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            val map = loaded?.first
            FilledTonalButton(onClick = { map?.animateCamera(CameraUpdateFactory.zoomIn()) }) {
                Text("+", modifier = Modifier.semantics { contentDescription = "Zoom in" })
            }
            FilledTonalButton(onClick = { map?.animateCamera(CameraUpdateFactory.zoomOut()) }) {
                Text("−", modifier = Modifier.semantics { contentDescription = "Zoom out" })
            }
            FilledTonalButton(onClick = { map?.animateCamera(cameraFor(tasks.orEmpty())) }) {
                Text("My tasks")
            }
        }
        OutlinedButton(
            onClick = app.offlineMap::delete,
            modifier = Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(8.dp),
        ) { Text("Remove map") }
    }
}

@Composable
private fun Legend(colour: String, label: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("●", color = Color(colour.toColorInt()))
        Text(" $label", style = MaterialTheme.typography.labelSmall)
    }
}

private fun cameraFor(tasks: List<TaskRow>) = tasks.filter { it.lat != null && it.lng != null }
    .map { LatLng(it.lat!!, it.lng!!) }
    .let { points ->
        when (points.size) {
            0 -> CameraUpdateFactory.newLatLngBounds(ISLAND, 40)
            1 -> CameraUpdateFactory.newLatLngZoom(points[0], 15.0)
            else -> CameraUpdateFactory.newLatLngBounds(
                LatLngBounds.Builder().includes(points).build(),
                120,
            )
        }
    }
