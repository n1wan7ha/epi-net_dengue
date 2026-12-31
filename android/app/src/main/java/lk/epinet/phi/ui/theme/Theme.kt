package lk.epinet.phi.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

// The same family as the public app, but teal and white: a work tool, read outdoors.
private val Light = lightColorScheme(
    primary = Color(0xFF17605C), onPrimary = Color.White,
    primaryContainer = Color(0xFFCDE8E4), onPrimaryContainer = Color(0xFF0B2E2C),
    secondary = Color(0xFF17605C), onSecondary = Color.White,
    secondaryContainer = Color(0xFFCDE8E4), onSecondaryContainer = Color(0xFF0B2E2C),
    tertiary = Color(0xFF8A5A00), onTertiary = Color.White,
    tertiaryContainer = Color(0xFFFFE2A8), onTertiaryContainer = Color(0xFF2B1C00),
    error = Color(0xFFB3261E), onError = Color.White,
    errorContainer = Color(0xFFFBDDD8), onErrorContainer = Color(0xFF5C120C),
    background = Color(0xFFF3F7F5), onBackground = Color(0xFF122624),
    surface = Color(0xFFF3F7F5), onSurface = Color(0xFF122624), onSurfaceVariant = Color(0xFF48595A),
    surfaceVariant = Color(0xFFE1EAE7), surfaceTint = Color.Transparent,
    surfaceContainerLowest = Color.White, surfaceContainerLow = Color.White, surfaceContainer = Color.White,
    surfaceContainerHigh = Color.White, surfaceContainerHighest = Color.White,
    outline = Color(0xFF6B7C7A), outlineVariant = Color(0xFFCBD7D4),
)
private val Dark = darkColorScheme(
    primary = Color(0xFF8AD3CC), onPrimary = Color(0xFF06302D),
    primaryContainer = Color(0xFF1D4F4C), onPrimaryContainer = Color(0xFFD6F1ED),
    secondary = Color(0xFF8AD3CC), onSecondary = Color(0xFF06302D),
    secondaryContainer = Color(0xFF1D4F4C), onSecondaryContainer = Color(0xFFD6F1ED),
    tertiary = Color(0xFFFFC560), onTertiary = Color(0xFF3A2600),
    tertiaryContainer = Color(0xFF5A3F00), onTertiaryContainer = Color(0xFFFFE2A8),
    error = Color(0xFFFFB4A9), onError = Color(0xFF5C120C),
    errorContainer = Color(0xFF6E1F18), onErrorContainer = Color(0xFFFFDAD5),
    background = Color(0xFF0E1D1C), onBackground = Color(0xFFEAF2F0),
    surface = Color(0xFF0E1D1C), onSurface = Color(0xFFEAF2F0), onSurfaceVariant = Color(0xFFB4C4C1),
    surfaceVariant = Color(0xFF24403E), surfaceTint = Color.Transparent,
    surfaceContainerLowest = Color(0xFF172B2A), surfaceContainerLow = Color(0xFF172B2A), surfaceContainer = Color(0xFF172B2A),
    surfaceContainerHigh = Color(0xFF172B2A), surfaceContainerHighest = Color(0xFF1C3432),
    outline = Color(0xFF8CA09D), outlineVariant = Color(0xFF34504D),
)

private val Corners = Shapes(small = RoundedCornerShape(8.dp), medium = RoundedCornerShape(14.dp), large = RoundedCornerShape(18.dp))

/**
 * Fixed colours, not the wallpaper's (Android 12+): the demo notice and the task colours must
 * look the same on every phone.
 */
@Composable
fun EPINETPHITheme(language: String, darkTheme: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    val letters = remember(language) { letters(language) }
    CompositionLocalProvider(LocalPhiColours provides if (darkTheme) DarkColours else LightColours) {
        MaterialTheme(if (darkTheme) Dark else Light, shapes = Corners, typography = letters, content = content)
    }
}
