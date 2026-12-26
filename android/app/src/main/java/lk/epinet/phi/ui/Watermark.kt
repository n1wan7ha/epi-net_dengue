package lk.epinet.phi.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import lk.epinet.phi.R


// The same strong red in light and dark mode, behind white status-bar icons (contrast 6.5:1).
private val NoticeRed = Color(0xFFB3261E)

/**
 * Track B rule: every screen says it is a demo, and the notice cannot be closed.
 * A banner at the top in the chosen language, and a faint diagonal mark in English (so
 * anyone can see it is a demo) over the whole screen. The mark is drawn
 * on top of the content but takes no touches, so the app still works under it.
 */
@Composable
fun Watermarked(content: @Composable () -> Unit) {
    val description = stringResource(R.string.demo_notice_description)
    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize()) {
            Text(
                text = stringResource(R.string.demo_notice),
                color = Color.White,
                fontWeight = FontWeight.Bold,
                fontSize = 12.sp,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .fillMaxWidth()
                    .background(NoticeRed)
                    .statusBarsPadding()
                    .padding(vertical = 4.dp)
                    .semantics { contentDescription = description },
            )
            Box(Modifier.weight(1f)) { content() }
        }
        Text(
            text = "DEMO\nMOCK DATA",
            color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.07f),
            fontSize = 64.sp,
            fontWeight = FontWeight.Black,
            textAlign = TextAlign.Center,
            lineHeight = 70.sp,
            modifier = Modifier.align(Alignment.Center).rotate(-30f),
        )
    }
}
