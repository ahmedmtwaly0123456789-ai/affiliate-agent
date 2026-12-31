import { createHash } from "node:crypto";

export function makeAreaIdentity(targetBbox, sideMeters, countryCode = "EG") {
  const canonical = JSON.stringify({ targetBbox: targetBbox.map((n) => Number(n)), sideMeters: Number(sideMeters), countryCode });
  return createHash("sha256").update(canonical).digest("hex").slice(0, 20);
}

export function bboxPolygon(bbox) {
  const [west, south, east, north] = bbox.map(Number);
  return {
    type: "Polygon",
    coordinates: [[[west, south], [east, south], [east, north], [west, north], [west, south]]]
  };
}
