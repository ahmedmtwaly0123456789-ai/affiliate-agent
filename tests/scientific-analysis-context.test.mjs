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

test("analysis context retrieves cited scientific references and explicit limitations", () => {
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
});

test("ground and laboratory references remain context-only in analysis context", () => {
  const result = buildScientificAnalysisContext({
    question: "controlled laboratory SAR penetration in clay and sand"
  });
  const lab = result.references.find(item => item.id === "liu-2026-controlled-ls-penetration");
  if (lab) assert.equal(lab.operational_satellite_evidence, false);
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
});
