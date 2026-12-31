package lk.epinet.phi.ui

import android.content.res.Resources
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalResources
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.io.IOException
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.launch
import lk.epinet.phi.InspectionInput
import lk.epinet.phi.PhiApp
import lk.epinet.phi.R
import lk.epinet.phi.data.OutboxRow
import lk.epinet.phi.data.TaskRow
import lk.epinet.phi.map.MapStyle
import lk.epinet.phi.net.ApiError
import lk.epinet.phi.sync.SyncWorker
import lk.epinet.phi.ui.theme.LocalPhiColours

/** Picks the screen: sign-in, the tasks or the map (a bar at the bottom), or one inspection form. */
@Composable
fun PhiRoot(app: PhiApp) {
    val account by app.session.account.collectAsStateWithLifecycle()
    var openTask by rememberSaveable { mutableStateOf<String?>(null) }
    var showMap by rememberSaveable { mutableStateOf(false) }
    Watermarked {
        val signedIn = account
        when {
            signedIn == null -> SignInScreen(app)
            openTask != null -> InspectionScreen(app, signedIn.username, openTask!!) { openTask = null }
            else -> Column {
                Box(Modifier.weight(1f)) {
                    if (showMap) {
                        MapScreen(app, signedIn.username, openTask = { openTask = it }) { showMap = false }
                    } else {
                        TasksScreen(app, signedIn.username) { openTask = it }
                    }
                }
                Tabs(showMap) { showMap = it }
            }
        }
    }
}

@Composable
private fun Tabs(map: Boolean, show: (Boolean) -> Unit) = NavigationBar(containerColor = MaterialTheme.colorScheme.surfaceContainer) {
    NavigationBarItem(!map, { show(false) }, { Icon(painterResource(R.drawable.do_tasks), null) }, label = { Text(stringResource(R.string.tasks)) })
    NavigationBarItem(map, { show(true) }, { Icon(painterResource(R.drawable.do_map), null) }, label = { Text(stringResource(R.string.map)) })
}

@Composable
private fun SignInScreen(app: PhiApp) {
    val scope = rememberCoroutineScope()
    var server by rememberSaveable { mutableStateOf(app.session.lastServer) }
    var gateUser by rememberSaveable { mutableStateOf(app.session.lastGateUser) }
    var gatePassword by remember { mutableStateOf("") }
    var username by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val resources = LocalResources.current

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).imePadding().navigationBarsPadding()) {
        Row(
            Modifier.fillMaxWidth().background(LocalPhiColours.current.header).padding(20.dp, 24.dp),
            Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
        ) {
            Image(painterResource(R.drawable.ic_logo), null, Modifier.size(64.dp).clip(MaterialTheme.shapes.medium))
            Text(
                stringResource(R.string.app_name), Modifier.semantics { heading() },
                color = Color.White, style = MaterialTheme.typography.headlineMedium,
            )
        }
        Column(Modifier.padding(16.dp), Arrangement.spacedBy(14.dp)) {
            LanguagePicker()
            ReviewNotice()
            Text(stringResource(R.string.sign_in_intro))
            Panel {
                Field(server, { server = it }, stringResource(R.string.server), KeyboardType.Uri)
                Field(gateUser, { gateUser = it }, stringResource(R.string.gate_user))
                PasswordField(gatePassword, { gatePassword = it }, stringResource(R.string.gate_password))
            }
            Panel {
                Field(username, { username = it.trim() }, stringResource(R.string.user_name))
                PasswordField(password, { password = it }, stringResource(R.string.password))
            }
            error?.let { Problem(it) }
            MainButton(
                stringResource(if (busy) R.string.signing_in else R.string.sign_in), Modifier.fillMaxWidth(),
                enabled = !busy && username.isNotEmpty() && password.isNotEmpty(),
            ) {
                busy = true
                error = null
                scope.launch {
                    error = try {
                        app.signIn(server.trim(), gateUser.trim(), gatePassword, username, password)
                        null
                    } catch (e: IOException) {
                        explain(resources, e, signingIn = true)
                    }
                    busy = false
                }
            }
        }
    }
}

@Composable
private fun Field(value: String, onChange: (String) -> Unit, label: String, keyboard: KeyboardType = KeyboardType.Text) = OutlinedTextField(
    value, onChange, Modifier.fillMaxWidth(), label = { Text(label) }, singleLine = true, shape = MaterialTheme.shapes.small,
    keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = keyboard, imeAction = ImeAction.Next),
)

@Composable
private fun PasswordField(value: String, onChange: (String) -> Unit, label: String) {
    OutlinedTextField(
        value, onChange, Modifier.fillMaxWidth(),
        label = { Text(label) },
        singleLine = true,
        shape = MaterialTheme.shapes.small,
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
    )
}

