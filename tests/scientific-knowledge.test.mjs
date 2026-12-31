import test from "node:test";
import assert from "node:assert/strict";
import { searchScientificKnowledge, scientificKnowledgeStats } from "../lib/scientific-knowledge.js";

test("scientific knowledge registry exposes a non-empty, versioned corpus", () => {
  const stats = scientificKnowledgeStats();
  assert.ok(stats.total_records >= 37);
  assert.ok(stats.total_chunks >= 150);
  assert.ok(stats.schema_version);
  assert.ok(stats.policy.retrieval_augmented_reference);
  assert.equal(stats.policy.no_automatic_weight_training, true);
});

test("retrieval ranks desert SAR penetration studies for relevant queries", () => {
  const result = searchScientificKnowledge("L-band desert radar penetration depth", {limit:6});
  assert.equal(result.ok, true);
  assert.ok(result.results.length > 0);
  assert.ok(result.results.some(r => r.id === "zhu-2023-kufra-ml"));
  assert.ok(result.results.every(r => r.url || r.doi));
  assert.ok(result.knowledge_context.includes("Citation:"));
});

test("retrieval exposes Egypt-specific Farafra evidence and its limits", () => {
  const result = searchScientificKnowledge("Farafra Egypt ALOS PALSAR buried geological structures", {limit:8});
  const farafra = result.results.find(r => r.id === "mansour-2024-farafra");
  assert.ok(farafra);
  assert.ok(farafra.limitations.some(x => x.includes("20–25 m")));
  assert.equal(farafra.training_use, "retrieval_only_no_direct_supervised_labels");
});

test("ground and airborne studies are explicitly marked as context only", () => {
  const result = searchScientificKnowledge("controlled laboratory SAR penetration clay sand", {limit:8});
  const lab = result.results.find(r => r.id === "liu-2026-controlled-ls-penetration");
  assert.ok(lab);
  assert.equal(lab.operational_satellite_evidence, false);
  assert.equal(lab.use_class, "physics_or_validation_context_only");
});

test("empty query and result limits are handled safely", () => {
  assert.equal(searchScientificKnowledge("   ").ok, false);
  assert.equal(searchScientificKnowledge("radar", {limit:100}).results.length <= 12, true);
});
