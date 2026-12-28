import { geoCentroid, geoContains, geoDistance } from "d3-geo";
import type { Feature, FeatureCollection, Geometry } from "geojson";

export type Shapes = FeatureCollection<Geometry, { code: string; name: string }>;

/** A point just off the coast (a beach, a boat, GPS drift) still finds its district within this distance. */
const NEAR_KM = 15;
const EARTH_KM = 6371;

/** The district that contains the point, or the nearest one if the point is just outside. */
export function findDistrict(shapes: Shapes, lon: number, lat: number): { code: string; inside: boolean } | null {
  const point: [number, number] = [lon, lat];
  const inside = shapes.features.find((f) => geoContains(f, point));
  if (inside) return { code: inside.properties.code, inside: true };
  let best: { code: string; km: number } | null = null;
  for (const f of shapes.features) {
    const km = nearestKm(f, point);
    if (!best || km < best.km) best = { code: f.properties.code, km };
  }
  return best && best.km <= NEAR_KM ? { code: best.code, inside: false } : null;
}

/** Distance to the closest border point of a district (good enough within a few km). */
function nearestKm(feature: Feature<Geometry>, point: [number, number]): number {
  const g = feature.geometry;
  const rings = g.type === "Polygon" ? g.coordinates : g.type === "MultiPolygon" ? g.coordinates.flat() : [];
  let min = geoDistance(geoCentroid(feature), point) * EARTH_KM;
  for (const ring of rings) {
    for (const c of ring) min = Math.min(min, geoDistance(c as [number, number], point) * EARTH_KM);
  }
  return min;
}
