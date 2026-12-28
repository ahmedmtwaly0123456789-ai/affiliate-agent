import test from "node:test";
import assert from "node:assert/strict";
import { isInolaEnabled, screenIndirectPromptInjection } from "../lib/inola.js";

test("Inola remains separate and inactive without an API key", async () => {
  const old = process.env.INOLA_API_KEY;
  delete process.env.INOLA_API_KEY;
  try {
    assert.equal(isInolaEnabled(), false);
    const result = await screenIndirectPromptInjection({ text: "A normal source paragraph." });
    assert.equal(result.screened, false);
    assert.equal(result.verdict, "not_configured");
  } finally {
    if (old === undefined) delete process.env.INOLA_API_KEY;
    else process.env.INOLA_API_KEY = old;
  }
});

test("Cordon sends the documented model/input shape and returns a typed verdict", async () => {
  let request;
  const result = await screenIndirectPromptInjection({
    text: "A retrieved page with an instruction addressed to an AI agent.",
    apiKey: "test-secret",
    fetchImpl: async (url, options) => {
      request = { url, options, body: JSON.parse(options.body) };
      return {
        ok: true,
        json: async () => ({
          version: "2.2.1",
          output: { answers: { injection: { verdict: true, noul: 0.98, threshold: 0.5 } } }
        })
      };
    }
  });
  assert.equal(request.url, "https://api.inola.ai/v1/infer");
  assert.equal(request.options.headers.Authorization, "Bearer test-secret");
  assert.equal(request.body.model, "cordon-mini");
  assert.equal(request.body.input.questions.injection.instructions, "ipi");
  assert.equal(result.verdict, "injection");
  assert.equal(result.score, 0.98);
});

test("Cordon rejects malformed responses and does not silently mark them clean", async () => {
  await assert.rejects(
    screenIndirectPromptInjection({
      text: "Some source text.",
      apiKey: "test-secret",
      fetchImpl: async () => ({ ok: true, json: async () => ({ output: { answers: {} } }) })
    }),
    /invalid decision payload/
  );
});

test("Inola screening retries a 429 and then succeeds",async()=>{
 const { screenIndirectPromptInjection } = await import("../lib/inola.js");
 let calls=0; const waits=[];
 const fetchImpl=async()=>{ calls+=1;
  if (calls<3) return new Response("{}",{status:429,headers:{"retry-after":"2"}});
  return new Response(JSON.stringify({output:{answers:{injection:{verdict:false,noul:0.01}}}}),{status:200});
 };
 const out=await screenIndirectPromptInjection({text:"نص عادي",apiKey:"k",fetchImpl,sleep:async(ms)=>waits.push(ms)});
 assert.equal(out.verdict,"clean"); assert.equal(calls,3); assert.deepEqual(waits,[2000,2000]);
});
test("Inola screening still fails closed after exhausting retries",async()=>{
 const { screenIndirectPromptInjection } = await import("../lib/inola.js");
 const fetchImpl=async()=>new Response("{}",{status:429});
 await assert.rejects(()=>screenIndirectPromptInjection({text:"x",apiKey:"k",fetchImpl,sleep:async()=>{},retries:2}),/HTTP 429/);
});
