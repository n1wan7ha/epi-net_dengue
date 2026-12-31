package lk.epinet.dengue

import java.time.DayOfWeek
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.temporal.TemporalAdjusters
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/** Forecast weeks are Sri Lankan weeks, wherever the phone is. */
val COLOMBO: ZoneId = ZoneId.of("Asia/Colombo")

val json = Json { ignoreUnknownKeys = true }

/** A name in the three languages. */
@Serializable
data class Name(val en: String, val si: String = "", val ta: String = "") {
    fun of(language: String): String = when (language) {
        "si" -> si
        "ta" -> ta
        else -> en
    }.ifEmpty { en }
}

@Serializable
data class Week(
    @SerialName("week_start") val start: String,
    @SerialName("week_end") val end: String,
    /** Cases at the quantiles 2.5, 10, 25, 50, 75, 90 and 97.5%. */
    val cases: List<Double>,
    @SerialName("outbreak_chance") val chance: Double? = null,
) {
    /** 0 low, 1 moderate, 2 high, 3 very high: the same steps as the website. */
    val level: Int? get() = chance?.let { c -> listOf(0.25, 0.5, 0.75).count { c >= it } }
}

@Serializable
data class District(val code: String, val name: Name, val forecast: List<Week>) {
    /** Forecast weeks that are not over yet. */
    fun open(today: LocalDate): List<Week> = forecast.filter { LocalDate.parse(it.end) >= today }

    /** The week that holds today, or null when the newest forecast does not reach it. */
    fun now(today: LocalDate): Week? = open(today).firstOrNull { LocalDate.parse(it.start) <= today }
}

/** The weekly file written by `epinet site-data`, the same one the website reads. */
@Serializable
data class Site(val schema: Int, val issued: String, val made: String, val districts: List<District>) {
    fun district(code: String): District? = districts.firstOrNull { it.code == code }
}

@Serializable
data class Advisory(val kind: String, val tamil: Boolean = false, val issued: String, val url: String = "") {
    val time: Instant? get() = runCatching { java.time.OffsetDateTime.parse(issued).toInstant() }.getOrNull()
}

/** Warnings of the Disaster Management Centre, collected a few times a day or more for the website. */
@Serializable
data class Advisories(val schema: Int, val items: List<Advisory>) {
    /** The newest warning of each kind from the last 24 hours. */
    fun active(now: Instant): List<Advisory> = items
        .filter { a -> a.time?.let { Duration.between(it, now) in Duration.ZERO..Duration.ofHours(24) } == true }
        .sortedByDescending { it.time }
        .distinctBy { it.kind }
}

/** Read a downloaded forecast. A damaged or half-finished file must never replace a good one. */
fun readSite(text: String): Site {
    val site = json.decodeFromString<Site>(text)
    require(site.schema == 1) { "unknown schema ${site.schema}" }
    require(site.districts.size == 25) { "${site.districts.size} districts" }
    require(site.districts.all { d -> d.forecast.isNotEmpty() && d.forecast.all { it.cases.size == 7 } })
    return site
}

fun readAdvisories(text: String): Advisories =
    json.decodeFromString<Advisories>(text).also { require(it.schema == 1) }

@Serializable
data class Hospital(
    val name: String,
    @SerialName("name_si") val si: String = "",
    @SerialName("name_ta") val ta: String = "",
    val lat: Double,
    val lon: Double,
    val district: String,
)

@Serializable
data class Hospitals(val hospitals: List<Hospital>) {
    /** Large hospitals first, since they are the likeliest to care for severe dengue. */
    fun of(district: String): List<Hospital> = hospitals
        .filter { it.district == district && it.name.trim().contains(' ') }
        .sortedWith(compareBy({ rank(it.name) }, { it.name }))

    private fun rank(name: String) = when {
        Regex("national|teaching", RegexOption.IGNORE_CASE).containsMatchIn(name) -> 0
        name.contains("general", ignoreCase = true) -> 1
        name.contains("base", ignoreCase = true) -> 2
        else -> 3
    }
}

@Serializable
data class Place(val kind: Int, val code: String)