/** Something went wrong: read out by a screen reader as soon as it appears. */
@Composable
private fun Problem(text: String) = Text(
    text,
    Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite }
        .background(MaterialTheme.colorScheme.errorContainer, MaterialTheme.shapes.small).padding(12.dp),
    color = MaterialTheme.colorScheme.onErrorContainer,
)

@Composable
private fun TasksScreen(app: PhiApp, username: String, open: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    val tasks by remember(username) { app.database.tasks().watch(username) }
        .collectAsStateWithLifecycle(emptyList())
    val outbox by remember(username) { app.database.outbox().watch(username) }
        .collectAsStateWithLifecycle(emptyList())
    val online by app.online.collectAsStateWithLifecycle()
    var message by remember { mutableStateOf<String?>(null) }
    val resources = LocalResources.current

    val refresh: () -> Unit = {
        scope.launch {
            message = try {
                app.refreshTasks()
                null
            } catch (e: IOException) {
                resources.getString(R.string.showing_saved, explain(resources, e, signingIn = false))
            }
        }
    }
    LaunchedEffect(username) { refresh() }

    val waiting = outbox.count { it.state == OutboxRow.PENDING }
    val review = reviewNeeded()
    val refused = outbox.filter { it.state == OutboxRow.REFUSED }
    val recorded = outbox.map { it.taskId }.toSet()
    val (finished, toDo) = tasks.partition { MapStyle.stateOf(it, it.id in recorded) in setOf("recorded", "done") }

    Column(Modifier.fillMaxSize()) {
        Header(stringResource(R.string.my_tasks), username) {
            Tag(
                stringResource(if (online) R.string.online else R.string.offline),
                dot = if (online) Color(0xFF7FD98A) else Color(0xFFFFC560), ink = Color.White, back = Color(0x33FFFFFF),
            )
        }
        LazyColumn(
            Modifier.fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (review) item { ReviewNotice() }
            item {
                Panel {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Stat(waiting, stringResource(R.string.stat_waiting), Modifier.weight(1f), strong = waiting > 0)
                        Stat(outbox.count { it.state == OutboxRow.SENT }, stringResource(R.string.stat_sent), Modifier.weight(1f))
                        Stat(refused.size, stringResource(R.string.stat_refused), Modifier.weight(1f), strong = refused.isNotEmpty())
                    }
                    if (waiting > 0 && app.session.token() == null) Problem(stringResource(R.string.sign_in_ended_outbox))
                    // Wraps to a second line when the words are long (Sinhala, Tamil).
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        PlainButton(stringResource(R.string.send_now), R.drawable.do_send) { SyncWorker.request(app) }
                        PlainButton(stringResource(R.string.refresh), R.drawable.do_refresh, onClick = refresh)
                    }
                }
            }
            message?.let { item { Problem(it) } }
            refused.forEach { row ->
                item(key = "refused-${row.uuid}") {
                    Problem(stringResource(R.string.not_accepted, shortDate(row.inspectedAt, currentLocale()), row.reason.orEmpty()))
                }
            }
            if (tasks.isEmpty()) item { Text(stringResource(R.string.no_tasks), Modifier.padding(vertical = 12.dp)) }
            for ((title, list) in listOf(R.string.to_do to toDo, R.string.finished to finished)) {
                if (list.isEmpty()) continue
                item(key = title) {
                    Text(
                        stringResource(title, list.size), Modifier.padding(top = 10.dp).semantics { heading() },
                        style = MaterialTheme.typography.titleLarge,
                    )
                }
                items(list, key = { it.id }) { task -> TaskCard(task, recordedHere = task.id in recorded) { open(task.id) } }
            }
            item {
                Column(Modifier.padding(top = 12.dp), Arrangement.spacedBy(8.dp)) {
                    HorizontalDivider()
                    LanguagePicker()
                    PlainButton(stringResource(if (waiting > 0) R.string.sign_out_unsent else R.string.sign_out)) { app.signOut() }
                }
            }
        }
    }
}

/** A number with its name under it; amber when the PHI should look at it. */
@Composable
private fun Stat(number: Int, label: String, modifier: Modifier, strong: Boolean = false) {
    val c = MaterialTheme.colorScheme
    val ink = if (strong) c.onTertiaryContainer else c.onSurface
    Column(
        modifier.background(if (strong) c.tertiaryContainer else c.surfaceVariant, MaterialTheme.shapes.small)
            .padding(10.dp, 8.dp).semantics(mergeDescendants = true) { },
    ) {
        Text("$number", color = ink, style = MaterialTheme.typography.headlineSmall)
        Text(label, color = ink, style = MaterialTheme.typography.labelSmall)
    }
}

/** The colour of a task, the same as its point on the map. */
@Composable
private fun stateColour(state: String): Color = with(LocalPhiColours.current) {
    when (state) {
        "recorded" -> recorded
        "done" -> done
        "urgent" -> urgent
        else -> routine
    }
}

