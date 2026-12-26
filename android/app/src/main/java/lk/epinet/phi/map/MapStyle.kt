package lk.epinet.phi.map

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import lk.epinet.phi.data.TaskRow

/**
 * The map's look, as a MapLibre style. Everything it needs is on the phone:
 * the map file (pmtiles://file://...), the font (asset://glyphs/...) and the task points.
 * Layer and field names follow the Protomaps basemap, version 4.
 */
object MapStyle {
    const val TASKS = "tasks"

    fun json(mapFile: String, attribution: String): String = """
{
  "version": 8,
  "name": "EPI-NET offline",
  "glyphs": "asset://glyphs/{fontstack}/{range}.pbf",
  "sources": {
    "base": {
      "type": "vector",
      "url": "pmtiles://file://$mapFile",
      "attribution": ${JsonPrimitive(attribution)}
    },
    "$TASKS": { "type": "geojson", "data": { "type": "FeatureCollection", "features": [] } }
  },
  "layers": [
    { "id": "sea", "type": "background", "paint": { "background-color": "#a9cbe0" } },
    { "id": "earth", "type": "fill", "source": "base", "source-layer": "earth",
      "paint": { "fill-color": "#f2efe9" } },
    { "id": "landcover", "type": "fill", "source": "base", "source-layer": "landcover",
      "filter": ["in", ["get", "kind"], ["literal", ["forest", "grassland", "farmland"]]],
      "paint": { "fill-color": "#dcebd3", "fill-opacity": 0.6 } },
    { "id": "green", "type": "fill", "source": "base", "source-layer": "landuse",
      "filter": ["in", ["get", "kind"], ["literal",
        ["park", "forest", "wood", "nature_reserve", "national_park", "protected_area", "grass", "farmland"]]],
      "paint": { "fill-color": "#cfe5c4" } },
    { "id": "hospital", "type": "fill", "source": "base", "source-layer": "landuse",
      "filter": ["==", ["get", "kind"], "hospital"], "paint": { "fill-color": "#f6d5d9" } },
    { "id": "school", "type": "fill", "source": "base", "source-layer": "landuse",
      "filter": ["in", ["get", "kind"], ["literal", ["school", "university", "college", "kindergarten"]]],
      "paint": { "fill-color": "#f3e6c4" } },
    { "id": "water", "type": "fill", "source": "base", "source-layer": "water",
      "paint": { "fill-color": "#a9cbe0" } },
    { "id": "buildings", "type": "fill", "source": "base", "source-layer": "buildings",
      "minzoom": 14, "paint": { "fill-color": "#ddd6cc", "fill-outline-color": "#c9c0b4" } },
    { "id": "paths", "type": "line", "source": "base", "source-layer": "roads", "minzoom": 14,
      "filter": ["==", ["get", "kind"], "path"],
      "paint": { "line-color": "#b8b0a5", "line-width": 1, "line-dasharray": [2, 1] } },
    { "id": "minor-roads", "type": "line", "source": "base", "source-layer": "roads",
      "filter": ["==", ["get", "kind"], "minor_road"],
      "paint": { "line-color": "#ffffff",
        "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 12, 0.5, 18, 10] } },
    { "id": "major-roads", "type": "line", "source": "base", "source-layer": "roads",
      "filter": ["==", ["get", "kind"], "major_road"],
      "paint": { "line-color": "#f7d27a",
        "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 7, 0.6, 18, 14] } },
    { "id": "highways", "type": "line", "source": "base", "source-layer": "roads",
      "filter": ["==", ["get", "kind"], "highway"],
      "paint": { "line-color": "#e8a15c",
        "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 6, 0.8, 18, 16] } },
    { "id": "boundaries", "type": "line", "source": "base", "source-layer": "boundaries",
      "paint": { "line-color": "#9b8fa8", "line-width": 1, "line-dasharray": [3, 2] } },
    { "id": "road-names", "type": "symbol", "source": "base", "source-layer": "roads", "minzoom": 14,
      "filter": ["in", ["get", "kind"], ["literal", ["highway", "major_road", "minor_road"]]],
      "layout": { "symbol-placement": "line", "text-font": ["NotoSans"], "text-size": 11,
        "text-field": ["coalesce", ["get", "name:en"], ["get", "name"]] },
      "paint": { "text-color": "#5a5248", "text-halo-color": "#ffffff", "text-halo-width": 1.5 } },
    { "id": "places", "type": "symbol", "source": "base", "source-layer": "places",
      "filter": ["all", ["in", ["get", "kind"], ["literal", ["locality", "neighbourhood", "macrohood"]]],
        ["<=", ["coalesce", ["get", "min_zoom"], 0], ["+", ["zoom"], 1]]],
      "layout": { "text-font": ["NotoSans"],
        "text-field": ["coalesce", ["get", "name:en"], ["get", "name"]],
        "text-size": ["interpolate", ["linear"], ["zoom"], 7, 11, 14, 15] },
      "paint": { "text-color": "#33302b", "text-halo-color": "#ffffff", "text-halo-width": 1.5 } },
    { "id": "$TASKS", "type": "circle", "source": "$TASKS",
      "paint": {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 6, 16, 12],
        "circle-color": ["match", ["get", "state"],
          "recorded", "#2e7d32", "done", "#8a8a8a", "urgent", "#c62828", "#1565c0"],
        "circle-stroke-color": "#ffffff", "circle-stroke-width": 2 } }
  ]
}
""".trimIndent()

    /** The PHI's tasks as GeoJSON points; the colour says what state each is in. */
    fun tasks(tasks: List<TaskRow>, recordedHere: Set<String>): String = buildJsonObject {
        put("type", "FeatureCollection")
        putJsonArray("features") {
            tasks.filter { it.lat != null && it.lng != null }.forEach { task ->
                add(
                    buildJsonObject {
                        put("type", "Feature")
                        put("id", task.id)
                        putJsonObject("geometry") {
                            put("type", "Point")
                            put("coordinates", point(task.lng!!, task.lat!!))
                        }
                        putJsonObject("properties") {
                            put("task", task.id)
                            put("state", stateOf(task, task.id in recordedHere))
                        }
                    },
                )
            }
        }
    }.toString()

    fun stateOf(task: TaskRow, recordedHere: Boolean) = when {
        recordedHere -> "recorded"
        task.status == "DONE" -> "done"
        task.priority != "ROUTINE" -> "urgent"
        else -> "routine"
    }

    private fun point(lng: Double, lat: Double): JsonArray = buildJsonArray {
        add(JsonPrimitive(lng))
        add(JsonPrimitive(lat))
    }
}
