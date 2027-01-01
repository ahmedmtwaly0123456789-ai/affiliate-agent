import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { persistMultimodalEvidenceLedger } from "../lib/multimodal-ledger-persistence.mjs";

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


test("multimodal ledger persistence is delegated to the behavior-tested helper", () => {
  assert.ok(source.includes('persistMultimodalEvidenceLedger(sql, { areaId, identity, report, evidenceLedger })'));
  assert.ok(source.includes('multimodal-evidence-ledger.json'));
});


const ledgerFixture = {
  method_version: "multimodal-satellite-evidence-ledger-v1",
  evidence_family_count: 2,
  evidence_families: {
    optical: { available: true, evidence_count: 3 },
    radar: { available: true, evidence_count: 2 }
  },
  fusion_policy: {
    numeric_fusion_score: null,
    cavity_probability: null,
    depth_estimate_m: null,
    rules: ["No numerical fusion"]
  },
  scientific_guardrails: ["Surface evidence only"]
};

function makeSqlStub() {
  const calls = [];
  return { calls, query: async (statement, values) => { calls.push({ statement, values }); return []; } };
}

test("multimodal ledger persistence writes the complete payload and correct idempotency key", async () => {
  const sql = makeSqlStub();
  const report = { temporal_design: { periods: [
    { start_date: "2024-01-01", end_date: "2024-03-31" },
    { start_date: "2024-04-01", end_date: "2024-06-30" }
  ] } };
  const key = await persistMultimodalEvidenceLedger(sql, {
    areaId: 17, identity: "aoi-hash", report, evidenceLedger: ledgerFixture
  });
  assert.equal(sql.calls.length, 1);
  const { statement, values } = sql.calls[0];
  assert.match(statement, /INSERT INTO satellite_research\\.observations/);
  assert.equal(values[0], 17);
  assert.equal(values[1], "multimodal_surface_evidence_ledger");
  assert.deepEqual(JSON.parse(values[2]), ledgerFixture);
  assert.equal(values[3], ledgerFixture.method_version);
  assert.equal(values[4], "aoi-hash:multimodal-ledger:2024-01-01:2024-06-30");
  assert.equal(key, values[4]);
});

test("different date ranges produce different ledger keys while reruns are idempotent", async () => {
  const keys = [];
  for (const endDate of ["2024-06-30", "2025-06-30", "2025-06-30"]) {
    const sql = makeSqlStub();
    keys.push(await persistMultimodalEvidenceLedger(sql, {
      areaId: 17, identity: "aoi-hash",
      report: { temporal_design: { periods: [
        { start_date: "2024-01-01", end_date: endDate }
      ] } },
      evidenceLedger: ledgerFixture
    }));
  }
  assert.notEqual(keys[0], keys[1]);
  assert.equal(keys[1], keys[2]);
});

test("invalid no-fusion policy is rejected before any database write", async () => {
  const sql = makeSqlStub();
  const invalid = { ...ledgerFixture, fusion_policy: { ...ledgerFixture.fusion_policy, cavity_probability: 0.9 } };
  await assert.rejects(() => persistMultimodalEvidenceLedger(sql, {
    areaId: 17, identity: "aoi-hash",
    report: { temporal_design: { periods: [{ start_date: "2024-01-01", end_date: "2024-03-31" }] } },
    evidenceLedger: invalid
  }), /no-fusion scientific policy/);
  assert.equal(sql.calls.length, 0);
});
