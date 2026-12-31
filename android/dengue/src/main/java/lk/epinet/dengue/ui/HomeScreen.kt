package lk.epinet.dengue.ui

import android.content.Context
import android.content.Intent
import androidx.core.net.toUri
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringArrayResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import java.text.NumberFormat
import java.time.Instant
import java.time.LocalDate
import java.util.Locale
import kotlin.math.roundToInt
import lk.epinet.dengue.Advisories
import lk.epinet.dengue.COLOMBO
import lk.epinet.dengue.District
import lk.epinet.dengue.Mine
import lk.epinet.dengue.Place
import lk.epinet.dengue.R
import lk.epinet.dengue.Site
import lk.epinet.dengue.Week
import lk.epinet.dengue.oftenTooLow
import lk.epinet.dengue.shortDate
import lk.epinet.dengue.today
import lk.epinet.dengue.warningName

const val WEB = "https://epi-net-dengue.vercel.app"

fun openWeb(context: Context, address: String) {
    runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, address.toUri())) }
}

@Composable
fun HomeScreen(
    mine: Mine,
    site: Site,
    alerts: Advisories?,
    offline: Boolean,
    language: String,
    picker: @Composable () -> Unit,
    change: ((Mine) -> Mine) -> Unit,
) {
    val c = LocalColours.current
    val context = LocalContext.current
    val today = today()
    val district = site.district(mine.district.orEmpty()) ?: site.districts.first()
    val name = district.name.of(language)
    val week = district.now(today)
    val open = district.open(today)
    val levels = stringArrayResource(R.array.levels)
    val thisWeek = stringResource(R.string.in_this_week)
    val sentence = when {
        open.isEmpty() -> stringResource(R.string.ended)
        week?.level == null -> stringResource(R.string.say_none, name, thisWeek)
        else -> stringArrayResource(R.array.say)[week.level!!].format(name, thisWeek)
    }
    val number = remember(language) { NumberFormat.getIntegerInstance(Locale.forLanguageTag(language)) }
    fun n(value: Double) = number.format(value.roundToInt())
    val months = stringArrayResource(R.array.months)
    fun day(date: String) = shortDate(date, language, months)
    fun days(w: Week) = "${day(w.start)} – ${day(w.end)}"

    Column(Modifier.verticalScroll(rememberScrollState())) {
        Column(Modifier.background(c.sky).padding(16.dp, 12.dp, 16.dp, 20.dp), Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Image(painterResource(R.drawable.ic_logo), null, Modifier.size(38.dp).clip(Round))
                Text(stringResource(R.string.app_name), Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
            }
            picker()
            val review = stringResource(R.string.review)
            if (review.isNotEmpty()) Text(review, style = MaterialTheme.typography.bodySmall)

            val active = alerts?.active(Instant.now()).orEmpty()
            if (active.isNotEmpty()) {
                Column(
                    Modifier.fillMaxWidth().background(c.panel, Round).border(2.dp, c.sun, Round)
                        .clickable { openWeb(context, "$WEB/$language/weather/") }.padding(14.dp, 10.dp),
                ) {
                    Text("${stringResource(R.string.weather)}: ${active.joinToString { warningName(context, it.kind) }}", fontWeight = FontWeight.SemiBold)
                    Soft("${stringResource(R.string.what_to_do)} · epi-net-dengue.vercel.app")
                }
            }

            Choice(
                stringResource(R.string.my_district), name,
                sorted(site.districts, language).map { (code, label) -> label to { change { it.copy(district = code) } } },
            )
            Text(sentence, Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineMedium)
            if (week?.level != null) {
                Gauge(levels, week.level!!)
                Text(stringResource(R.string.likely, n(week.cases[3]), n(week.cases[1]), n(week.cases[5])))
                Text(stringResource(if (week.level!! > 0) R.string.why_high else R.string.why_low))
            }
            val here = site.district(mine.area.orEmpty()).takeIf { mine.here && mine.area != mine.district }
            if (here != null) {
                val level = here.now(today)?.level
                val (back, ink) = levelColours(level)
                Row(
                    Modifier.fillMaxWidth().background(c.panel, Round).border(1.5.dp, c.line, Round).padding(14.dp, 10.dp),
                    Arrangement.spacedBy(10.dp), Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Soft(stringResource(R.string.here_now))
                        Text(here.name.of(language), style = MaterialTheme.typography.titleMedium)
                    }
                    Text(
                        level?.let { levels[it] } ?: stringResource(R.string.no_forecast),
                        Modifier.background(back, RoundedCornerShape(8.dp)).padding(10.dp, 4.dp),
                        color = ink, style = MaterialTheme.typography.labelLarge,
                    )
                }
            }
            if (offline) Soft(stringResource(R.string.saved_copy))
        }

        Column(Modifier.padding(16.dp, 22.dp), Arrangement.spacedBy(14.dp)) {
            val later = open.filter { it != week }
            if (later.isNotEmpty()) {
                Heading(stringResource(R.string.ahead, name))
                Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                    later.forEach { w ->
                        val (back, ink) = levelColours(w.level)
                        Row(
                            Modifier.fillMaxWidth().background(back, RoundedCornerShape(8.dp)).padding(12.dp, 9.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(days(w), color = ink)
                            Text(w.level?.let { levels[it] } ?: stringResource(R.string.no_forecast), color = ink, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
                if (later.any(::oftenTooLow)) Soft(stringResource(R.string.too_low))
            }

            val high = (week?.level ?: 0) > 1
            Heading(if (high) stringResource(R.string.todo_high, name) else stringResource(R.string.todo_low))
            val help = stringArrayResource(R.array.todo_help)
            stringArrayResource(R.array.todo).forEachIndexed { i, title ->
                Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                    Picture(Art.todo[i], Modifier.size(48.dp))
                    Column {
                        Text(title, style = MaterialTheme.typography.titleMedium)
                        Text(help[i], style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }

            Places(mine, site, language, levels, today, change)

            val tip = stringResource(R.string.share_tip)
            val numbers = week?.let {
                stringResource(R.string.share_numbers, days(it), n(it.cases[3]), n(it.cases[1]), n(it.cases[5]), day(site.made))
            }
            PlainButton(stringResource(R.string.share)) {
                val text = listOfNotNull("$sentence.", numbers, tip, "$WEB/$language/").joinToString("\n")
                val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
                context.startActivity(Intent.createChooser(send, null))
            }
            PlainButton(stringResource(R.string.more_data)) { openWeb(context, "$WEB/$language/data/") }
            Soft(stringResource(R.string.not_safe))
            Soft(stringResource(R.string.made, day(site.made)))
        }
    }
}

/** The four levels in a row, with this one marked. */
@Composable
private fun Gauge(levels: Array<String>, level: Int) {
    val ink = LocalColours.current.ink
    // The sentence above already says the level, so a screen reader gets it once.
    Row(Modifier.clearAndSetSemantics { }, Arrangement.spacedBy(5.dp)) {
        levels.forEachIndexed { i, name ->
            val on = i == level
            Column(Modifier.weight(1f)) {
                Box(
                    Modifier.fillMaxWidth().height(14.dp)
                        .then(if (on) Modifier.border(2.5.dp, ink, RoundedCornerShape(4.dp)) else Modifier.alpha(0.4f))
                        .background(levelColours(i).first, RoundedCornerShape(4.dp)),
                )
                Text(name, Modifier.padding(top = 4.dp), style = MaterialTheme.typography.labelSmall, fontWeight = if (on) FontWeight.Bold else null)
            }
        }
    }
}

@Composable
private fun Places(mine: Mine, site: Site, language: String, levels: Array<String>, today: LocalDate, change: ((Mine) -> Mine) -> Unit) {
    var adding by remember { mutableStateOf(false) }
    val kinds = stringArrayResource(R.array.kinds)
    val c = LocalColours.current
    Heading(stringResource(R.string.places))
    if (mine.places.isEmpty()) Text(stringResource(R.string.places_empty))
    mine.places.forEach { place ->
        val district = site.district(place.code) ?: return@forEach
        val level = district.now(today)?.level
        val name = district.name.of(language)
        val (back, ink) = levelColours(level)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Column(Modifier.weight(1f)) {
                Text(name, style = MaterialTheme.typography.titleMedium)
                Soft(kinds.getOrElse(place.kind) { "" })
            }
            Text(
                level?.let { levels[it] } ?: stringResource(R.string.no_forecast),
                Modifier.background(back, RoundedCornerShape(8.dp)).padding(10.dp, 4.dp),
                color = ink, style = MaterialTheme.typography.labelLarge,
            )
            val label = stringResource(R.string.remove_one, name)
            TextButton({ change { it.copy(places = it.places - place) } }, Modifier.semantics { contentDescription = label }) {
                Text(stringResource(R.string.remove))
            }
        }
        HorizontalDivider(color = c.line)
    }
    PlainButton(stringResource(R.string.add_place)) { adding = true }
    Soft(stringResource(R.string.on_phone))
    if (adding) {
        AddPlace(site, language, kinds, { adding = false }) { place ->
            adding = false
            change { if (place in it.places) it else it.copy(places = it.places + place) }
        }
    }
}

@Composable
private fun AddPlace(site: Site, language: String, kinds: Array<String>, close: () -> Unit, add: (Place) -> Unit) {
    var kind by remember { mutableIntStateOf(0) }
    var code by remember { mutableStateOf<String?>(null) }
    val names = remember(language) { sorted(site.districts, language) }
    AlertDialog(
        onDismissRequest = close,
        title = { Text(stringResource(R.string.add_place)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    kinds.forEachIndexed { i, name -> FilterChip(i == kind, { kind = i }, { Text(name) }) }
                }
                Choice(
                    stringResource(R.string.places), names.firstOrNull { it.first == code }?.second ?: stringResource(R.string.choose),
                    names.map { (c, label) -> label to { code = c } },
                )
            }
        },
        confirmButton = { TextButton({ code?.let { add(Place(kind, it)) } }, enabled = code != null) { Text(stringResource(R.string.save)) } },
        dismissButton = { TextButton(close) { Text(stringResource(R.string.cancel)) } },
    )
}
