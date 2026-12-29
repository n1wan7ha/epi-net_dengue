package lk.epinet.dengue

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** A lone % in a text with placeholders, such as "(80% range)", crashes the app when it is shown. */
class TextTest {
    private val placeholder = Regex("""%\d\$[sd]""")

    @Test
    fun textsWithPlaceholdersHaveNoLonePercentSign() {
        val files = listOf("values", "values-si", "values-ta").map { File("src/main/res/$it/strings.xml") }
        for (file in files) {
            val texts = Regex(""">([^<]*%[^<]*)<""").findAll(file.readText()).map { it.groupValues[1] }
                .filter { placeholder.containsMatchIn(it) }.toList()
            assertTrue("no texts found in $file", texts.isNotEmpty())
            for (text in texts) {
                assertEquals("$file: $text", -1, text.replace(placeholder, "").replace("%%", "").indexOf('%'))
            }
        }
    }
}
