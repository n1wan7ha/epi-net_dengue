package lk.epinet.phi.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import lk.epinet.phi.R
import lk.epinet.phi.ui.theme.LocalPhiColours

/** The teal band at the top of every screen. [back] draws an arrow; [end] sits on the right. */
@Composable
fun Header(title: String, under: String? = null, back: Pair<String, () -> Unit>? = null, end: @Composable () -> Unit = {}) {
    Row(
        Modifier.fillMaxWidth().background(LocalPhiColours.current.header).heightIn(min = 64.dp)
            .padding(start = if (back == null) 16.dp else 4.dp, end = 16.dp, top = 8.dp, bottom = 8.dp),
        Arrangement.spacedBy(if (back == null) 12.dp else 4.dp), Alignment.CenterVertically,
    ) {
        if (back != null) {
            IconButton(back.second) { Icon(painterResource(R.drawable.do_back), back.first, tint = Color.White) }
        }
        Column(Modifier.weight(1f)) {
            Text(title, Modifier.semantics { heading() }, color = Color.White, style = MaterialTheme.typography.titleLarge)
            if (under != null) Text(under, color = Color(0xFFD6E8E5), style = MaterialTheme.typography.bodySmall)
        }
        end()
    }
}

/** A white card with a thin line: shadows are hard to see in the sun. */
@Composable
fun Panel(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) = Card(
    modifier.fillMaxWidth(),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
    border = CardDefaults.outlinedCardBorder(),
) { Column(Modifier.padding(16.dp), Arrangement.spacedBy(12.dp), content = content) }

/** A small label with a coloured dot; the words carry the meaning, not only the colour. */
@Composable
fun Tag(text: String, dot: Color, ink: Color, back: Color, modifier: Modifier = Modifier) = Row(
    modifier.background(back, RoundedCornerShape(50)).padding(10.dp, 4.dp),
    Arrangement.spacedBy(6.dp), Alignment.CenterVertically,
) {
    Box(Modifier.size(8.dp).background(dot, CircleShape))
    Text(text, color = ink, style = MaterialTheme.typography.labelMedium)
}

@Composable
fun MainButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) =
    Button(onClick, modifier.heightIn(min = 52.dp), enabled, MaterialTheme.shapes.medium) { Text(text) }

@Composable
fun PlainButton(text: String, icon: Int? = null, onClick: () -> Unit) =
    OutlinedButton(onClick, Modifier.heightIn(min = 48.dp), shape = MaterialTheme.shapes.medium) {
        if (icon != null) Icon(painterResource(icon), null, Modifier.padding(end = 8.dp).size(20.dp))
        Text(text)
    }
