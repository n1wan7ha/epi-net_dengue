package lk.epinet.dengue.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import java.text.Collator
import java.util.Locale
import lk.epinet.dengue.District

val Round = RoundedCornerShape(10.dp)

@Composable
fun Heading(text: String) = Text(text, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleLarge)

@Composable
fun Soft(text: String) = Text(text, color = LocalColours.current.soft, style = MaterialTheme.typography.bodySmall)

@Composable
fun MainButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) = Button(
    onClick, modifier.heightIn(min = 48.dp), enabled, Round,
    ButtonDefaults.buttonColors(containerColor = LocalColours.current.leaf, contentColor = Color.White),
) { Text(text) }

@Composable
fun PlainButton(text: String, modifier: Modifier = Modifier, label: String = text, onClick: () -> Unit) = OutlinedButton(
    onClick, modifier.heightIn(min = 48.dp).then(if (label == text) Modifier else Modifier.semantics { contentDescription = label }), shape = Round,
) { Text(text) }

/** A box that opens a list. */
@Composable
fun Choice(label: String, shown: String, options: List<Pair<String, () -> Unit>>, modifier: Modifier = Modifier) {
    var open by remember { mutableStateOf(false) }
    val c = LocalColours.current
    Box(modifier) {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 50.dp).background(c.panel, Round).border(1.5.dp, c.line, Round)
                .clickable(onClickLabel = label, role = Role.DropdownList) { open = true }
                .padding(horizontal = 14.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(shown, Modifier.weight(1f), style = MaterialTheme.typography.labelLarge)
            Text("▾", Modifier.clearAndSetSemantics { })
        }
        DropdownMenu(open, { open = false }, Modifier.heightIn(max = 420.dp)) {
            options.forEach { (name, pick) ->
                DropdownMenuItem({ Text(name, style = MaterialTheme.typography.bodyLarge) }, { open = false; pick() })
            }
        }
    }
}

/** District names in the order of the reader's own alphabet. */
fun sorted(districts: List<District>, language: String): List<Pair<String, String>> {
    val order = Collator.getInstance(Locale.forLanguageTag(language))
    return districts.map { it.code to it.name.of(language) }.sortedWith { a, b -> order.compare(a.second, b.second) }
}

@Composable
fun Bullets(items: List<String>) = Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    items.forEach { item ->
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("•", Modifier.clearAndSetSemantics { })
            Text(item)
        }
    }
}