@Composable
private fun TaskCard(task: TaskRow, recordedHere: Boolean, onClick: () -> Unit) {
    val state = MapStyle.stateOf(task, recordedHere)
    val colour = stateColour(state)
    val locale = currentLocale()
    val finished = state == "recorded" || state == "done"
    val c = MaterialTheme.colorScheme
    Card(
        onClick, Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = c.surfaceContainer), border = CardDefaults.outlinedCardBorder(),
    ) {
        Row(
            // The strip on the left repeats the colour of the point on the map.
            Modifier.drawBehind { drawRect(colour, size = Size(6.dp.toPx(), size.height)) }.padding(18.dp, 14.dp, 14.dp, 14.dp),
            Arrangement.spacedBy(14.dp),
        ) {
            Box(Modifier.size(44.dp).background(c.surfaceVariant, MaterialTheme.shapes.small), Alignment.Center) {
                Icon(painterResource(categoryIcon(task.category)), null, tint = c.onSurface)
            }
            Column(Modifier.weight(1f), Arrangement.spacedBy(5.dp)) {
                Text(categoryName(task.category), style = MaterialTheme.typography.titleMedium)
                Text(
                    stringResource(R.string.task_title, task.mohName, pluralStringResource(R.plurals.reports, task.reports, task.reports)),
                    color = c.onSurfaceVariant, style = MaterialTheme.typography.bodySmall,
                )
                if (finished) {
                    Text(
                        when {
                            recordedHere -> stringResource(R.string.recorded_here)
                            task.inspectedAt != null -> stringResource(R.string.inspected_at, shortDate(task.inspectedAt, locale))
                            else -> stringResource(R.string.status_done)
                        },
                        color = colour, style = MaterialTheme.typography.labelMedium,
                    )
                } else {
                    val late = isPast(task.dueAt)
                    Text(priorityName(task.priority).replaceFirstChar { it.uppercase(locale) }, color = colour, style = MaterialTheme.typography.labelMedium)
                    Text(
                        stringResource(if (late) R.string.overdue else R.string.due, shortDate(task.dueAt, locale)),
                        color = if (late) LocalPhiColours.current.urgent else c.onSurface,
                        style = if (late) MaterialTheme.typography.labelMedium else MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }
    }
}

@Composable
private fun InspectionScreen(app: PhiApp, username: String, taskId: String, close: () -> Unit) {
    BackHandler(onBack = close)
    val scope = rememberCoroutineScope()
    val tasks by remember(username) { app.database.tasks().watch(username) }
        .collectAsStateWithLifecycle(emptyList())
    val task = tasks.firstOrNull { it.id == taskId }
    var wet by rememberSaveable { mutableStateOf("") }
    var positive by rememberSaveable { mutableStateOf("") }
    var larvicide by rememberSaveable { mutableStateOf("0") }
    var notes by rememberSaveable { mutableStateOf("") }
    var saving by remember { mutableStateOf(false) }

    val input = readInput(wet, positive, larvicide, notes)
    val problem = when {
        wet.isEmpty() || positive.isEmpty() -> null
        input == null -> R.string.error_numbers
        input.positiveContainers > input.wetContainers -> R.string.error_positive
        input.wetContainers > 10_000 || input.larvicideG > 10_000 -> R.string.error_too_large
        else -> null
    }

    Column(Modifier.fillMaxSize().imePadding()) {
        Header(
            stringResource(R.string.record_inspection),
            task?.let { stringResource(R.string.task_title, categoryName(it.category), it.mohName) },
            back = stringResource(R.string.cancel) to close,
        )
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), Arrangement.spacedBy(14.dp)) {
            Text(stringResource(R.string.works_offline), color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
            Panel {
                Counter(wet, { wet = it }, stringResource(R.string.wet_containers))
                Counter(positive, { positive = it }, stringResource(R.string.larvae_containers))
                problem?.let { Problem(stringResource(it)) }
            }
            Panel {
                NumberField(larvicide, { larvicide = it }, stringResource(R.string.larvicide), Modifier.fillMaxWidth(), decimal = true)
                OutlinedTextField(
                    notes, { if (it.length <= 500) notes = it }, Modifier.fillMaxWidth(),
                    label = { Text(stringResource(R.string.action_notes)) }, minLines = 3, shape = MaterialTheme.shapes.small,
                )
            }
        }
        // Always in reach of the thumb, also with a long form or the keyboard open.
        Surface(color = MaterialTheme.colorScheme.surfaceContainer) {
            Row(Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp, 10.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
                TextButton(close, Modifier.heightIn(min = 52.dp)) { Text(stringResource(R.string.cancel)) }
                MainButton(stringResource(R.string.save), Modifier.weight(1f), enabled = !saving && input != null && problem == null) {
                    saving = true
                    scope.launch {
                        app.save(taskId, input!!)
                        close()
                    }
                }
            }
        }
    }
}

/** A number with large minus and plus buttons, to count containers with one thumb. */
@Composable
private fun Counter(value: String, onChange: (String) -> Unit, label: String) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(label, style = MaterialTheme.typography.titleSmall)
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            Step("−", stringResource(R.string.one_less, label), enabled = (value.toIntOrNull() ?: 0) > 0) { onChange(step(value, -1)) }
            NumberField(value, onChange, null, Modifier.weight(1f).semantics { contentDescription = label })
            Step("+", stringResource(R.string.one_more, label)) { onChange(step(value, 1)) }
        }
    }
}

