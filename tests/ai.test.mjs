import test from "node:test";
import assert from "node:assert/strict";
import { classifyProviderFailure, getAiProviders, parseDiagnosticJson, shuffleProviders, isAiEnabled, quotaResetAt } from "../lib/ai.js";

const ENV_NAMES=["OPENAI_API_KEY","GROQ_API_KEY","DEEPSEEK_API_KEY","OPENROUTER_API_KEY","GEMINI_API_KEY","GEMINI_API_KEY_FALLBACK","ZAI_API_KEY","MIXLAYER_API_KEY","ITERACOMPUTE_API_KEY","VAAYA_API_KEY","SAMBANOVA_API_KEY","POLLINATIONS_API_KEY","INFERBASE_API_KEY","KIOSAPI_API_KEY","AIONLABS_API_KEY","BAZAARLINK_API_KEY","MOONSHOT_API_KEY","MOONSHOT_MODEL","NVIDIA_MODEL","SILICONFLOW_MODEL","CLOD_MODEL","AIHUBMIX_MODEL","RUNCRATE_MODEL","SYNAP402_MODEL","NVIDIA_API_KEY","SILICONFLOW_API_KEY","CLOD_API_KEY","AIHUBMIX_API_KEY","SYNAP402_API_KEY","SYNAP_API_KEY","RUNCRATE_API_KEY","INOLA_API_KEY","SILICONFLOW_MODEL","SYNAP402_MODEL","CLOD_MODEL","KIOSAPI_MODEL","RUNCRATE_MODEL","AIONLABS_MODEL","AIHUBMIX_MODEL"];

test("only configured AI providers with a model are eligible",()=>{
 const old=Object.fromEntries(ENV_NAMES.map(n=>[n,process.env[n]]));
 try {
  ENV_NAMES.forEach(n=>delete process.env[n]);
  assert.deepEqual(getAiProviders(),[]);
  assert.equal(isAiEnabled(),false);
  process.env.OPENAI_API_KEY="test";
  process.env.GROQ_API_KEY="test";
  process.env.GEMINI_API_KEY_FALLBACK="test";
  process.env.MIXLAYER_API_KEY="test";
  process.env.INOLA_API_KEY="test";
  const ids=getAiProviders().map(x=>x.id).sort();
  assert.deepEqual(ids,["gemini","groq","mixlayer","openai"]);
  assert.equal(ids.includes("inola"),false);
 } finally {
  ENV_NAMES.forEach(n=>old[n]===undefined?delete process.env[n]:process.env[n]=old[n]);
 }
});

test("provider shuffle preserves entries and supports deterministic tests",()=>{
 const input=[{id:"a"},{id:"b"},{id:"c"}];
 assert.deepEqual(shuffleProviders(input,()=>0).map(x=>x.id),["b","c","a"]);
 assert.deepEqual(shuffleProviders(input,()=>0.99).map(x=>x.id).sort(),["a","b","c"]);
 assert.deepEqual(input.map(x=>x.id),["a","b","c"]);
});

test("quota, credential, and transient failures are distinct",()=>{
 assert.equal(classifyProviderFailure(429),"quota_exhausted");
 assert.equal(classifyProviderFailure(402),"quota_exhausted");
 assert.equal(classifyProviderFailure(401),"configuration_error");
 assert.equal(classifyProviderFailure(403),"configuration_error");
 assert.equal(classifyProviderFailure(503),"provider_server_error");
 assert.equal(classifyProviderFailure(400),"request_error");
});

test("JSON parser accepts objects and fenced JSON only",()=>{
 assert.deepEqual(parseDiagnosticJson('{"ok":true}'),{ok:true});
 assert.deepEqual(parseDiagnosticJson('\u0060\u0060\u0060json\n{"ok":true}\n\u0060\u0060\u0060'),{ok:true});
 assert.equal(parseDiagnosticJson("not json"),null);
});

test("a provider that rejects temperature is retried once without it",async()=>{
 const keys=["ITERACOMPUTE_API_KEY"]; const old=process.env.ITERACOMPUTE_API_KEY; const realFetch=globalThis.fetch;
 const bodies=[];
 try {
  process.env.ITERACOMPUTE_API_KEY="k";
  globalThis.fetch=async(_u,init)=>{
   const body=JSON.parse(init.body); bodies.push(body);
   if ("temperature" in body) return new Response(JSON.stringify({error:{message:"temperature is disabled for this model."}}),{status:400});
   return new Response(JSON.stringify({choices:[{message:{content:"ok"}}]}),{status:200});
  };
  const { aiComplete } = await import("../lib/ai.js");
  const out=await aiComplete("s","u");
  assert.equal(out,"ok");
  assert.ok("temperature" in bodies[0] && !("temperature" in bodies[1]));
 } finally { globalThis.fetch=realFetch; old===undefined?delete process.env[keys[0]]:process.env[keys[0]]=old; }
});


