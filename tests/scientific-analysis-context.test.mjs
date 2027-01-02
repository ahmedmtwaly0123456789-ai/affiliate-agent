import test from "node:test";
import assert from "node:assert/strict";
import { buildScientificAnalysisContext } from "../lib/scientific-analysis-context.js";
import handler from "../lib/api-handler.js";

function invoke(body) {
  const res = {
    headers: {},
    setHeader(name, value) { this.headers[name] = value; },
    end(value) { this.body = value; }
  };
  return handler({ method: "POST", url: "/api/satellite/analysis/context", body }, res)
    .then(() => ({ status: res.statusCode, body: JSON.parse(res.body) }));
}

test("analysis context retrieves cited study findings and explicit limitations", () => {
  const result = buildScientificAnalysisContext({
    question: "Can L-band satellite radar identify a small buried cavity in desert terrain?",
    study_context: "Egypt, target area 100 square metres, desired depth 25 metres",
    observation_summary: "Hypothetical study context only; no satellite scene has been processed."
  });
  assert.equal(result.ok, true);
  assert.equal(result.ready_for_model, false);
  assert.ok(result.references.length > 0);
  assert.ok(result.analysis_instructions.includes("Do not estimate or claim cavity depth"));
  assert.ok(result.analysis_instructions.includes("not observable with available satellite data"));
  assert.ok(result.references.every(item => item.id && item.title && item.limitations));
  assert.ok(result.evidence_context.includes("scientific_content="));
  assert.ok(result.references.some(item => item.abstract_summary || item.result));
});

test("ground and laboratory references remain context-only in analysis context", () => {
  const result = buildScientificAnalysisContext({
    question: "controlled laboratory SAR penetration in clay and sand"
  });
  const lab = result.references.find(item => item.id === "liu-2026-controlled-ls-penetration");
  assert.ok(lab, "the laboratory study must remain available as physics context");
  assert.equal(lab.operational_satellite_evidence, false);
});

test("aerial-only reviews are not counted as operational satellite evidence", () => {
  const result = buildScientificAnalysisContext({
    question: "aerial remote sensing archaeology review"
  });
  const aerialReview = result.references.find(item => item.id === "kaimaris-2024-aerial-archaeology-review");
  assert.ok(aerialReview, "the aerial review must remain available as context");
  assert.equal(aerialReview.operational_satellite_evidence, false);
  assert.equal(aerialReview.use_class, "physics_or_validation_context_only");
});

test("explicit spaceborne contributions remain distinguishable in mixed-platform studies", () => {
  const result = buildScientificAnalysisContext({
    question: "WorldView satellite multispectral UAV buried archaeology"
  });
  const mixedStudy = result.references.find(item => item.id === "calleja-2018-buried-archaeology");
  assert.ok(mixedStudy, "the mixed-platform study must remain retrievable");
  assert.equal(mixedStudy.operational_satellite_evidence, true);
  assert.match(mixedStudy.platform, /spaceborne/i);
  assert.match(mixedStudy.limitations.join(" "), /UAV/i);
});

test("RAG evidence gate blocks unsearchable queries and searchable queries with no cited evidence", () => {
  assert.throws(() => buildScientificAnalysisContext({ question: "???" }), /searchable scientific term/);
  assert.throws(() => buildScientificAnalysisContext({ question: "zzzzzzzzzz" }), /RAG evidence gate/);
});

test("analysis context validates required fields and bounded input", () => {
  assert.throws(() => buildScientificAnalysisContext({ question: " " }), /required/);
  assert.throws(() => buildScientificAnalysisContext({ question: "x".repeat(501) }), /500 characters/);
  assert.throws(() => buildScientificAnalysisContext({ question: "radar", limit: 99 }), /limit/);
});

test("analysis context API returns a prompt package without claiming an AI run", async () => {
  const response = await invoke({ question: "Farafra Egypt satellite radar evidence" });
  assert.equal(response.status, 200);
  assert.equal(response.body.ok, true);
  assert.equal(response.body.ready_for_model, false);
  assert.ok(response.body.analysis_instructions);
  assert.ok(response.body.references.length > 0);
});

