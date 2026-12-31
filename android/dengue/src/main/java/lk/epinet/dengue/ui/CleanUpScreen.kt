package lk.epinet.dengue.ui

import android.content.Intent
import android.provider.Settings
import android.text.format.DateFormat
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringArrayResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import java.time.DayOfWeek
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.time.format.TextStyle
import java.util.Locale
import lk.epinet.dengue.HereAllowed
import lk.epinet.dengue.LevelWidget
import lk.epinet.dengue.Mine
import lk.epinet.dengue.R
import lk.epinet.dengue.today

@Composable
fun CleanUpScreen(mine: Mine, allowed: Boolean, where: HereAllowed, switchedOn: Boolean, language: String, allow: () -> Unit, allowHere: () -> Unit, change: ((Mine) -> Mine) -> Unit) {
    val c = LocalColours.current
    val today = today()
    val items = stringArrayResource(R.array.items).toList()
    val cleared = mine.clearedNow(today)
    var setting by remember { mutableStateOf(false) }
    var explaining by remember { mutableStateOf(false) }

    Column(Modifier.verticalScroll(rememberScrollState())) {
        Column(Modifier.fillMaxWidth().background(c.sky).padding(16.dp, 14.dp, 16.dp, 4.dp)) {
            Text(stringResource(R.string.clean_title), Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineMedium)
        }
        Garden(items, cleared) { item -> change { it.flip(item, today) } }
        // The button goes to its own line when the words need the room.
        FlowRow(
            Modifier.fillMaxWidth().background(c.soil).padding(16.dp, 12.dp),
            horizontalArrangement = Arrangement.SpaceBetween, itemVerticalAlignment = Alignment.CenterVertically,
        ) {
            val next = items.indices.firstOrNull { it !in cleared }
            Text(
                when {
                    cleared.isEmpty() -> stringResource(R.string.tap_start)
                    next == null -> stringResource(R.string.tap_all)
                    else -> stringResource(R.string.tap_some, "${cleared.size}", items[next])
                },
                Modifier.semantics { liveRegion = LiveRegionMode.Polite }, color = Color.White, style = MaterialTheme.typography.titleMedium,
            )
            if (cleared.isNotEmpty()) TextButton({ change { it.copy(cleared = emptySet()) } }) { Text(stringResource(R.string.again), color = Color.White) }
        }

        Column(Modifier.padding(16.dp, 20.dp), Arrangement.spacedBy(16.dp)) {
            Heading(stringResource(R.string.remind_title))
            if (!allowed && (mine.weekly || mine.levelUp || mine.rain || mine.here)) {
                Column(Modifier.fillMaxWidth().border(2.dp, c.sun, Round).padding(14.dp), Arrangement.spacedBy(8.dp)) {
                    Text(stringResource(R.string.blocked))
                    MainButton(stringResource(R.string.allow), onClick = allow)
                }
            }
            val locale = Locale.forLanguageTag(language)
            val clock = clock(language)
            val dayName = DayOfWeek.of(mine.day).getDisplayName(TextStyle.FULL_STANDALONE, locale)
            Setting(stringResource(R.string.remind_weekly, dayName, LocalTime.of(mine.hour, mine.minute).format(clock)), null, mine.weekly) { on -> change { it.copy(weekly = on) } }
            if (mine.weekly) PlainButton(stringResource(R.string.remind_change)) { setting = true }
            Setting(stringResource(R.string.up_title), stringResource(R.string.up_help), mine.levelUp) { on -> change { it.copy(levelUp = on) } }
            Setting(stringResource(R.string.here_title), stringResource(R.string.here_help), mine.here) { on ->
                // Turning it off also forgets the district.
                if (on) explaining = true else change { it.copy(here = false, area = null, areaNew = false, areaTold = emptyMap()) }
            }
            if (mine.here && !switchedOn) {
                val context = LocalContext.current
                Column(Modifier.fillMaxWidth().border(2.dp, c.sun, Round).padding(14.dp), Arrangement.spacedBy(8.dp)) {
                    Text(stringResource(R.string.here_off))
                    MainButton(stringResource(R.string.here_switch)) {
                        runCatching { context.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)) }
                    }
                }
            } else if (mine.here && where != HereAllowed.ALWAYS) {
                Column(Modifier.fillMaxWidth().border(2.dp, c.sun, Round).padding(14.dp), Arrangement.spacedBy(8.dp)) {
                    Text(stringResource(if (where == HereAllowed.OPEN) R.string.here_open else R.string.here_blocked))
                    MainButton(stringResource(R.string.here_always), onClick = allowHere)
                }
            }
            Setting(stringResource(R.string.rain_title), stringResource(R.string.rain_help), mine.rain) { on -> change { it.copy(rain = on) } }
            Text(stringResource(R.string.clean_intro))
            val context = LocalContext.current
            // Looked up again each time the app comes back to the front, so the button goes once the widget is placed.
            var offer by remember { mutableStateOf(false) }
            LifecycleResumeEffect(Unit) {
                offer = LevelWidget.canAdd(context)
                onPauseOrDispose { }
            }
            if (offer) PlainButton(stringResource(R.string.widget_add)) { LevelWidget.add(context) }
        }
    }
    if (explaining) {
        // Said before Android asks, so the person knows why and what happens to it.
        AlertDialog(
            onDismissRequest = { explaining = false },
            title = { Text(stringResource(R.string.here_title)) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState()), Arrangement.spacedBy(12.dp)) {
                    Text(stringResource(R.string.here_why))
                    Text(stringResource(R.string.here_private))
                    if (where != HereAllowed.ALWAYS) Text(stringResource(R.string.here_choose))
                }
            },
            confirmButton = { TextButton({ explaining = false; allowHere() }) { Text(stringResource(R.string.here_go)) } },
            dismissButton = { TextButton({ explaining = false }) { Text(stringResource(R.string.cancel)) } },
        )
    }
    if (setting) {
        WhenDialog(mine, language, { setting = false }) { day, hour ->
            setting = false
            change { it.copy(day = day, hour = hour, minute = 0) }
        }
    }
}

