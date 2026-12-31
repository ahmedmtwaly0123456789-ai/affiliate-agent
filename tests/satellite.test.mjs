import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

test("satellite model registry has candidates and blocks self-labeling", () => {
  const registry = JSON.parse(fs.readFileSync(new URL("../satellite/models/registry.json", import.meta.url), "utf8"));
  assert.ok(registry.models.length >= 3);
  assert.equal(registry.policy.no_self_labeling, true);
  assert.ok(registry.models.every((model) => ["candidate", "feature_extractor_implemented_not_run", "feature_extractor_and_hls_qa_adapter_implemented_not_run", "pretrained_loader_and_temporal_coordinates_fixed_smoke_test_pending"].includes(model.status)));
  const prithvi = registry.models.find((model) => model.id === "prithvi-eo-2.0-tiny-tl");
  assert.ok(prithvi.input_requirements.includes("Fmask"));
  assert.ok(prithvi.notes.includes("S30"));
});

test("database schema creates isolated research namespace", () => {
  const schema = fs.readFileSync(new URL("../db/satellite/schema.sql", import.meta.url), "utf8");
  assert.match(schema, /CREATE SCHEMA IF NOT EXISTS satellite_research/);
  assert.match(schema, /reference_samples/);
  assert.match(schema, /evaluations/);
  assert.doesNotMatch(schema, /DROP SCHEMA|DROP DATABASE/i);
});
