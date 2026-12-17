// Turns district boundaries (GeoJSON) into simplified SVG paths and label points.
import type { Boundaries, DistrictGeometry, Position } from "@/types/forecast";

export interface DistrictShape {
  name: string;
  path: string;
  labelX: number;
  labelY: number;
  area: number; // in viewBox units squared, of the largest polygon
}

export interface DistrictMapData {
  width: number;
  height: number;
  shapes: DistrictShape[];
}

type Point = [number, number];

const WIDTH = 800;
const PADDING = 10;
// Points closer than this (viewBox units) to the simplified line are dropped.
const TOLERANCE = 0.6;

function polygons(geometry: DistrictGeometry): Position[][][] {
  return geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
}

function distanceToSegment(p: Point, a: Point, b: Point): number {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const lengthSquared = dx * dx + dy * dy;
  if (lengthSquared === 0) return Math.hypot(p[0] - a[0], p[1] - a[1]);
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lengthSquared));
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}

/** Ramer-Douglas-Peucker line simplification, iterative to avoid deep recursion. */
export function simplify(points: Point[], tolerance: number): Point[] {
  if (points.length <= 2) return points;
  const keep = new Uint8Array(points.length);
  keep[0] = 1;
  keep[points.length - 1] = 1;
  const stack: [number, number][] = [[0, points.length - 1]];
  while (stack.length > 0) {
    const [start, end] = stack.pop()!;
    let farthest = -1;
    let farthestDistance = tolerance;
    for (let i = start + 1; i < end; i++) {
      const d = distanceToSegment(points[i], points[start], points[end]);
      if (d > farthestDistance) {
        farthest = i;
        farthestDistance = d;
      }
    }
    if (farthest !== -1) {
      keep[farthest] = 1;
      stack.push([start, farthest], [farthest, end]);
    }
  }
  return points.filter((_, i) => keep[i] === 1);
}

/** Signed area and centroid of a closed ring (shoelace formula). */
export function ringCentroid(ring: Point[]): { area: number; x: number; y: number } {
  let twiceArea = 0;
  let cx = 0;
  let cy = 0;
  for (let i = 0; i < ring.length; i++) {
    const [x0, y0] = ring[i];
    const [x1, y1] = ring[(i + 1) % ring.length];
    const cross = x0 * y1 - x1 * y0;
    twiceArea += cross;
    cx += (x0 + x1) * cross;
    cy += (y0 + y1) * cross;
  }
  if (twiceArea === 0) {
    const n = ring.length || 1;
    return {
      area: 0,
      x: ring.reduce((sum, p) => sum + p[0], 0) / n,
      y: ring.reduce((sum, p) => sum + p[1], 0) / n,
    };
  }
  return { area: Math.abs(twiceArea / 2), x: cx / (3 * twiceArea), y: cy / (3 * twiceArea) };
}

const round = (value: number) => Math.round(value * 10) / 10;

/**
 * Project boundaries to a fixed-width viewBox (longitude scaled by the cosine
 * of the mean latitude, north up) and simplify each ring for a light page.
 */
export function projectBoundaries(boundaries: Boundaries): DistrictMapData {
  let minLon = Infinity;
  let maxLon = -Infinity;
  let minLat = Infinity;
  let maxLat = -Infinity;
  for (const feature of boundaries.features) {
    for (const polygon of polygons(feature.geometry)) {
      for (const ring of polygon) {
        for (const [lon, lat] of ring) {
          minLon = Math.min(minLon, lon);
          maxLon = Math.max(maxLon, lon);
          minLat = Math.min(minLat, lat);
          maxLat = Math.max(maxLat, lat);
        }
      }
    }
  }
  if (!Number.isFinite(minLon) || maxLon === minLon || maxLat === minLat) {
    return { width: WIDTH, height: WIDTH, shapes: [] };
  }

  const xScale = Math.cos((((minLat + maxLat) / 2) * Math.PI) / 180);
  const scale = (WIDTH - 2 * PADDING) / ((maxLon - minLon) * xScale);
  const height = Math.ceil((maxLat - minLat) * scale + 2 * PADDING);
  const project = ([lon, lat]: Position): Point => [
    PADDING + (lon - minLon) * xScale * scale,
    PADDING + (maxLat - lat) * scale,
  ];

  const shapes = boundaries.features.map((feature): DistrictShape => {
    const parts: string[] = [];
    let label = { area: -1, x: 0, y: 0 };
    for (const polygon of polygons(feature.geometry)) {
      polygon.forEach((ring, index) => {
        const points = simplify(ring.map(project), TOLERANCE).map(
          ([x, y]): Point => [round(x), round(y)],
        );
        if (points.length < 4) return; // collapsed below visible size
        parts.push(`M${points.slice(0, -1).map(([x, y]) => `${x} ${y}`).join(" ")}Z`);
        if (index === 0) {
          const centroid = ringCentroid(points);
          if (centroid.area > label.area) label = centroid;
        }
      });
    }
    return {
      name: feature.properties.shapeName,
      path: parts.join(""),
      labelX: round(label.x),
      labelY: round(label.y),
      area: Math.max(label.area, 0),
    };
  });

  return { width: WIDTH, height, shapes };
}
