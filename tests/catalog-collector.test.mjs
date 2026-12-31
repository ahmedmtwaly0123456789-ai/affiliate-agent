import test from "node:test";
import assert from "node:assert/strict";
import { parseBbox, normalizeFeature } from "../scripts/collect-satellite-catalog.mjs";

test("accepts a tightly bounded small study area", () => {
  assert.deepEqual(parseBbox("31.20,27.10,31.205,27.105"), [31.2, 27.1, 31.205, 27.105]);
});

test("rejects broad study areas and malformed coordinates", () => {
  assert.throws(() => parseBbox("30,27,31,28"), /too large/);
  assert.throws(() => parseBbox("31,27,30,28"), /invalid/);
  assert.throws(() => parseBbox("31,27,31.1"), /west,south,east,north/);
});

test("normalizes Sentinel metadata without claiming subsurface depth", () => {
  const item = normalizeFeature({
    id: "sample-1", bbox: [31, 27, 31.01, 27.01], geometry: { type: "Polygon", coordinates: [] },
    properties: { datetime: "2026-01-01T00:00:00Z", platform: "sentinel-2a", "eo:cloud_cover": 4, gsd: 10 },
    assets: { B04: { type: "image/tiff; application=geotiff", roles: ["data"] } }
  }, "sentinel-2-l2a");
  assert.equal(item.sensor, "Sentinel-2 MSI");
  assert.equal(item.resolution_m, 10);
  assert.equal(item.item_id, "sample-1");
  assert.match(item.bands, /B04/);
});
