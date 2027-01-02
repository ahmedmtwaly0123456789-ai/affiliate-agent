import test from "node:test";
import assert from "node:assert/strict";
import { runScientificAnalysis } from "../lib/scientific-analysis-agent.js";

const originalEnabled = process.env.SATELLITE_AI_ENABLED;
const originalSecret = process.env.ADMIN_SECRET;

test("AI analysis is disabled by default", async () => {
  delete process.env.SATELLITE_AI_ENABLED;
  await assert.rejects(
    runScientificAnalysis({ question: "radar cavity" }, {}),
    error => error.statusCode === 503
  );
});

test("AI analysis requires explicit external-processing consent", async () => {
  process.env.SATELLITE_AI_ENABLED = "true";
  process.env.ADMIN_SECRET = "test-secret";
  await assert.rejects(
    runScientificAnalysis({ question: "radar cavity" }, { "x-admin-secret": "test-secret", "x-vercel-oidc-token": "test-token" }),
    error => error.statusCode === 400
  );
});

test("AI analysis requires administrator authorization", async () => {
  process.env.SATELLITE_AI_ENABLED = "true";
  process.env.ADMIN_SECRET = "test-secret";
  await assert.rejects(
    runScientificAnalysis({ question: "radar cavity", allow_external_model_processing: true }, { "x-vercel-oidc-token": "test-token" }),
    error => error.statusCode === 401
  );
});

test("AI analysis redacts coordinate pairs and returns cited context without leaking credentials", async () => {
  process.env.SATELLITE_AI_ENABLED = "true";
  process.env.ADMIN_SECRET = "test-secret";
  let captured;
  const fakeFetch = async (url, options) => {
    captured = { url, options, body: JSON.parse(options.body) };
    return {
      ok: true,
      status: 200,
      async json() {
        return { choices: [{ message: { content: "Candidate indirect anomaly is not established. [mccauley-1982-sir-a]" } }] };
      }
    };
  };
  const result = await runScientificAnalysis({
    question: "Can satellite radar identify buried features near 30.0444, 31.2357?",
    study_context: "Egypt; lat=30.0444 lon=31.2357",
    observation_summary: "Pixel anomaly at 30.0444, 31.2357",
    allow_external_model_processing: true
  }, {
    "x-admin-secret": "test-secret",
    "x-vercel-oidc-token": "temporary-test-oidc"
  }, fakeFetch);

  assert.equal(result.ok, true);
  assert.equal(result.model, "nvidia/nemotron-3.5-lightning-free");
  assert.ok(result.references.length > 0);
  assert.equal(result.privacy.coordinates_redacted_before_provider_request, true);
  assert.ok(!captured.body.messages[1].content.includes("30.0444"));
  assert.ok(!captured.body.messages[1].content.includes("31.2357"));
  assert.ok(!JSON.stringify(captured.body).includes("test-secret"));
  assert.equal(captured.options.headers.Authorization, "Bearer temporary-test-oidc");
});

test("AI analysis reports provider rate limiting without exposing provider payloads", async () => {
  process.env.SATELLITE_AI_ENABLED = "true";
  process.env.ADMIN_SECRET = "test-secret";
  const fakeFetch = async () => ({ ok: false, status: 429 });
  await assert.rejects(
    runScientificAnalysis({ question: "satellite radar", allow_external_model_processing: true },
      { "x-admin-secret": "test-secret", "x-vercel-oidc-token": "temporary-test-oidc" }, fakeFetch),
    error => error.statusCode === 429
  );
});

test.after(() => {
  if (originalEnabled === undefined) delete process.env.SATELLITE_AI_ENABLED;
  else process.env.SATELLITE_AI_ENABLED = originalEnabled;
  if (originalSecret === undefined) delete process.env.ADMIN_SECRET;
  else process.env.ADMIN_SECRET = originalSecret;
});


test("RAG gate blocks unrelated incidental matches before external provider invocation", async () => {
  process.env.SATELLITE_AI_ENABLED = "true";
  process.env.ADMIN_SECRET = "test-secret";
  let providerCalls = 0;
  const fakeFetch = async () => {
    providerCalls++;
    return { ok: true, status: 200, async json() { return { choices: [{ message: { content: "unsupported" } }] }; } };
  };
  for (const question of ["Can I use a seismograph or not?", "Can a seismograph produce data?"]) {
    await assert.rejects(
      runScientificAnalysis({ question, allow_external_model_processing: true },
        { "x-admin-secret": "test-secret", "x-vercel-oidc-token": "temporary-test-oidc" }, fakeFetch),
      error => error instanceof RangeError && /RAG evidence gate/.test(error.message)
    );
  }
  assert.equal(providerCalls, 0);
});