@Composable
private fun Step(sign: String, label: String, enabled: Boolean = true, onClick: () -> Unit) =
    FilledTonalButton(onClick, Modifier.size(56.dp), enabled, MaterialTheme.shapes.medium, contentPadding = PaddingValues(0.dp)) {
        Text(sign, Modifier.semantics { contentDescription = label }, style = MaterialTheme.typography.headlineSmall)
    }

/** One more or one less. An empty box starts from 0; never below 0. */
fun step(value: String, by: Int): String = ((value.toIntOrNull() ?: 0) + by).coerceIn(0, 10_000).toString()

@Composable
private fun NumberField(value: String, onChange: (String) -> Unit, label: String?, modifier: Modifier, decimal: Boolean = false) {
    OutlinedTextField(
        value, { onChange(it.trim()) }, modifier,
        label = label?.let { { Text(it) } },
        singleLine = true,
        shape = MaterialTheme.shapes.small,
        textStyle = if (label == null) MaterialTheme.typography.titleLarge.copy(textAlign = TextAlign.Center) else MaterialTheme.typography.bodyLarge,
        keyboardOptions = KeyboardOptions(
            keyboardType = if (decimal) KeyboardType.Decimal else KeyboardType.Number,
        ),
    )
}

/** The due time has passed. An unreadable time never counts as late. */
fun isPast(iso: String, now: Instant = Instant.now()): Boolean =
    runCatching { OffsetDateTime.parse(iso).toInstant() < now }.getOrDefault(false)

private fun categoryIcon(code: String): Int = when (code.lowercase()) {
    "container" -> R.drawable.is_container
    "tyre" -> R.drawable.is_tyre
    "drain" -> R.drawable.is_drain
    "construction" -> R.drawable.is_construction
    else -> R.drawable.is_other
}

/** The form's text turned into numbers, or null while something is not a number. */
fun readInput(wet: String, positive: String, larvicide: String, notes: String): InspectionInput? {
    val w = wet.toIntOrNull()?.takeIf { it >= 0 } ?: return null
    val p = positive.toIntOrNull()?.takeIf { it >= 0 } ?: return null
    val g = (larvicide.ifEmpty { "0" }).toDoubleOrNull()?.takeIf { it >= 0 && it.isFinite() } ?: return null
    return InspectionInput(w, p, g, notes)
}

/** "27 Dec 15:30" in the phone's time zone and the shown language; the raw text if unreadable. */
fun shortDate(iso: String, locale: Locale = Locale.getDefault()): String {
    val format = DateTimeFormatter.ofPattern("d MMM HH:mm", locale)
    return runCatching {
        OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault()).format(format)
    }.getOrElse {
        runCatching { Instant.parse(iso).atZone(ZoneId.systemDefault()).format(format) }.getOrDefault(iso)
    }
}

/** The message for a failed request, in the shown language. The server's English detail is not shown. */
private fun explain(resources: Resources, e: IOException, signingIn: Boolean): String = when {
    e !is ApiError -> resources.getString(R.string.error_unreachable)
    e.status == 429 -> resources.getString(R.string.error_too_many)
    signingIn && e.status == 401 -> resources.getString(R.string.error_wrong_login)
    signingIn && e.status == 403 -> resources.getString(R.string.error_not_phi)
    e.status == 401 || e.status == 403 -> resources.getString(R.string.error_sign_in_again)
    else -> resources.getString(R.string.error_http, e.status)
}

@Composable
private fun categoryName(code: String): String = when (code.lowercase()) {
    "container" -> stringResource(R.string.category_container)
    "tyre" -> stringResource(R.string.category_tyre)
    "drain" -> stringResource(R.string.category_drain)
    "construction" -> stringResource(R.string.category_construction)
    "other" -> stringResource(R.string.category_other)
    else -> code
}

@Composable
private fun priorityName(code: String): String = when (code) {
    "ROUTINE" -> stringResource(R.string.priority_routine)
    "HIGH" -> stringResource(R.string.priority_high)
    "HIGH_NEAR_SCHOOL" -> stringResource(R.string.priority_high_near_school)
    else -> code.lowercase()
}