@Composable
private fun Setting(title: String, help: String?, on: Boolean, set: (Boolean) -> Unit) {
    val c = LocalColours.current
    Row(
        Modifier.fillMaxWidth().toggleable(on, role = Role.Switch, onValueChange = set).padding(vertical = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(14.dp), verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            if (help != null) Soft(help)
        }
        Switch(on, null, colors = SwitchDefaults.colors(checkedTrackColor = c.leaf, checkedThumbColor = Color.White))
    }
}

@Composable
private fun clock(language: String): DateTimeFormatter = DateTimeFormatter.ofPattern(
    if (DateFormat.is24HourFormat(LocalContext.current)) "H:mm" else "h:mm a", Locale.forLanguageTag(language),
)

/** Whole hours from a list: a weekly reminder needs no minutes, and so no keyboard. */
@Composable
private fun WhenDialog(mine: Mine, language: String, close: () -> Unit, save: (Int, Int) -> Unit) {
    var day by remember { mutableIntStateOf(mine.day) }
    var hour by remember { mutableIntStateOf(mine.hour) }
    val clock = clock(language)
    val name = { h: Int -> LocalTime.of(h, 0).format(clock) }
    val locale = Locale.forLanguageTag(language)
    AlertDialog(
        onDismissRequest = close,
        title = { Text(stringResource(R.string.remind_title)) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), Arrangement.spacedBy(14.dp)) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    DayOfWeek.entries.forEach { d ->
                        FilterChip(d.value == day, { day = d.value }, { Text(d.getDisplayName(TextStyle.SHORT_STANDALONE, locale)) })
                    }
                }
                Choice(stringResource(R.string.remind_change), name(hour), (5..22).map { h -> name(h) to { hour = h } })
            }
        },
        confirmButton = { TextButton({ save(day, hour) }) { Text(stringResource(R.string.save)) } },
        dismissButton = { TextButton(close) { Text(stringResource(R.string.cancel)) } },
    )
}
