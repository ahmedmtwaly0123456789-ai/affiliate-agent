import test from "node:test";
import assert from "node:assert/strict";
import { makeAreaIdentity, bboxPolygon } from "../scripts/store-aoi-results.mjs";

test("area identity is deterministic and changes with target bounds", () => {
  const a = makeAreaIdentity([31, 27, 31.0001, 27.0001], 10, "EG");
  const b = makeAreaIdentity([31, 27, 31.0001, 27.0001], 10, "EG");
  const c = makeAreaIdentity([31, 27, 31.0002, 27.0002], 10, "EG");
  assert.equal(a, b);
  assert.notEqual(a, c);
});

test("creates a closed GeoJSON polygon for target bbox", () => {
  const polygon = bboxPolygon([31, 27, 31.1, 27.1]);
  const ring = polygon.coordinates[0];
  assert.equal(polygon.type, "Polygon");
  assert.deepEqual(ring[0], ring[ring.length - 1]);
});