/** What the person chose. It stays on this phone and is never sent anywhere. */
@Serializable
data class Mine(
    val district: String? = null,
    val places: List<Place> = emptyList(),
    /** Garden items cleared, and the Monday of the week they were cleared in. */
    val cleared: Set<Int> = emptySet(),
    val week: String = "",
    val weekly: Boolean = true,
    val day: Int = DayOfWeek.SUNDAY.value,
    val hour: Int = 9,
    val minute: Int = 0,
    val levelUp: Boolean = true,
    val rain: Boolean = false,
    /** The level last known for each district, to notice when one goes up. */
    val seen: Map<String, Int> = emptyMap(),
    val lastUp: String = "",
    val lastRain: String = "",
    /** Tell me the level where I am. Only the district's code is kept, never a position. */
    val here: Boolean = false,
    val area: String? = null,
    /** An arrival that has not been handled yet, and the day each district was last told. */
    val areaNew: Boolean = false,
    val areaTold: Map<String, String> = emptyMap(),
) {
    /** The checklist starts again each Monday. */
    fun clearedNow(today: LocalDate): Set<Int> = if (week == monday(today)) cleared else emptySet()

    fun flip(item: Int, today: LocalDate): Mine {
        val now = clearedNow(today)
        return copy(cleared = if (item in now) now - item else now + item, week = monday(today))
    }

    /** My district and the saved places, each once. */
    val codes: List<String> get() = (listOfNotNull(district) + places.map { it.code }).distinct()
}

fun monday(today: LocalDate): String =
    today.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY)).toString()

data class Rise(val code: String, val from: Int, val to: Int)

/**
 * Compare this week's levels with the last known ones.
 *
 * Returns the rises to tell the person about, and what to remember. At most one message in
 * 7 days: a rise that comes sooner is kept back and told later if it is still there.
 */
fun levelCheck(mine: Mine, site: Site, today: LocalDate): Pair<List<Rise>, Mine> {
    val now = mine.codes.mapNotNull { code ->
        site.district(code)?.now(today)?.level?.let { code to it }
    }.toMap()
    val rises = now.mapNotNull { (code, level) ->
        mine.seen[code]?.takeIf { level > it }?.let { Rise(code, it, level) }
    }
    // Forget places that were removed; keep the old level where this week has no forecast.
    val kept = mine.seen.filterKeys { it in mine.codes }
    if (rises.isEmpty() || !mine.levelUp) return emptyList<Rise>() to mine.copy(seen = kept + now)
    if (mine.lastUp.isNotEmpty() && LocalDate.parse(mine.lastUp).plusDays(7) > today) {
        return emptyList<Rise>() to mine.copy(seen = kept + now - rises.map { it.code }.toSet() + rises.associate { it.code to it.from })
    }
    return rises to mine.copy(seen = kept + now, lastUp = today.toString())
}

/** The person saw the levels in the app: remember them without counting it as a message. */
fun looked(mine: Mine, site: Site, today: LocalDate): Mine =
    levelCheck(mine.copy(levelUp = false), site, today).second.copy(levelUp = mine.levelUp)

/** A new official rain or flood warning to tell the person about: at most one message a day. */
fun rainCheck(mine: Mine, items: Advisories, now: Instant): Pair<Advisory?, Mine> {
    if (!mine.rain) return null to mine
    val today = now.atZone(COLOMBO).toLocalDate().toString()
    if (mine.lastRain == today) return null to mine
    val found = items.active(now).firstOrNull { it.kind in setOf("heavy_rain", "flood", "cyclone") }
    return found to if (found == null) mine else mine.copy(lastRain = today)
}

/** When the next weekly reminder is due, in the phone's own time. */
fun nextReminder(now: ZonedDateTime, day: Int, hour: Int, minute: Int): ZonedDateTime {
    val date = now.toLocalDate().with(TemporalAdjusters.nextOrSame(DayOfWeek.of(day)))
    val due = date.atTime(LocalTime.of(hour, minute)).atZone(now.zone)
    return if (due > now) due else date.plusWeeks(1).atTime(LocalTime.of(hour, minute)).atZone(now.zone)
}

/**
 * Day and month in Sri Lanka. The month names are our own, the same as on the website: Android
 * versions do not agree on them, and new ones may write the traditional Sinhala months.
 */
fun shortDate(date: String, language: String, months: Array<String>): String {
    val day = if (date.length > 10) OffsetDateTime.parse(date).atZoneSameInstant(COLOMBO).toLocalDate() else LocalDate.parse(date)
    val month = months[day.monthValue - 1]
    return if (language == "si") "$month ${day.dayOfMonth}" else "${day.dayOfMonth} $month"
}

/** Months in which our tests on 2020-2025 found the forecasts too low more often than they should be. */
fun oftenTooLow(week: Week): Boolean = LocalDate.parse(week.end).monthValue in setOf(1, 4, 11, 12)
