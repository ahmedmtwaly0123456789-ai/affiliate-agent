import test from "node:test";
import assert from "node:assert/strict";
import { parseBbox, squareBboxFromCenter, normalizeFeature } from "../scripts/collect-satellite-catalog.mjs";

test("creates an approximately 10 by 10 metre AOI from a centre point", () => {
  const bbox = squareBboxFromCenter(27.1, 31.2, 10);
  assert.equal(bbox.length, 4);
  assert.ok(Math.abs((bbox[3] - bbox[1]) * 111320 - 10) < 0.01);
  assert.ok(Math.abs((bbox[2] - bbox[0]) * 111320 * Math.cos(27.1 * Math.PI / 180) - 10) < 0.01);
});

test("supports smaller AOIs and rejects invalid coordinates or dimensions", () => {
  assert.ok(squareBboxFromCenter(27.1, 31.2, 2));
  assert.throws(() => squareBboxFromCenter(91, 31.2, 10), /CENTER_LAT/);
  assert.throws(() => squareBboxFromCenter(27.1, 181, 10), /CENTER_LON/);
  assert.throws(() => squareBboxFromCenter(27.1, 31.2, 0.5), /SIDE_METERS/);
  assert.throws(() => squareBboxFromCenter(27.1, 31.2, 101), /SIDE_METERS/);
});

test("validates explicit WGS84 bounds", () => {
  assert.deepEqual(parseBbox("31.2,27.1,31.2001,27.1001"), [31.2, 27.1, 31.2001, 27.1001]);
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
