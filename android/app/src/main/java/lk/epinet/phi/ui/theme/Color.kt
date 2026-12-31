package lk.epinet.phi.ui.theme

import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

/** The colours Material has no name for. The rest are in the colour scheme (Theme.kt). */
class PhiColours(
    /** The band at the top, the same in light and dark mode: white letters on it, 11:1. */
    val header: Color,
    /** Letters and outlines for the four task states, readable on a card. */
    val urgent: Color,
    val routine: Color,
    val recorded: Color,
    val done: Color,
)

val LightColours = PhiColours(
    Color(0xFF12403F), urgent = Color(0xFFB3261E), routine = Color(0xFF1565C0), recorded = Color(0xFF2E7D32), done = Color(0xFF5F6B69),
)
val DarkColours = PhiColours(
    Color(0xFF12403F), urgent = Color(0xFFFFB4A9), routine = Color(0xFFA5C8FF), recorded = Color(0xFF9BD79E), done = Color(0xFFB4C0BD),
)

val LocalPhiColours = staticCompositionLocalOf { LightColours }
