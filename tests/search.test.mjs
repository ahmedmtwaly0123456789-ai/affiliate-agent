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

import { pickModel } from "../lib/ai.js";
test("model discovery prefers current chat models and skips non-chat ones", () => {
  assert.equal(pickModel(["whisper-large-v3", "llama-guard-4", "llama-3.1-8b-instant", "llama-3.3-70b-versatile"], "groq"), "llama-3.3-70b-versatile");
  assert.equal(pickModel(["text-embedding-3", "gpt-4o", "gpt-4o-mini"], "openai"), "gpt-4o-mini");
  assert.equal(pickModel(["gemini-x-flash-lite", "gemini-x-flash", "gemini-x-pro"], "gemini"), "gemini-x-flash");
  assert.equal(pickModel(["whisper"], "groq"), null);
});

test("a retired model (404) is replaced by a discovered one and the call succeeds", async () => {
  const realFetch = globalThis.fetch;
  process.env.GROQ_API_KEY = "gk";
  const { aiComplete } = await import("../lib/ai.js");
  const seen = [];
  globalThis.fetch = async (url, init) => {
    const u = String(url);
    seen.push(u);
    if (u.endsWith("/models")) return new Response(JSON.stringify({ data: [{ id: "whisper-x" }, { id: "llama-4-scout" }] }), { status: 200 });
    const model = JSON.parse(init.body).model;
    if (model === "llama-3.3-70b-versatile") return new Response(JSON.stringify({ error: { message: "model does not exist" } }), { status: 404 });
    return new Response(JSON.stringify({ choices: [{ message: { content: "مرحبا" } }] }), { status: 200 });
  };
  try {
    assert.equal(await aiComplete("s", "u"), "مرحبا");
    assert.ok(seen.some((u) => u.endsWith("/models")));
  } finally {
    globalThis.fetch = realFetch;
    delete process.env.GROQ_API_KEY;
  }
});

import { mergeOutlines, windowAround } from "../lib/pipeline.js";
test("consensus outline keeps only units that several independent domains agree on", () => {
  const out = mergeOutlines([
    { host: "a.com", units: [{ title: "الوحدة الأولى: الأعداد الصحيحة", lessons: ["جمع الأعداد الصحيحة", "طرح الأعداد الصحيحة"] }, { title: "إعلان", lessons: [] }] },
    { host: "b.com", units: [{ title: "الأعداد الصحيحة", lessons: ["جمع الأعداد الصحيحة"] }] },
    { host: "c.com", units: [{ title: "الكسور العادية", lessons: ["مقارنة الكسور"] }] }
  ]);
  assert.equal(out.length, 1, "الكسور appears on one domain only");
  assert.equal(out[0].support, 2);
  assert.deepEqual(out[0].lessons.map((l) => l.support), [2], "lesson seen once is dropped");
  const trusted = mergeOutlines([{ host: "moe.gov.eg", units: [{ title: "الهندسة", lessons: [] }] }], { trustedHosts: ["moe.gov.eg"] });
  assert.equal(trusted.length, 1);
});

test("windowAround centres on the unit title", () => {
  const text = "ا".repeat(6000) + " وحدة الكسور العادية والمقارنة " + "ب".repeat(6000);
  assert.ok(windowAround(text, "الكسور العادية", 1500).includes("الكسور"));
});

test("short rate-limit 429 recovers quickly instead of disabling the provider for a day", async () => {
  const realFetch = globalThis.fetch;
  process.env.DEEPSEEK_API_KEY = "dk";
  const { aiComplete } = await import("../lib/ai.js");
  let calls = 0;
  globalThis.fetch = async () => {
    calls += 1;
    if (calls === 1) return new Response(JSON.stringify({ error: { message: "Rate limit reached: tokens per minute" } }), { status: 429, headers: { "retry-after": "1" } });
    return new Response(JSON.stringify({ choices: [{ message: { content: "تم" } }] }), { status: 200 });
  };
  try {
    assert.equal(await aiComplete("s", "u"), null, "first call fails (single provider)");
    assert.equal(await aiComplete("s", "u"), "تم", "after the 1s cooldown the provider is used again");
  } finally {
    globalThis.fetch = realFetch;
    delete process.env.DEEPSEEK_API_KEY;
  }
});

import { aiOutageCount, resetAiOutage, aiAvailableNow } from "../lib/ai.js";
test("an unanswerable AI request is counted as an outage and availability reflects cooldowns", async () => {
  const realFetch = globalThis.fetch;
  process.env.OPENAI_API_KEY = "ok";
  const { aiJsonWithDiagnostics } = await import("../lib/ai.js");
  globalThis.fetch = async () => new Response(JSON.stringify({ error: { message: "You have no credits remaining" } }), { status: 429 });
  try {
    resetAiOutage();
    const r = await aiJsonWithDiagnostics("s", "u");
    assert.equal(r.value, null);
    assert.equal(aiOutageCount(), 1);
    assert.equal(aiAvailableNow(), false, "provider is cooling down for the day");
  } finally {
    globalThis.fetch = realFetch;
    delete process.env.OPENAI_API_KEY;
  }
});