test("a quota-exhausted primary is skipped and the next provider answers", async () => {
 const old=Object.fromEntries(ENV_NAMES.map(n=>[n,process.env[n]]));
 const oldDb=process.env.DATABASE_URL, realFetch=globalThis.fetch, realRandom=Math.random;
 let primaryCalls=0, fallbackCalls=0;
 try {
  ENV_NAMES.forEach(n=>delete process.env[n]);
  delete process.env.DATABASE_URL;
  process.env.OPENAI_API_KEY="test-openai";
  process.env.GROQ_API_KEY="test-groq";
  Math.random=()=>0.99; // stable order: OpenAI, then Groq
  globalThis.fetch=async(url)=>{
   if(String(url).includes("api.openai.com")) {
    primaryCalls++;
    return new Response(JSON.stringify({error:{message:"daily quota exhausted"}}),{status:429});
   }
   if(String(url).includes("api.groq.com")) {
    fallbackCalls++;
    return new Response(JSON.stringify({choices:[{message:{content:"fallback-ok"}}]}),{status:200});
   }
   throw new Error("Unexpected provider endpoint");
  };
  const { aiComplete }=await import("../lib/ai.js");
  assert.equal(await aiComplete("system","user"),"fallback-ok");
  assert.equal(await aiComplete("system","user"),"fallback-ok");
  assert.equal(primaryCalls,1,"the exhausted provider must be skipped on the next request");
  assert.equal(fallbackCalls,2,"the next configured provider must serve both requests");
 } finally {
  globalThis.fetch=realFetch;
  Math.random=realRandom;
  ENV_NAMES.forEach(n=>old[n]===undefined?delete process.env[n]:process.env[n]=old[n]);
  oldDb===undefined?delete process.env.DATABASE_URL:process.env.DATABASE_URL=oldDb;
 }
});


test("successful provider health check clears a stale quota cooldown", async () => {
 const oldKey=process.env.NVIDIA_API_KEY, oldModel=process.env.NVIDIA_MODEL, oldDb=process.env.DATABASE_URL;
 const realFetch=globalThis.fetch;
 let calls=0;
 try {
  process.env.NVIDIA_API_KEY="test-nvidia-key";
  process.env.NVIDIA_MODEL="meta/llama-3.1-8b-instruct";
  delete process.env.DATABASE_URL;
  globalThis.fetch=async () => {
   calls += 1;
   if (calls === 1) return new Response(JSON.stringify({error:{message:"daily quota exhausted"}}),{status:429});
   const content = calls === 2 ? JSON.stringify({ready:true}) : "recovered";
   return new Response(JSON.stringify({choices:[{message:{content}}]}),{status:200});
  };
  const { aiComplete, testAiProvider } = await import("../lib/ai.js");
  assert.equal(await aiComplete("system","user"), null);
  assert.equal((await testAiProvider("nvidia")).status, "success");
  assert.equal(await aiComplete("system","user"), "recovered");
  assert.equal(calls, 3, "health success must re-enable the provider for normal inference");
 } finally {
  globalThis.fetch=realFetch;
  oldKey===undefined?delete process.env.NVIDIA_API_KEY:process.env.NVIDIA_API_KEY=oldKey;
  oldModel===undefined?delete process.env.NVIDIA_MODEL:process.env.NVIDIA_MODEL=oldModel;
  oldDb===undefined?delete process.env.DATABASE_URL:process.env.DATABASE_URL=oldDb;
 }
});


test("invalid JSON provider is quarantined for structured tasks but remains available for text", async () => {
 const oldKey=process.env.NVIDIA_API_KEY, oldModel=process.env.NVIDIA_MODEL, oldDb=process.env.DATABASE_URL;
 const realFetch=globalThis.fetch;
 let calls=0;
 try {
  process.env.NVIDIA_API_KEY="test-nvidia-key";
  process.env.NVIDIA_MODEL="meta/llama-3.1-8b-instruct";
  delete process.env.DATABASE_URL;
  globalThis.fetch=async () => {
   calls += 1;
   const content = calls === 1 ? "not valid json" : "text response works";
   return new Response(JSON.stringify({choices:[{message:{content}}]}),{status:200});
  };
  const { aiComplete, aiJsonWithDiagnostics, testAiProvider } = await import("../lib/ai.js");
  const health = await testAiProvider("nvidia");
  assert.equal(health.status, "invalid_json");
  assert.equal(health.jsonStatus, "unsupported_or_invalid");
  assert.equal(await aiComplete("system","user"), "text response works");
  const structured = await aiJsonWithDiagnostics("system","user");
  assert.equal(structured.value, null);
  assert.equal(calls, 2, "structured inference must skip a provider known to return invalid JSON");
 } finally {
  globalThis.fetch=realFetch;
  oldKey===undefined?delete process.env.NVIDIA_API_KEY:process.env.NVIDIA_API_KEY=oldKey;
  oldModel===undefined?delete process.env.NVIDIA_MODEL:process.env.NVIDIA_MODEL=oldModel;
  oldDb===undefined?delete process.env.DATABASE_URL:process.env.DATABASE_URL=oldDb;
 }
});


