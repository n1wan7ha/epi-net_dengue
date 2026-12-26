package lk.epinet.phi.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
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
import kotlinx.coroutines.launch
import lk.epinet.phi.InspectionInput
import lk.epinet.phi.PhiApp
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

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).imePadding().padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("EPI-NET PHI", style = MaterialTheme.typography.headlineMedium)
        Text("Sign in with a mock PHI account, for example phi.colombo.1a.")
        OutlinedTextField(server, { server = it }, Modifier.fillMaxWidth(), label = { Text("Server") }, singleLine = true)
        OutlinedTextField(gateUser, { gateUser = it }, Modifier.fillMaxWidth(), label = { Text("Demo gate user") }, singleLine = true)
        PasswordField(gatePassword, { gatePassword = it }, "Demo gate password")
        OutlinedTextField(username, { username = it.trim() }, Modifier.fillMaxWidth(), label = { Text("PHI user name") }, singleLine = true)
        PasswordField(password, { password = it }, "Password")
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
                        explain(e)
                    }
                    busy = false
                }
            },
        ) { Text(if (busy) "Signing in…" else "Sign in") }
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

    val refresh: () -> Unit = {
        scope.launch {
            message = try {
                app.refreshTasks()
                null
            } catch (e: IOException) {
                explain(e) + " Showing the copy saved on this phone."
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
                    Text("My tasks", style = MaterialTheme.typography.headlineSmall)
                    Text(username, style = MaterialTheme.typography.bodySmall)
                }
                AssistChip(onClick = {}, label = { Text(if (online) "Online" else "Offline") })
            }
        }
        item {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Waiting to send: $waiting", fontWeight = FontWeight.Bold)
                    Text("Sent: ${outbox.count { it.state == OutboxRow.SENT }}   Not accepted: ${refused.size}")
                    if (waiting > 0 && app.session.token() == null) {
                        Text(
                            "Your sign-in has ended. Sign out and in again to send them; they are kept safely.",
                            color = MaterialTheme.colorScheme.error,
                        )
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { SyncWorker.request(app) }) { Text("Send now") }
                        OutlinedButton(onClick = refresh) { Text("Refresh") }
                        Button(onClick = showMap) { Text("Map") }
                    }
                }
            }
        }
        message?.let { item { Text(it, color = MaterialTheme.colorScheme.error) } }
        refused.forEach { row ->
            item(key = "refused-${row.uuid}") {
                Text(
                    "Not accepted (${shortDate(row.inspectedAt)}): ${row.reason}",
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
        if (tasks.isEmpty()) {
            item { Text("No tasks yet. An MOH officer gives tasks from the dashboard.") }
        }
        items(tasks, key = { it.id }) { task ->
            TaskCard(task, recordedHere = task.id in recorded) { open(task.id) }
        }
        item {
            HorizontalDivider()
            TextButton(onClick = {
                app.signOut()
            }) { Text(if (waiting > 0) "Sign out (unsent records stay on this phone)" else "Sign out") }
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
            Text(
                "${task.category.lowercase().replaceFirstChar { it.uppercase() }} · ${task.mohName}",
                fontWeight = FontWeight.Bold,
            )
            Text("Priority: ${task.priority.replace('_', ' ').lowercase()} · due ${shortDate(task.dueAt)}")
            Text("${task.reports} report(s) · ${task.status.lowercase()}")
            when {
                recordedHere -> Text("Inspection recorded on this phone", color = MaterialTheme.colorScheme.primary)
                task.inspectedAt != null -> Text("Inspected ${shortDate(task.inspectedAt)}")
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
        input == null -> "Use whole numbers for containers and a number for larvicide."
        input.positiveContainers > input.wetContainers -> "Positive containers cannot be more than wet containers."
        input.wetContainers > 10_000 || input.larvicideG > 10_000 -> "That number is too large."
        else -> null
    }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).imePadding().padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Record inspection", style = MaterialTheme.typography.headlineSmall)
        task?.let { Text("${it.category.lowercase()} · ${it.mohName} · ${it.reports} report(s)") }
        Text("Works without a network: it is saved on the phone and sent when a network is back.")
        NumberField(wet, { wet = it }, "Wet containers")
        NumberField(positive, { positive = it }, "Containers with larvae")
        NumberField(larvicide, { larvicide = it }, "Larvicide used (Bti, grams)", decimal = true)
        OutlinedTextField(
            notes, { if (it.length <= 500) notes = it }, Modifier.fillMaxWidth(),
            label = { Text("Action notes (optional)") }, minLines = 3,
        )
        problem?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = close) { Text("Cancel") }
            Spacer(Modifier.width(4.dp))
            Button(
                enabled = !saving && input != null && problem == null,
                onClick = {
                    saving = true
                    scope.launch {
                        app.save(taskId, input!!)
                        close()
                    }
                },
            ) { Text("Save") }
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

private val SHORT = DateTimeFormatter.ofPattern("d MMM HH:mm")

/** "27 Dec 15:30" in the phone's time zone; the raw text if it cannot be read. */
fun shortDate(iso: String): String = runCatching {
    OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault()).format(SHORT)
}.getOrElse {
    runCatching { Instant.parse(iso).atZone(ZoneId.systemDefault()).format(SHORT) }.getOrDefault(iso)
}

private fun explain(e: IOException): String = when (e) {
    is ApiError -> e.message ?: "The server said no (HTTP ${e.status})."
    else -> "Cannot reach the server. Check the network and that the demo API is running."
}
