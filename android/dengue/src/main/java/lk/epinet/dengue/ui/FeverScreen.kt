package lk.epinet.dengue.ui

import android.content.Intent
import android.net.Uri
import androidx.core.net.toUri
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringArrayResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import lk.epinet.dengue.Hospital
import lk.epinet.dengue.R

/** Everything here is inside the app, so it works without internet. */
@Composable
fun FeverScreen(hospitals: List<Hospital>, districtName: String?, language: String) {
    val c = LocalColours.current
    val context = LocalContext.current
    var all by remember(districtName) { mutableStateOf(false) }

    Column(Modifier.verticalScroll(rememberScrollState())) {
        CompositionLocalProvider(LocalContentColor provides Color.White) {
            Column(Modifier.fillMaxWidth().background(c.red).padding(16.dp, 16.dp, 16.dp, 20.dp), Arrangement.spacedBy(12.dp)) {
                Text(stringResource(R.string.danger_title), Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineMedium)
                Bullets(stringArrayResource(R.array.danger).toList())
                Text(stringResource(R.string.danger_note), fontWeight = FontWeight.SemiBold)
                Button(
                    // Opens the dialler with the number filled in; the person presses call.
                    { runCatching { context.startActivity(Intent(Intent.ACTION_DIAL, "tel:1990".toUri())) } },
                    Modifier.fillMaxWidth().heightIn(min = 56.dp), shape = Round,
                    colors = ButtonDefaults.buttonColors(containerColor = Color.White, contentColor = c.red),
                ) { Text(stringResource(R.string.call), style = MaterialTheme.typography.titleLarge) }
                Text(stringResource(R.string.call_help))
            }
        }
        Column(Modifier.padding(16.dp, 20.dp), Arrangement.spacedBy(12.dp)) {
            Heading(stringResource(R.string.care_title))
            Bullets(stringArrayResource(R.array.care).toList())
            Soft(stringResource(R.string.fever_review))
            if (districtName != null) {
                Heading(stringResource(R.string.hospitals_in, districtName))
                (if (all) hospitals else hospitals.take(5)).forEach { h ->
                    val own = when (language) { "si" -> h.si; "ta" -> h.ta; else -> "" }
                    Column(
                        Modifier.fillMaxWidth().heightIn(min = 48.dp).clickable {
                            val at = "${h.lat},${h.lon}"
                            runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, "geo:$at?q=$at(${Uri.encode(h.name)})".toUri())) }
                        }.padding(vertical = 6.dp),
                        verticalArrangement = Arrangement.Center,
                    ) {
                        Text(own.ifEmpty { h.name }, style = MaterialTheme.typography.titleMedium)
                        if (own.isNotEmpty()) Soft(h.name)
                    }
                    HorizontalDivider(color = c.line)
                }
                if (!all && hospitals.size > 5) PlainButton(stringResource(R.string.show_all, hospitals.size)) { all = true }
                Soft("${stringResource(R.string.hospitals_note)} ${stringResource(R.string.hospitals_saved)}")
            }
            Soft(stringResource(R.string.fever_note))
            Soft(stringResource(R.string.sources))
        }
    }
}
