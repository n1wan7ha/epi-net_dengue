package lk.epinet.dengue

import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Test

class WidgetTest {
    @Test
    fun theShapeFitsTheSpace() {
        assertEquals(WidgetShape.WIDE, WidgetShape.of(0, 0)) // not known yet
        assertEquals(WidgetShape.WIDE, WidgetShape.of(320, 195))
        assertEquals(WidgetShape.LARGE, WidgetShape.of(373, 523)) // 4 x 4 on a Galaxy Note 10+
        assertEquals(WidgetShape.SQUARE, WidgetShape.of(277, 256)) // 3 x 2 on the same phone
        assertEquals(WidgetShape.SQUARE, WidgetShape.of(210, 195))
        assertEquals(WidgetShape.SMALL, WidgetShape.of(210, 90))
        assertEquals(WidgetShape.SMALL, WidgetShape.of(320, 90))
    }

    @Test
    fun tipsChangeEachDayAndComeRound() {
        val tips = listOf("a", "b", "c", "d")
        val day = LocalDate.of(2026, 12, 29)
        assertEquals(4, (0L..3L).map { tips.ofDay(day.plusDays(it)) }.toSet().size)
        assertEquals(tips.ofDay(day), tips.ofDay(day.plusDays(4)))
    }
}
