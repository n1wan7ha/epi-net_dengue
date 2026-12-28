package lk.epinet.dengue

import android.content.Context
import android.content.res.Configuration
import androidx.core.content.edit
import java.util.Locale

/**
 * English, Sinhala or Tamil. Until someone picks one, the phone's language decides. Android 12
 * and older have no language setting per app, so the choice is kept here and applied to every
 * screen, message and widget.
 */
object Language {
    /** Each language in its own script, so people can always find theirs. */
    val NAMES = listOf("en" to "English", "si" to "සිංහල", "ta" to "தமிழ்")
    private const val KEY = "language"

    private fun prefs(context: Context) = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    fun choose(context: Context, code: String) = prefs(context).edit { putString(KEY, code) }

    fun wrap(base: Context): Context {
        val code = prefs(base).getString(KEY, null) ?: return base
        val config = Configuration(base.resources.configuration)
        config.setLocale(Locale.forLanguageTag(code))
        return base.createConfigurationContext(config)
    }

    /** The language now in use, as one of the three codes. */
    fun code(context: Context): String =
        context.resources.configuration.locales[0].language.takeIf { it == "si" || it == "ta" } ?: "en"
}