test("structured inference falls back after a provider returns invalid JSON", async () => {
 const names=["OPENROUTER_API_KEY","OPENROUTER_MODEL","POLLINATIONS_API_KEY","POLLINATIONS_MODEL"];
 const old=Object.fromEntries(names.map(n=>[n,process.env[n]]));
 const oldDb=process.env.DATABASE_URL, realFetch=globalThis.fetch, realRandom=Math.random;
 let pollinationsCalls=0, openrouterCalls=0;
 try {
  names.forEach(n=>delete process.env[n]);
  delete process.env.DATABASE_URL;
  process.env.OPENROUTER_API_KEY="test-openrouter";
  process.env.OPENROUTER_MODEL="openai/gpt-4o-mini";
  process.env.POLLINATIONS_API_KEY="test-pollinations";
  process.env.POLLINATIONS_MODEL="openai/gpt-5.4-nano";
  Math.random=()=>0; // Pollinations first, then OpenRouter.
  globalThis.fetch=async(url)=>{
   if(String(url).includes("gen.pollinations.ai")) {
    pollinationsCalls++;
    return new Response(JSON.stringify({choices:[{message:{content:"not json"}}]}),{status:200});
   }
   if(String(url).includes("openrouter.ai")) {
    openrouterCalls++;
    return new Response(JSON.stringify({choices:[{message:{content:JSON.stringify({ready:true})}}]}),{status:200});
   }
   throw new Error("Unexpected provider endpoint");
  };
  const { aiJsonWithDiagnostics } = await import("../lib/ai.js");
  const first=await aiJsonWithDiagnostics("system","user");
  assert.deepEqual(first.value,{ready:true});
  const second=await aiJsonWithDiagnostics("system","user");
  assert.deepEqual(second.value,{ready:true});
  assert.equal(pollinationsCalls,1,"invalid JSON provider should be quarantined for structured calls");
  assert.equal(openrouterCalls,2,"healthy structured fallback should answer both requests");
 } finally {
  globalThis.fetch=realFetch;
  Math.random=realRandom;
  names.forEach(n=>old[n]===undefined?delete process.env[n]:process.env[n]=old[n]);
  oldDb===undefined?delete process.env.DATABASE_URL:process.env.DATABASE_URL=oldDb;
 }
});


test("provider cooldown cache reconciles rows cleared by another worker", async () => {
 const { reconcileProviderCooldownStates } = await import("../lib/ai.js");
 const now=Date.now();
 const states=new Map([
  ["openrouter",{until:now+86400000,disabled:false,reason:"quota_exhausted",persisted:true}],
  ["pollinations",{until:now+3600000,disabled:false,reason:"invalid_json",persisted:true}],
  ["nvidia",{until:now+60000,disabled:false,reason:"quota_exhausted",persisted:false}],
  ["gemini",{until:Infinity,disabled:true,persisted:false}]
 ]);
 const rows=[
  {provider_id:"pollinations",cooldown_until:new Date(now+1800000).toISOString(),reason:"invalid_json"},
  {provider_id:"openai",cooldown_until:new Date(now+300000).toISOString(),reason:"quota_exhausted"}
 ];
 reconcileProviderCooldownStates(states,rows,now);
 assert.equal(states.has("openrouter"),false,"a persisted cooldown deleted by a health check must be removed from memory");
 assert.equal(states.get("pollinations").until,now+3600000,"a longer in-memory cooldown must not be shortened");
 assert.equal(states.get("pollinations").reason,"invalid_json");
 assert.equal(states.get("nvidia").persisted,false,"local state is preserved when a DB write failed");
 assert.equal(states.get("gemini").disabled,true,"non-persisted model-disable state is preserved");
 assert.equal(states.get("openai").persisted,true,"new DB cooldown rows are loaded");
});


test("daily provider quota messages cool down until the actual UTC reset", () => {
 const now = Date.parse("2026-12-29T15:28:00.000Z");
 const response = { headers: { get: () => null } };
 const until = quotaResetAt(response,
  "Free plan limit: 50 requests per UTC day. It resets at 00:00 UTC.", now);
 assert.equal(until, Date.parse("2026-12-30T00:00:05.000Z"));
});

test("daily quota wording without a clock resets at the next UTC midnight", () => {
 const now = Date.parse("2026-12-29T23:59:50.000Z");
 const response = { headers: { get: () => null } };
 const until = quotaResetAt(response, "Daily quota exhausted", now);
 assert.equal(until, Date.parse("2026-12-30T00:00:05.000Z"));
});

test("short rate limits still use their short retry window", () => {
 const now = Date.parse("2026-12-29T15:28:00.000Z");
 const response = { headers: { get: () => null } };
 const until = quotaResetAt(response, "Rate limit exceeded per minute", now);
 assert.equal(until, now + 65_000);
});
