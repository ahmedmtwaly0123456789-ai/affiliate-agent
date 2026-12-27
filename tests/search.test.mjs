import test from "node:test";
import assert from "node:assert/strict";
import { webSearch, searchProvidersConfigured } from "../lib/websearch.js";
import { classifyProviderFailure } from "../lib/ai.js";

test("dedicated search API is used first and parsed", async () => {
  const realFetch = globalThis.fetch;
  process.env.SERPER_API_KEY = "test-key";
  let calls = 0;
  globalThis.fetch = async (url, init) => {
    calls += 1;
    assert.match(String(url), /serper\.dev/);
    assert.equal(init.headers["X-API-KEY"], "test-key");
    assert.equal(JSON.parse(init.body).gl, "eg");
    return new Response(JSON.stringify({ organic: [{ title: "منهج الرياضيات", link: "https://moe.gov.eg/x", snippet: "وحدات" }] }), { status: 200 });
  };
  try {
    assert.deepEqual(searchProvidersConfigured(), ["serper"]);
    const r = await webSearch("منهج الرياضيات", { limit: 3 });
    assert.equal(r[0].url, "https://moe.gov.eg/x");
    assert.equal(calls, 1);
  } finally {
    globalThis.fetch = realFetch;
    delete process.env.SERPER_API_KEY;
  }
});

test("quota error cools the search provider down; retired model (404) disables an AI provider", async () => {
  const realFetch = globalThis.fetch;
  process.env.TAVILY_API_KEY = "k";
  let tavilyCalls = 0;
  globalThis.fetch = async (url) => {
    if (String(url).includes("tavily")) { tavilyCalls += 1; return new Response("{}", { status: 429 }); }
    return new Response("", { status: 500 });
  };
  try {
    await webSearch("اختبار", { limit: 2 });
    await webSearch("اختبار", { limit: 2 });
    assert.equal(tavilyCalls, 1, "second search skips the exhausted provider");
  } finally {
    globalThis.fetch = realFetch;
    delete process.env.TAVILY_API_KEY;
  }
  assert.equal(classifyProviderFailure(404), "configuration_error");
  assert.equal(classifyProviderFailure(429), "quota_exhausted");
});
