package lk.epinet.phi.ui

import android.content.res.Resources
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.platform.LocalResources
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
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
import lk.epinet.phi.net.ApiError
import lk.epinet.phi.sync.SyncWorker

/** Picks the screen: sign-in, the task list, or one task's inspection form. */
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
            showMap -> MapScreen(app, signedIn.username, openTask = { openTask = it }) { showMap = false }
            else -> TasksScreen(app, signedIn.username, showMap = { showMap = true }) { openTask = it }
        }
    }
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

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).imePadding().padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(stringResource(R.string.app_name), style = MaterialTheme.typography.headlineMedium)
        LanguagePicker()
        ReviewNotice()
        Text(stringResource(R.string.sign_in_intro))
        OutlinedTextField(server, { server = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.server)) }, singleLine = true)
        OutlinedTextField(gateUser, { gateUser = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.gate_user)) }, singleLine = true)
        PasswordField(gatePassword, { gatePassword = it }, stringResource(R.string.gate_password))
        OutlinedTextField(username, { username = it.trim() }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.user_name)) }, singleLine = true)
        PasswordField(password, { password = it }, stringResource(R.string.password))
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        Button(
            enabled = !busy && username.isNotEmpty() && password.isNotEmpty(),
            modifier = Modifier.fillMaxWidth(),
            onClick = {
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
            },
        ) { Text(stringResource(if (busy) R.string.signing_in else R.string.sign_in)) }
    }
}

@Composable
private fun PasswordField(value: String, onChange: (String) -> Unit, label: String) {
    OutlinedTextField(
        value, onChange, Modifier.fillMaxWidth(),
        label = { Text(label) },
        singleLine = true,
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
    )
}

@Composable
private fun TasksScreen(app: PhiApp, username: String, showMap: () -> Unit, open: (String) -> Unit) {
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
    val refused = outbox.filter { it.state == OutboxRow.REFUSED }
    val recorded = outbox.map { it.taskId }.toSet()

    LazyColumn(
        Modifier.fillMaxSize().navigationBarsPadding(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(stringResource(R.string.my_tasks), style = MaterialTheme.typography.headlineSmall)
                    Text(username, style = MaterialTheme.typography.bodySmall)
                }
                AssistChip(onClick = {}, label = { Text(stringResource(if (online) R.string.online else R.string.offline)) })
            }
            ReviewNotice()
        }
        item {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(stringResource(R.string.waiting_to_send, waiting), fontWeight = FontWeight.Bold)
                    Text(stringResource(R.string.sent_and_refused, outbox.count { it.state == OutboxRow.SENT }, refused.size))
                    if (waiting > 0 && app.session.token() == null) {
                        Text(
                            stringResource(R.string.sign_in_ended_outbox),
                            color = MaterialTheme.colorScheme.error,
                        )
                    }
                    // Wraps to a second line when the words are long (Sinhala, Tamil).
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        OutlinedButton(onClick = { SyncWorker.request(app) }) { Text(stringResource(R.string.send_now)) }
                        OutlinedButton(onClick = refresh) { Text(stringResource(R.string.refresh)) }
                        Button(onClick = showMap) { Text(stringResource(R.string.map)) }
                    }
                }
            }
        }
        message?.let { item { Text(it, color = MaterialTheme.colorScheme.error) } }
        refused.forEach { row ->
            item(key = "refused-${row.uuid}") {
                Text(
                    stringResource(R.string.not_accepted, shortDate(row.inspectedAt, currentLocale()), row.reason.orEmpty()),
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
        if (tasks.isEmpty()) {
            item { Text(stringResource(R.string.no_tasks)) }
        }
        items(tasks, key = { it.id }) { task ->
            TaskCard(task, recordedHere = task.id in recorded) { open(task.id) }
        }
        item {
            HorizontalDivider()
            TextButton(onClick = {
                app.signOut()
            }) { Text(stringResource(if (waiting > 0) R.string.sign_out_unsent else R.string.sign_out)) }
            LanguagePicker()
        }
    }
}

@Composable
private fun TaskCard(task: TaskRow, recordedHere: Boolean, onClick: () -> Unit) {
    val urgent = task.priority != "ROUTINE"
    Card(
        Modifier.fillMaxWidth().clickable(onClick = onClick),
        colors = if (urgent) {
            CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)
        } else {
            CardDefaults.cardColors()
        },
    ) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            val locale = currentLocale()
            Text(
                stringResource(R.string.task_title, categoryName(task.category), task.mohName),
                fontWeight = FontWeight.Bold,
            )
            Text(stringResource(R.string.priority_due, priorityName(task.priority), shortDate(task.dueAt, locale)))
            Text(
                stringResource(
                    R.string.reports_and_status,
                    pluralStringResource(R.plurals.reports, task.reports, task.reports),
                    statusName(task.status),
                ),
            )
            when {
                recordedHere -> Text(stringResource(R.string.recorded_here), color = MaterialTheme.colorScheme.primary)
                task.inspectedAt != null -> Text(stringResource(R.string.inspected_at, shortDate(task.inspectedAt, locale)))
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

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).imePadding().padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(stringResource(R.string.record_inspection), style = MaterialTheme.typography.headlineSmall)
        task?.let {
            Text(
                stringResource(R.string.task_title, categoryName(it.category), it.mohName) + " · " +
                    pluralStringResource(R.plurals.reports, it.reports, it.reports),
            )
        }
        Text(stringResource(R.string.works_offline))
        NumberField(wet, { wet = it }, stringResource(R.string.wet_containers))
        NumberField(positive, { positive = it }, stringResource(R.string.larvae_containers))
        NumberField(larvicide, { larvicide = it }, stringResource(R.string.larvicide), decimal = true)
        OutlinedTextField(
            notes, { if (it.length <= 500) notes = it }, Modifier.fillMaxWidth(),
            label = { Text(stringResource(R.string.action_notes)) }, minLines = 3,
        )
        problem?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.error) }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = close) { Text(stringResource(R.string.cancel)) }
            Button(
                enabled = !saving && input != null && problem == null,
                onClick = {
                    saving = true
                    scope.launch {
                        app.save(taskId, input!!)
                        close()
                    }
                },
            ) { Text(stringResource(R.string.save)) }
        }
    }
}

@Composable
private fun NumberField(value: String, onChange: (String) -> Unit, label: String, decimal: Boolean = false) {
    OutlinedTextField(
        value, { onChange(it.trim()) }, Modifier.fillMaxWidth(),
        label = { Text(label) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(
            keyboardType = if (decimal) KeyboardType.Decimal else KeyboardType.Number,
        ),
    )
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

@Composable
private fun statusName(code: String): String = when (code) {
    "ASSIGNED" -> stringResource(R.string.status_assigned)
    "DONE" -> stringResource(R.string.status_done)
    else -> code.lowercase()
}
