import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const source = fs.readFileSync(new URL("../scripts/store-temporal-results.mjs", import.meta.url), "utf8");

test("temporal source assets do not store output grid spacing as native resolution", () => {
  assert.match(source, /bands,resolution_m,footprint_geojson,asset_metadata/);
  assert.ok(source.includes("VALUES ('Copernicus Sentinel Hub Process API',$1,$2,$3,$4::jsonb,NULL,$5::jsonb,$6::jsonb,'review_required')"));
  assert.doesNotMatch(source, /bands,resolution_m,footprint_geojson,asset_metadata\) VALUES \([^\n]*,10,/);
});

test("sensor-specific resolution provenance remains in acquisition metadata", () => {
  assert.match(source, /metadata:period\.sentinel2_metadata/);
  assert.match(source, /metadata:period\.sentinel1_metadata/);
});


test("multimodal evidence ledger is validated and persisted in the existing observations table", () => {
  assert.ok(source.includes("multimodal-evidence-ledger.json"));
  assert.ok(source.includes("multimodal-satellite-evidence-ledger-v1"));
  assert.ok(source.includes("fusion_policy.numeric_fusion_score!==null"));
  assert.ok(source.includes("fusion_policy.cavity_probability!==null"));
  assert.ok(source.includes("fusion_policy.depth_estimate_m!==null"));
  assert.ok(source.includes("multimodal_surface_evidence_ledger"));
  assert.ok(source.includes("multimodal-ledger:"));
  assert.ok(source.includes("INSERT INTO satellite_research.observations"));
});