test("analysis context API rejects invalid payloads", async () => {
  const response = await invoke({ question: "" });
  assert.equal(response.status, 400);
  const unsearchable = await invoke({ question: "???" });
  assert.equal(unsearchable.status, 400);
  const noEvidence = await invoke({ question: "zzzzzzzzzz" });
  assert.equal(noEvidence.status, 400);
  assert.match(noEvidence.body.error, /RAG evidence gate/);
});


test("analysis instructions explicitly classify literature reviews as synthesis evidence", () => {
  const result = buildScientificAnalysisContext({ question: "PRISMA systematic review karst remote sensing 56 studies", limit: 12 });
  assert.equal(result.ok, true);
  const review = result.references.find(r => r.id === "karim-2026-systematic-karst-remote-sensing-review");
  assert.ok(review);
  assert.equal(review.evidence_class, "review");
  assert.equal(review.operational_satellite_evidence, false);
  assert.match(result.analysis_instructions, /literature reviews or syntheses/i);
  assert.match(result.analysis_instructions, /only permitted scientific evidence/i);
  assert.match(result.analysis_instructions, /block the proposed scientific action or recommendation/i);
  assert.match(result.analysis_instructions, /review\/synthesis findings/i);
});


test("RAG relevance gate rejects incidental English question-word matches", () => {
  assert.throws(
    () => buildScientificAnalysisContext({ question: "Can I use a seismograph?" }),
    /RAG evidence gate/
  );
});

test("global residential RAG records remain retrievable through substantive terms", () => {
  const result = buildScientificAnalysisContext({
    question: "GlobalBuildingAtlas building polygons PlanetScope satellite"
  });
  assert.ok(result.references.some(item => item.id === "zhu-2025-globalbuildingatlas"));
});

test("accented sensor names and partial compound terms preserve global retrieval", async () => {
  const { searchScientificKnowledge } = await import("../lib/scientific-knowledge.js");
  const pleiades = searchScientificKnowledge("Pléiades", { limit: 12 });
  assert.ok(pleiades.results.some(r => /pleiades/i.test([r.sensor,r.title,r.abstract_summary].join(" "))));
  const land = searchScientificKnowledge("land classification", { limit: 12 });
  assert.ok(land.results.some(r => r.id === "zhong-2023-global-urban-landuse-227-cities"));
});


test("question-matched evidence survives unrelated study context and result limiting", () => {
  const result = buildScientificAnalysisContext({
    question: "What is GlobalBuildingAtlas?",
    study_context: "Unrelated urban residential land use in Cairo and Sentinel-1 deformation",
    limit: 1
  });
  assert.ok(result.references.some(item => item.id === "zhu-2025-globalbuildingatlas"));
});

test("incidental negation and generic data words cannot satisfy the evidence gate", () => {
  for (const question of [
    "Can I use a seismograph or not?",
    "Can a seismograph produce data?",
    "Can I use a seismograph for information?"
  ]) {
    assert.throws(() => buildScientificAnalysisContext({ question }), /RAG evidence gate/);
  }
});

test("Arabic scientific terms are preserved while Arabic question scaffolding is ignored", () => {
  assert.throws(() => buildScientificAnalysisContext({ question: "هل يمكن استخدام جهاز سيزموجراف؟" }), /RAG evidence gate/);
  const result = buildScientificAnalysisContext({ question: "رادار الأقمار الصناعية SAR" });
  assert.ok(result.references.length > 0);
});


test("named dataset evidence is retained when generic method terms are also present", () => {
  const result = buildScientificAnalysisContext({
    question: "What is GlobalBuildingAtlas and how does it predict building height?",
    limit: 1
  });
  assert.equal(result.references[0]?.id, "zhu-2025-globalbuildingatlas");
});


test("background dataset aliases cannot outrank the source named in the question", () => {
  const result = buildScientificAnalysisContext({
    question: "How does GLAMOUR estimate global building morphology?",
    study_context: "Compare against GlobalBuildingAtlas.",
    limit: 1
  });
  assert.equal(result.references[0]?.id, "glamour-2024-global-building-morphology");
});

test("acronym-only named source questions retrieve an overview citation", () => {
  const result = buildScientificAnalysisContext({ question: "What is GBA?", limit: 1 });
  assert.equal(result.references[0]?.id, "zhu-2025-globalbuildingatlas");
});
