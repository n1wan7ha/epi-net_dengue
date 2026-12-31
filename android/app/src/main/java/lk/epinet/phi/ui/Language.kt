package lk.epinet.phi.ui

import android.app.Activity
import android.content.Context
import android.content.res.Configuration
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.edit
import java.util.Locale
import lk.epinet.phi.R

/**
 * The app's language: English, Sinhala or Tamil. Until the PHI picks one, the phone's
 * language decides (Android picks values-si or values-ta). Android 12 and older have no
 * per-app language setting, so the choice is kept here and applied to each screen.
 */
object Language {
    val CODES = listOf("en", "si", "ta")
    private const val PREFS = "settings"
    private const val KEY = "language"

    fun chosen(context: Context): String? =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, null)

    fun choose(context: Context, code: String) {
        require(code in CODES)
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit { putString(KEY, code) }
    }

    /** The context a screen should use: the chosen language, or the phone's. */
    fun wrap(base: Context): Context {
        val code = chosen(base) ?: return base
        val config = Configuration(base.resources.configuration)
        config.setLocale(Locale.forLanguageTag(code))
        return base.createConfigurationContext(config)
    }
}

/** The language now shown on screen. */
@Composable
fun currentLocale(): Locale = LocalConfiguration.current.locales[0]

/** Three buttons, each language named in its own script, like the public site. */
@Composable
fun LanguagePicker(modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val now = currentLocale().language
    val names = mapOf(
        "en" to stringResource(R.string.language_en),
        "si" to stringResource(R.string.language_si),
        "ta" to stringResource(R.string.language_ta),
    )
    FlowRow(modifier, horizontalArrangement = Arrangement.spacedBy(2.dp), itemVerticalAlignment = Alignment.CenterVertically) {
        Text(stringResource(R.string.language) + ":", style = MaterialTheme.typography.labelMedium)
        Language.CODES.forEach { code ->
            val selected = code == now
            TextButton(
                onClick = {
                    if (!selected) {
                        Language.choose(context, code)
                        (context as? Activity)?.recreate()
                    }
                },
                modifier = Modifier.semantics {
                    role = Role.RadioButton
                    this.selected = selected
                },
            ) {
                Text(names.getValue(code), fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal)
            }
        }
    }
}

/** The shown language still waits for a check by a speaker. */
@Composable
fun reviewNeeded(): Boolean = stringResource(R.string.review_notice).isNotEmpty()

/** "Please check this translation" under titles, only in Sinhala and Tamil. */
@Composable
fun ReviewNotice() {
    val text = stringResource(R.string.review_notice)
    if (text.isNotEmpty()) Text(text, style = MaterialTheme.typography.bodySmall)
}
