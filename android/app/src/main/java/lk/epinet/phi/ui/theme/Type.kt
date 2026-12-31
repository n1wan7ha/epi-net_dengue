package lk.epinet.phi.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import lk.epinet.phi.R

/** The public app's font. It has Latin and Sinhala letters, but no Tamil. */
@OptIn(ExperimentalTextApi::class)
private val Yaldevi = FontFamily(
    listOf(400, 500, 600, 700).map {
        Font(R.font.yaldevi, FontWeight(it), variationSettings = FontVariation.Settings(FontVariation.weight(it)))
    },
)

private fun text(font: FontFamily, size: Int, line: Int, weight: Int = 400) =
    TextStyle(fontFamily = font, fontSize = size.sp, lineHeight = line.sp, fontWeight = FontWeight(weight))

/** Tamil uses the phone's own font: as a stand-in for missing letters it would lose its bold. */
fun letters(language: String): Typography {
    val font = if (language == "ta") FontFamily.Default else Yaldevi
    return Typography(
        headlineMedium = text(font, 27, 33, 700),
        headlineSmall = text(font, 23, 29, 700),
        titleLarge = text(font, 20, 26, 700),
        titleMedium = text(font, 17, 23, 600),
        titleSmall = text(font, 16, 22, 600),
        bodyLarge = text(font, 17, 25),
        bodyMedium = text(font, 16, 23),
        bodySmall = text(font, 14, 20),
        labelLarge = text(font, 16, 22, 600),
        labelMedium = text(font, 14, 19, 600),
        labelSmall = text(font, 13, 17, 500),
    )
}
