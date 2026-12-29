package lk.epinet.dengue.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import lk.epinet.dengue.R

/** The website's colours (web/src/app/globals.css). */
class Colours(
    val page: Color,
    val panel: Color,
    val ink: Color,
    val soft: Color,
    val line: Color,
    val sky: Color,
    val leaf: Color,
    val tint: Color,
    val feverTab: Color,
) {
    val soil = Color(0xFFA8432A)
    val sun = Color(0xFFF7B733)
    val red = Color(0xFF7D2015)
    val water = Color(0xFF2B8FC0)
}

private val Light = Colours(
    page = Color(0xFFFFFDF7), panel = Color.White, ink = Color(0xFF16302B), soft = Color(0xFF4A5F59),
    line = Color(0xFFD8D8C8), sky = Color(0xFFA9DCD8), leaf = Color(0xFF1F5B43), tint = Color(0xFFD5ECDF),
    feverTab = Color(0xFF8A2619),
)
private val Dark = Colours(
    page = Color(0xFF10211D), panel = Color(0xFF18302A), ink = Color(0xFFF3EFE2), soft = Color(0xFFB9C8C1),
    line = Color(0xFF35504A), sky = Color(0xFF123F41), leaf = Color(0xFF2A6F53), tint = Color(0xFF24493D),
    feverTab = Color(0xFFF0A08C),
)

val LocalColours = staticCompositionLocalOf { Light }

/** Back and letter colour of a level. No forecast is grey. */
@Composable
fun levelColours(level: Int?): Pair<Color, Color> = when (level) {
    0 -> Color(0xFFF7E3AD) to Color(0xFF16302B)
    1 -> Color(0xFFF2B33D) to Color(0xFF16302B)
    2 -> Color(0xFFB9501C) to Color.White
    3 -> Color(0xFF7D2015) to Color.White
    else -> LocalColours.current.line to LocalColours.current.ink
}

/** Yaldevi has Latin and Sinhala letters, but no Tamil. */
@OptIn(ExperimentalTextApi::class)
private val Yaldevi = FontFamily(
    listOf(400, 500, 600, 700).map {
        Font(R.font.yaldevi, FontWeight(it), variationSettings = FontVariation.Settings(FontVariation.weight(it)))
    },
)

private fun text(font: FontFamily, size: Int, line: Int, weight: Int = 400) =
    TextStyle(fontFamily = font, fontSize = size.sp, lineHeight = line.sp, fontWeight = FontWeight(weight))

private fun letters(font: FontFamily) = Typography(
    headlineMedium = text(font, 27, 33, 700),
    headlineSmall = text(font, 21, 27, 700),
    titleLarge = text(font, 21, 27, 700),
    titleMedium = text(font, 17, 23, 600),
    bodyLarge = text(font, 17, 25),
    bodyMedium = text(font, 16, 23),
    bodySmall = text(font, 14, 20),
    labelLarge = text(font, 16, 22, 600),
    labelMedium = text(font, 14, 19, 600),
    labelSmall = text(font, 13, 17, 500),
)

@Composable
fun DengueTheme(language: String, content: @Composable () -> Unit) {
    val dark = isSystemInDarkTheme()
    val c = if (dark) Dark else Light
    // Tamil in the phone's own font: as a stand-in for missing letters it would lose its bold.
    val letters = remember(language) { letters(if (language == "ta") FontFamily.Default else Yaldevi) }
    val scheme = (if (dark) darkColorScheme() else lightColorScheme()).copy(
        primary = if (dark) Color(0xFF8FD3B4) else c.leaf,
        onPrimary = if (dark) c.page else Color.White,
        primaryContainer = c.tint, onPrimaryContainer = c.ink,
        secondaryContainer = c.tint, onSecondaryContainer = c.ink,
        tertiaryContainer = c.tint, onTertiaryContainer = c.ink,
        background = c.page, onBackground = c.ink,
        surface = c.page, onSurface = c.ink, onSurfaceVariant = c.soft,
        surfaceContainer = c.panel, surfaceContainerHigh = c.panel, surfaceContainerHighest = c.tint,
        surfaceContainerLow = c.panel, surfaceVariant = c.tint,
        outline = c.soft, outlineVariant = c.line,
    )
    CompositionLocalProvider(LocalColours provides c) {
        MaterialTheme(colorScheme = scheme, typography = letters, content = content)
    }
}
