package lk.epinet.dengue

import java.io.File
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZonedDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelTest {
    private val monday = LocalDate.of(2026, 12, 28)

    /** 25 districts, two weeks from 28 December; the chances are given per district number. */
    private fun site(vararg chances: Pair<Int, Double?>): Site {
        val given = chances.toMap()
        return Site(1, "2026-12-22", "", (1..25).map { n ->
            District("D$n", Name("District $n"), listOf(0L, 1L).map { w ->
                val start = monday.plusWeeks(w)
                Week("$start", "${start.plusDays(6)}", List(7) { 1.0 }, if (n in given) given[n] else 0.1)
            })
        })
    }

    @Test
    fun levelsUseTheWebsitesSteps() {
        fun level(chance: Double?) = Week("", "", emptyList(), chance).level
        assertEquals(listOf(0, 1, 1, 2, 3, 3), listOf(0.2499, 0.25, 0.4999, 0.5, 0.75, 1.0).map(::level))
        assertNull(level(null))
    }

    @Test
    fun theWeekThatHoldsTodayIsFound() {
        val d = site().districts[0]
        assertEquals("2026-12-28", d.now(monday)?.start)
        assertEquals("2026-12-28", d.now(monday.plusDays(6))?.start)
        assertEquals("2027-01-04", d.now(monday.plusDays(7))?.start)
        assertNull("an old forecast must not pass as this week", d.now(monday.plusDays(14)))
        assertNull(d.now(monday.minusDays(1)))
    }

    @Test
    fun aDamagedFileIsRefused() {
        val good = json.encodeToString(Site.serializer(), site())
        assertEquals(25, readSite(good).districts.size)
        assertThrows(Exception::class.java) { readSite(good.dropLast(40)) }
        assertThrows(Exception::class.java) { readSite(good.replace("\"schema\":1", "\"schema\":2")) }
        assertThrows(Exception::class.java) { readSite("{\"schema\":1,\"issued\":\"\",\"made\":\"\",\"districts\":[]}") }
    }

    @Test
    fun theFirstCheckIsSilentAndARiseIsToldOnce() {
        val start = Mine(district = "D1", places = listOf(Place(0, "D2")))
        val (none, known) = levelCheck(start, site(1 to 0.3), monday)
        assertTrue(none.isEmpty())
        assertEquals(mapOf("D1" to 1, "D2" to 0), known.seen)

        val (rises, after) = levelCheck(known, site(1 to 0.8), monday)
        assertEquals(listOf(Rise("D1", 1, 3)), rises)
        assertTrue(levelCheck(after, site(1 to 0.8), monday.plusDays(1)).first.isEmpty())
    }

    @Test
    fun aSecondRiseWithinAWeekWaitsAndIsNotLost() {
        val known = Mine(district = "D1", places = listOf(Place(0, "D2")), seen = mapOf("D1" to 3, "D2" to 0), lastUp = "$monday")
        val higher = site(1 to 0.8, 2 to 0.6)
        val (early, waiting) = levelCheck(known, higher, monday.plusDays(3))
        assertTrue(early.isEmpty())
        assertEquals(0, waiting.seen["D2"])
        assertEquals(listOf(Rise("D2", 0, 2)), levelCheck(waiting, higher, monday.plusDays(7)).first)
    }

    @Test
    fun aFallASwitchedOffAlertAndARemovedPlaceSendNothing() {
        val known = Mine(district = "D1", seen = mapOf("D1" to 2, "D9" to 0))
        val (fall, lower) = levelCheck(known, site(1 to 0.1), monday)
        assertTrue(fall.isEmpty())
        assertEquals(mapOf("D1" to 0), lower.seen)
        val (off, quiet) = levelCheck(lower.copy(levelUp = false), site(1 to 0.9), monday)
        assertTrue(off.isEmpty())
        assertEquals("switching on later must not tell old news", 3, quiet.seen["D1"])
    }

    @Test
    fun aRiseSeenInTheAppIsNotToldAgainAndBlocksNothing() {
        val known = Mine(district = "D1", seen = mapOf("D1" to 0))
        val after = looked(known, site(1 to 0.6), monday)
        assertTrue(after.levelUp)
        assertTrue(levelCheck(after, site(1 to 0.6), monday).first.isEmpty())
        assertEquals(listOf(Rise("D1", 2, 3)), levelCheck(after, site(1 to 0.9), monday.plusDays(1)).first)
    }

    @Test
    fun aMissingForecastKeepsTheOldLevel() {
        val known = Mine(district = "D1", seen = mapOf("D1" to 1))
        val (rises, after) = levelCheck(known, site(1 to null), monday)
        assertTrue(rises.isEmpty())
        assertEquals(1, after.seen["D1"])
    }

    @Test
    fun rainMessagesAreOffAtFirstAndAtMostDaily() {
        val now = Instant.parse("2026-12-28T06:00:00Z")
        val list = Advisories(1, listOf(
            Advisory("thunderstorm", issued = "2026-12-28T11:00:00+05:30"),
            Advisory("heavy_rain", issued = "2026-12-28T10:00:00+05:30"),
            Advisory("flood", issued = "2026-12-26T10:00:00+05:30"),
        ))
        assertNull(rainCheck(Mine(), list, now).first)
        val (found, after) = rainCheck(Mine(rain = true), list, now)
        assertEquals("heavy_rain", found?.kind)
        assertNull(rainCheck(after, list, now.plusSeconds(3600)).first)
        assertNull("only thunder", rainCheck(Mine(rain = true), Advisories(1, list.items.take(1)), now).first)
        assertEquals(listOf("thunderstorm", "heavy_rain"), list.active(now).map { it.kind })
    }

    @Test
    fun theNextReminderIsAlwaysInTheFuture() {
        val zone = ZoneId.of("Asia/Colombo")
        val sunday = ZonedDateTime.of(2027, 1, 3, 9, 0, 0, 0, zone)
        assertEquals(sunday, nextReminder(sunday.minusMinutes(1), 7, 9, 0))
        assertEquals(sunday.plusWeeks(1), nextReminder(sunday, 7, 9, 0))
        assertEquals(sunday, nextReminder(sunday.minusDays(6), 7, 9, 0))
        // a zone that changes its clocks: still 9:00 on the wall
        val paris = ZonedDateTime.of(2027, 3, 27, 12, 0, 0, 0, ZoneId.of("Europe/Paris"))
        assertEquals(9, nextReminder(paris, 7, 9, 0).hour)
    }

    @Test
    fun theGardenStartsAgainOnMonday() {
        val mine = Mine().flip(2, monday).flip(4, monday.plusDays(6)).flip(2, monday.plusDays(6))
        assertEquals(setOf(4), mine.clearedNow(monday.plusDays(6)))
        assertTrue(mine.clearedNow(monday.plusDays(7)).isEmpty())
        assertEquals(setOf(1), mine.flip(1, monday.plusDays(7)).clearedNow(monday.plusDays(7)))
    }

    @Test
    fun theRealHospitalFileCoversEveryDistrict() {
        val data = json.decodeFromString<Hospitals>(File("../../web/public/data/hospitals.json").readText())
        val districts = data.hospitals.map { it.district }.toSet()
        assertEquals(25, districts.size)
        assertTrue(districts.all { data.of(it).isNotEmpty() })
        assertTrue(data.of("LKA.001.001").first().name.contains(Regex("National|Teaching")))
        assertFalse(data.of("LKA.001.002").any { it.name == "General" })
    }

    @Test
    fun datesUseOurOwnMonthNamesAndSriLankasDay() {
        val months = Array(12) { "m${it + 1}" }
        assertEquals("28 m12", shortDate("2026-12-28", "en", months))
        assertEquals("m12 28", shortDate("2026-12-28", "si", months))
        assertEquals("1 m1", shortDate("2026-12-31T19:00:00+00:00", "ta", months))
    }

    private val borders = Borders.read(File("../../web/public/data/districts.geojson").readText())

    @Test
    fun aPositionBecomesItsDistrict() {
        assertEquals("LKA.001.001", borders.of(6.915, 79.873)) // Colombo
        assertEquals("LKA.002.001", borders.of(7.293, 80.635)) // Kandy
        assertEquals("Galle, on the fort wall", borders.of(6.03, 80.215), borders.of(6.023, 80.215))
        assertNull("Chennai", borders.of(13.08, 80.27))
        assertNull("far out at sea", borders.of(7.0, 79.3))
    }

    @Test
    fun aRoughPositionNearABorderDoesNotJumpBackAndForth() {
        // The Kelani river is the border here: about 1 km into Gampaha, then about 10 km.
        val near = 6.975 to 79.90
        assertEquals("LKA.001.002", borders.of(near.first, near.second))
        assertEquals("LKA.001.001", borders.of(near.first, near.second, last = "LKA.001.001"))
        assertEquals("LKA.001.002", borders.of(7.08, 79.99, last = "LKA.001.001"))
    }

    @Test
    fun anArrivalIsToldOnceAndNotAgainWithinAWeek() {
        val site = site(2 to 0.8)
        val home = Mine(district = "D1", here = true)
        val (nothing, atHome) = areaCheck(home, site, "D1", monday)
        assertNull("the home district has its own message", nothing)
        val (first, there) = areaCheck(atHome, site, "D2", monday)
        assertEquals(Arrival("D2", 3), first)
        assertNull("still there", areaCheck(there, site, "D2", monday.plusDays(8)).first)
        val back = areaCheck(there, site, "D1", monday.plusDays(1)).second
        assertNull("again in the same week", areaCheck(back, site, "D2", monday.plusDays(2)).first)
        assertEquals(Arrival("D2", 3), areaCheck(back, site, "D2", monday.plusDays(7)).first)
        assertEquals("a low level is told too", 0, areaCheck(back, site, "D3", monday).first?.level)
    }

    @Test
    fun anArrivalWaitsForAForecastAndNothingHappensWhenOff() {
        val (none, waiting) = areaCheck(Mine(district = "D1", here = true), site(2 to null), "D2", monday)
        assertNull(none)
        assertEquals(Arrival("D2", 2), areaCheck(waiting, site(2 to 0.6), "D2", monday.plusDays(1)).first)
        val off = Mine(district = "D1")
        assertEquals(null to off, areaCheck(off, site(2 to 0.8), "D2", monday))
        val abroad = areaCheck(waiting, site(), null, monday)
        assertNull(abroad.first)
        assertNull(abroad.second.area)
    }
}
