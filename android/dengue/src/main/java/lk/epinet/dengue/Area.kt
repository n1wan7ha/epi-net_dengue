package lk.epinet.dengue

import java.time.LocalDate
import kotlin.math.cos
import kotlin.math.hypot
import kotlinx.serialization.Serializable

/** The district borders, in the website's own file (a public map, packed into the app). */
@Serializable
private class BorderFile(val features: List<Feature>) {
    @Serializable
    class Feature(val properties: Properties, val geometry: Geometry)

    @Serializable
    class Properties(val code: String)

    @Serializable
    class Geometry(val type: String, val coordinates: List<List<List<List<Double>>>>)
}

/** Finds the district of a point on the phone itself, so a position never has to be sent anywhere. */
class Borders(private val rings: Map<String, List<List<List<Double>>>>) {

    /**
     * The district of a point, or null outside Sri Lanka.
     *
     * An approximate position jumps about by a kilometre or two. So the person stays in the [last]
     * district until they are clearly out of it, and a point just off the coast still counts.
     */
    fun of(lat: Double, lon: Double, last: String? = null): String? {
        if (lat !in 5.5..10.2 || lon !in 79.2..82.2) return null
        if (last in rings && kilometres(last!!, lat, lon) < BORDER_KM) return last
        rings.keys.firstOrNull { inside(it, lat, lon) }?.let { return it }
        return rings.keys.map { it to kilometres(it, lat, lon) }.minBy { it.second }.takeIf { it.second < COAST_KM }?.first
    }

    // Counting every ring together also handles holes: a point in a hole crosses two rings.
    private fun inside(code: String, lat: Double, lon: Double): Boolean {
        var odd = false
        for (ring in rings.getValue(code)) for (i in 1 until ring.size) {
            val (x1, y1) = ring[i - 1]
            val (x2, y2) = ring[i]
            if ((y1 > lat) != (y2 > lat) && lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1) odd = !odd
        }
        return odd
    }

    /** 0 inside the district, otherwise the distance to its border. */
    private fun kilometres(code: String, lat: Double, lon: Double): Double {
        if (inside(code, lat, lon)) return 0.0
        val wide = 111.32 * cos(Math.toRadians(lat))
        var best = Double.MAX_VALUE
        for (ring in rings.getValue(code)) for (i in 1 until ring.size) {
            val ax = (ring[i - 1][0] - lon) * wide
            val ay = (ring[i - 1][1] - lat) * 110.57
            val bx = (ring[i][0] - lon) * wide - ax
            val by = (ring[i][1] - lat) * 110.57 - ay
            val length = bx * bx + by * by
            val t = if (length == 0.0) 0.0 else (-(ax * bx + ay * by) / length).coerceIn(0.0, 1.0)
            best = minOf(best, hypot(ax + t * bx, ay + t * by))
        }
        return best
    }

    companion object {
        private const val BORDER_KM = 2.0
        private const val COAST_KM = 5.0

        fun read(text: String): Borders =
            Borders(json.decodeFromString<BorderFile>(text).features.associate { it.properties.code to it.geometry.coordinates.flatten() })
    }
}

/** The person has come to a district: tell them its level this week. */
data class Arrival(val code: String, val level: Int)

/**
 * What to do when the phone is in district [code] (null: outside Sri Lanka).
 *
 * One message for each arrival, and at most one for the same district in 7 days. The home
 * district has its own message, "the level went up". Without a forecast for this week nothing is
 * said, and the arrival is kept until there is one.
 */
fun areaCheck(mine: Mine, site: Site?, code: String?, today: LocalDate): Pair<Arrival?, Mine> {
    if (!mine.here) return null to mine
    val told = mine.areaTold.filterValues { LocalDate.parse(it).plusDays(7) > today }
    val arrived = code != mine.area
    val now = mine.copy(area = code, areaNew = arrived || mine.areaNew, areaTold = told)
    if (code == null || code == mine.district || !now.areaNew) return null to now.copy(areaNew = now.areaNew && code != null && code != mine.district)
    val level = site?.district(code)?.now(today)?.level ?: return null to now
    if (code in told) return null to now.copy(areaNew = false)
    return Arrival(code, level) to now.copy(areaNew = false, areaTold = told + (code to "$today"))
}
