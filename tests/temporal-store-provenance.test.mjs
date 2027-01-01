import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const source = fs.readFileSync(new URL("../scripts/store-temporal-results.mjs", import.meta.url), "utf8");

test("temporal source assets do not store output grid spacing as native resolution", () => {
  assert.match(source, /bands,resolution_m,footprint_geojson,asset_metadata/);
  assert.match(source, /VALUES ('Copernicus Sentinel Hub Process API',\$1,\$2,\$3,\$4::jsonb,NULL,\$5::jsonb,\$6::jsonb,'review_required'\)/);
  assert.doesNotMatch(source, /bands,resolution_m,footprint_geojson,asset_metadata\) VALUES \([^\n]*,10,/);
});

test("sensor-specific resolution provenance remains in acquisition metadata", () => {
  assert.match(source, /metadata:period\.sentinel2_metadata/);
  assert.match(source, /metadata:period\.sentinel1_metadata/);
});
