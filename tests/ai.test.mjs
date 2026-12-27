import test from "node:test";
import assert from "node:assert/strict";
import { classifyProviderFailure, getAiProviders, parseDiagnosticJson, shuffleProviders } from "../lib/ai.js";

test("only configured AI providers are eligible",()=>{
 const names=["OPENAI_API_KEY","GROQ_API_KEY","DEEPSEEK_API_KEY","OPENROUTER_API_KEY","GEMINI_API_KEY","GEMINI_API_KEY_FALLBACK","ZAI_API_KEY"];
 const old=Object.fromEntries(names.map(n=>[n,process.env[n]]));
 try {
  names.forEach(n=>delete process.env[n]);
  assert.deepEqual(getAiProviders(),[]);
  process.env.OPENAI_API_KEY="test"; process.env.GROQ_API_KEY="test"; process.env.GEMINI_API_KEY_FALLBACK="test";
  assert.deepEqual(getAiProviders().map(x=>x.id).sort(),["gemini","groq","openai"]);
 } finally { names.forEach(n=>old[n]===undefined?delete process.env[n]:process.env[n]=old[n]); }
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
 assert.deepEqual(parseDiagnosticJson('```json\n{"ok":true}\n```'),{ok:true});
 assert.equal(parseDiagnosticJson("not json"),null);
});
