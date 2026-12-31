package lk.epinet.phi

import java.time.Instant
import lk.epinet.phi.ui.isPast
import lk.epinet.phi.ui.step
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FormTest {
    @Test
    fun theButtonsCountFromZeroAndNeverBelow() {
        assertEquals("1", step("", 1))
        assertEquals("0", step("", -1))
        assertEquals("0", step("1", -1))
        assertEquals("13", step("12", 1))
        assertEquals("10000", step("10000", 1))
        assertEquals("a word is not a number, so counting starts again", "1", step("x", 1))
    }

    @Test
    fun aTaskIsLateOnlyAfterItsDueTime() {
        val now = Instant.parse("2026-12-31T06:00:00Z")
        assertTrue(isPast("2026-12-31T11:29:00+05:30", now))
        assertFalse(isPast("2026-12-31T11:31:00+05:30", now))
        assertFalse(isPast("not a time", now))
    }
}
