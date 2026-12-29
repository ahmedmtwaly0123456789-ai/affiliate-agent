/**
 * Smart Tutor multi-provider AI router.
 * Each request uses a randomized provider order and falls back safely.
 * 429/402 quota and 401/403 configuration failures cool providers down across serverless instances.
 */
import { databaseQuery, queryRows } from "./database.js";
const DAY_MS = 86400000;
const states = new Map();
let persistedCooldownCacheAt = 0;
let outages = 0;

/** Quota state is persisted in Neon so Vercel cold starts do not retry exhausted providers. */
/** Reconcile persisted cooldown rows with the in-memory cache across concurrent workers. */
export function reconcileProviderCooldownStates(stateMap, rows, now = Date.now()) {
  const persisted = new Map();
  for (const row of rows || []) {
    const providerId = String(row.provider_id || "");
    const until = new Date(row.cooldown_until).getTime();
    if (providerId && Number.isFinite(until) && until > now) {
      persisted.set(providerId, { until, reason: row.reason || "quota_exhausted" });
    }
  }

  for (const [providerId, current] of stateMap.entries()) {
    if (!current.persisted) continue; // Keep cooldowns created locally when the DB write failed.
    const row = persisted.get(providerId);
    if (!row) {
      stateMap.delete(providerId); // Another worker/health check cleared the persisted cooldown.
      continue;
    }
    if (!current.disabled) {
      stateMap.set(providerId, {
        ...current,
        until: Math.max(current.until || 0, row.until),
        reason: row.until >= (current.until || 0) ? row.reason : current.reason,
        persisted: true
      });
    }
    persisted.delete(providerId);
  }

  for (const [providerId, row] of persisted) {
    const current = stateMap.get(providerId);
    if (!current || (!current.disabled && row.until > (current.until || 0))) {
      stateMap.set(providerId, { until: row.until, disabled: false, reason: row.reason, persisted: true });
    }
  }
  return stateMap;
}

async function loadPersistedCooldowns() {
  if (!process.env.DATABASE_URL || Date.now() - persistedCooldownCacheAt < 20_000) return;
  try {
    const rows = queryRows(await databaseQuery(
      "SELECT provider_id, cooldown_until, reason FROM ai_provider_cooldowns WHERE cooldown_until > NOW()"
    ));
    reconcileProviderCooldownStates(states, rows);
    persistedCooldownCacheAt = Date.now();
  } catch (error) {
    // Keep inference available if the optional quota-state table is not migrated yet.
    console.warn("Provider quota state could not be loaded:", String(error?.message || error).slice(0, 120));
  }
}

async function persistQuotaCooldown(providerId, until, reason = "quota_exhausted") {
  states.set(providerId, { until, disabled: false, reason, persisted: false });
  if (!process.env.DATABASE_URL) return;
  try {
    await databaseQuery(
      `INSERT INTO ai_provider_cooldowns (provider_id, cooldown_until, reason, updated_at)
       VALUES ($1, TO_TIMESTAMP($2 / 1000.0), $3, NOW())
       ON CONFLICT (provider_id) DO UPDATE SET
         cooldown_until = GREATEST(ai_provider_cooldowns.cooldown_until, EXCLUDED.cooldown_until),
         reason = EXCLUDED.reason, updated_at = NOW()`,
      [providerId, until, reason]
    );
    const current = states.get(providerId);
    if (current) current.persisted = true;
    persistedCooldownCacheAt = 0;
  } catch (error) {
    console.warn("Provider quota state could not be saved:", String(error?.message || error).slice(0, 120));
  }
}

/** A successful direct health check proves the provider recovered; clear stale quota state. */
async function clearProviderCooldown(providerId, force = false) {
  const hadState = states.delete(providerId);
  persistedCooldownCacheAt = 0;
  if (!process.env.DATABASE_URL || (!hadState && !force)) return;
  try {
    await databaseQuery("DELETE FROM ai_provider_cooldowns WHERE provider_id = $1", [providerId]);
  } catch (error) {
    console.warn("Provider quota state could not be cleared:", String(error?.message || error).slice(0, 120));
  }
}
/** Number of requests (since the last reset) that NO provider could answer because of quota/network. */
export function aiOutageCount() { return outages; }
export function resetAiOutage() { outages = 0; }
export function aiAvailableNow() { return availableProviders().length > 0; }
function noteOutage(attempts) {
  if (attempts.length && !attempts.some(a => a.status === "success" || a.status === "invalid_json" || a.status === "empty_response")) outages += 1;
}
const CONFIG = [
  { id:"openai", key:"OPENAI_API_KEY", model:"OPENAI_MODEL", fallback:"gpt-4o-mini", url:"https://api.openai.com/v1/chat/completions" },
  { id:"groq", key:"GROQ_API_KEY", model:"GROQ_MODEL", fallback:"llama-3.3-70b-versatile", url:"https://api.groq.com/openai/v1/chat/completions" },
  { id:"deepseek", key:"DEEPSEEK_API_KEY", model:"DEEPSEEK_MODEL", fallback:"deepseek-chat", url:"https://api.deepseek.com/chat/completions" },
  { id:"openrouter", key:"OPENROUTER_API_KEY", model:"OPENROUTER_MODEL", fallback:"openai/gpt-4o-mini", url:"https://openrouter.ai/api/v1/chat/completions" },
  { id:"gemini", key:"GEMINI_API_KEY", model:"GEMINI_MODEL", fallback:"gemini-2.0-flash" },
  { id:"zai", key:"ZAI_API_KEY", model:"ZAI_MODEL", fallback:"glm-4.6", url:"https://api.z.ai/api/paas/v4/chat/completions" },
  { id:"mixlayer", key:"MIXLAYER_API_KEY", model:"MIXLAYER_MODEL", fallback:"qwen/qwen3.5-4b-free", url:"https://models.mixlayer.ai/v1/chat/completions" },
  { id:"iteracompute", key:"ITERACOMPUTE_API_KEY", model:"ITERACOMPUTE_MODEL", fallback:"Auto", url:"https://api.iteracompute.com/v1/chat/completions" },
  { id:"vaaya", key:"VAAYA_API_KEY", model:"VAAYA_MODEL", fallback:"vaaya/free", url:"https://vaaya.ai/api/llm/v1/chat/completions" },
  { id:"sambanova", key:"SAMBANOVA_API_KEY", model:"SAMBANOVA_MODEL", fallback:"gpt-oss-120b", url:"https://api.sambanova.ai/v1/chat/completions" },
  { id:"pollinations", key:"POLLINATIONS_API_KEY", model:"POLLINATIONS_MODEL", fallback:"openai/gpt-5.4-nano", url:"https://gen.pollinations.ai/v1/chat/completions" },
  { id:"inferbase", key:"INFERBASE_API_KEY", model:"INFERBASE_MODEL", fallback:"auto", url:"https://api.inferbase.ai/api/v1/inference/chat/completions" },
  { id:"kiosapi", key:"KIOSAPI_API_KEY", model:"KIOSAPI_MODEL", fallback:"glm-5.3-flash-free", url:"https://kiosapi.com/v1/chat/completions" },
  { id:"aionlabs", key:"AIONLABS_API_KEY", model:"AIONLABS_MODEL", fallback:"aion-labs/aion-3.5", url:"https://api.aionlabs.ai/v1/chat/completions" },
  { id:"bazaarlink", key:"BAZAARLINK_API_KEY", model:"BAZAARLINK_MODEL", fallback:"openai/gpt-4o", url:"https://api.bazaarlink.ai/v1/chat/completions" },
  { id:"kimi", key:"MOONSHOT_API_KEY", model:"MOONSHOT_MODEL", fallback:"kimi-k3.1-pro", url:"https://api.moonshot.ai/v1/chat/completions" },
  { id:"nvidia", key:"NVIDIA_API_KEY", model:"NVIDIA_MODEL", fallback:"openai/gpt-oss-120b", url:"https://integrate.api.nvidia.com/v1/chat/completions" },
  { id:"siliconflow", key:"SILICONFLOW_API_KEY", model:"SILICONFLOW_MODEL", fallback:"Qwen/Qwen2.5-7B-Instruct", url:"https://api.siliconflow.com/v1/chat/completions" },
  { id:"clod", key:"CLOD_API_KEY", model:"CLOD_MODEL", fallback:"clod/gemma-4-31b-it", url:"https://api.clod.io/v1/chat/completions" },
  { id:"aihubmix", key:"AIHUBMIX_API_KEY", model:"AIHUBMIX_MODEL", fallback:"auto", url:"https://aihubmix.com/v1/chat/completions" },
  { id:"synap402", key:"SYNAP_API_KEY", model:"SYNAP402_MODEL", fallback:"synap-v1", url:"https://synap402.com/v1/chat/completions" },
  { id:"runcrate", key:"RUNCRATE_API_KEY", model:"RUNCRATE_MODEL", fallback:"deepseek-ai/DeepSeek-V4.1-Flash", url:"https://api.runcrate.ai/v1/chat/completions" }
];

export function isAiEnabled() {
  return getAiProviders().length > 0;
}
export function aiProvider() {
  return isAiEnabled() ? "quota-aware-multi-provider" : "none";
}
export function getAiProviderCatalog() {
  return CONFIG.map((p) => ({
    id: p.id,
    model: process.env[p.model] || p.fallback,
    configured: Boolean(process.env[p.key] || (p.id === "gemini" && process.env.GEMINI_API_KEY_FALLBACK))
  }));
}
export function getAiProviders() {
  return CONFIG.filter(p => (process.env[p.key] || (p.id === "gemini" && process.env.GEMINI_API_KEY_FALLBACK)) && (process.env[p.model] || p.fallback))
    .map(p => ({
      id:p.id,
      model:process.env[p.model] || p.fallback,
      endpoint:p.id === "zai" ? (process.env.ZAI_BASE_URL || p.url) : p.url
    }));
}
export function shuffleProviders(items, random = Math.random) {
  const out = [...items];
  for (let i=out.length-1;i>0;i--) {
    const j=Math.floor(random()*(i+1));
    [out[i],out[j]]=[out[j],out[i]];
  }
  return out;
}
export function classifyProviderFailure(status) {
  if (status === 429 || status === 402) return "quota_exhausted";
  if (status === 401 || status === 403 || status === 404) return "configuration_error";
  if (status >= 500) return "provider_server_error";
  if (status >= 400) return "request_error";
  return "unknown_error";
}
export function parseDiagnosticJson(raw) {
  if (!raw) return null;
  const clean=String(raw).replace(/^```(?:json)?\s*/i,"").replace(/\s*```$/i,"").trim();
  try { return JSON.parse(clean); } catch {
    const first=clean.indexOf("{"), last=clean.lastIndexOf("}");
    if (first>=0 && last>first) { try { return JSON.parse(clean.slice(first,last+1)); } catch {} }
    return null;
  }
}
function redact(message, keys=[]) {
  let out=String(message || "Unknown provider error");
  for (const key of keys.filter(Boolean)) out=out.split(key).join("[REDACTED]");
  return out.replace(/Bearer\s+\S+/gi,"Bearer [REDACTED]")
    .replace(/https?:\/\/\S+/gi,"[provider-url]").slice(0,240);
}
async function errorMessage(response, keys) {
  try {
    const body=await response.json();
    return redact(body?.error?.message || body?.error?.metadata?.raw || body?.message ||
      ("HTTP "+response.status),keys);
  } catch { return "HTTP "+response.status+" "+(response.statusText || ""); }
}
const SHORT_COOLDOWN_MS = 65_000;
/** Parse provider reset headers and explicit UTC/daily quota messages. */
export function quotaResetAt(response, message = "", now = Date.now()) {
  const retry=response.headers?.get?.("retry-after");
  if (retry) {
    const n=Number(retry);
    if (Number.isFinite(n) && n>=0) return now+Math.max(n,1)*1000;
    const date=Date.parse(retry);
    if (Number.isFinite(date) && date>now) return date;
  }
  const reset=response.headers?.get?.("x-ratelimit-reset-requests") ||
    response.headers?.get?.("x-ratelimit-reset-tokens") ||
    response.headers?.get?.("x-ratelimit-reset");
  if (reset) {
    const n=Number(reset);
    if (Number.isFinite(n) && n>0) return n>1e9 ? n*1000 : now+n*1000;
  }
  const text=String(message);
  const utcClock=text.match(/(?:resets?|reset|available)\\s+(?:at\\s+)?(\\d{1,2}):(\\d{2})(?::(\\d{2}))?\\s*UTC/i);
  if (utcClock) {
    const target=new Date(now);
    target.setUTCHours(Number(utcClock[1]),Number(utcClock[2]),Number(utcClock[3]||0),0);
    if (target.getTime()<=now) target.setUTCDate(target.getUTCDate()+1);
    return target.getTime()+5000;
  }
  if (/(per\\s+UTC\\s+day|daily\\s+(?:limit|quota)|requests?\\s+per\\s+day|resets?\\s+(?:daily|at\\s+midnight)|free\\s+plan\\s+limit)/i.test(text)) {
    const target=new Date(now);
    target.setUTCHours(24,0,5,0);
    return target.getTime();
  }
  const wait=text.match(/try again in\\s+(?:(\\d+)m)?\\s*([\\d.]+)?\\s*(ms|s)?/i);
  if (wait && (wait[1] || wait[2])) {
    const ms=(Number(wait[1]||0)*60+Number(wait[2]||0)*(wait[3]==="ms"?0.001:1))*1000;
    return now+Math.min(Math.max(ms,1000),10*60_000);
  }
  if (/per (minute|second)|rate limit|too many requests|tokens per min|requests per min/i.test(text) &&
      !/(daily|per day|credits|balance|billing|quota)/i.test(text)) return now+SHORT_COOLDOWN_MS;
  return now+DAY_MS;
}
function availableProviders({ structured = false } = {}) {
  const now=Date.now();
  return getAiProviders().filter(p=>{
    const state=states.get(p.id);
    if (!state) return true;
    if (state.disabled) return false;
    if (state.until > now) {
      // JSON-only failures should not disable the provider for plain-text tasks.
      return state.reason === "invalid_json" && !structured;
    }
    states.delete(p.id);
    return true;
  });
}
function extractText(data,id) {
  if (id==="gemini") return data?.candidates?.[0]?.content?.parts?.map(p=>p.text || "").join("") || "";
  const content=data?.choices?.[0]?.message?.content;
  return Array.isArray(content) ? content.map(p=>p.text || "").join("") : String(content || "");
}

/* ---- self-healing model choice: when a configured model is retired (404), list the
 *      provider's models and pick a current chat model instead of disabling it ---- */
const noTemperature = new Set(); // providers whose models reject a temperature parameter
const discovered = new Map(); // provider id -> model id
const PREFER = {
  groq: [/llama-3\.3-70b/, /llama-4/, /gpt-oss-120b/, /gpt-oss/, /qwen/, /llama.*70b/, /llama/],
  openai: [/^gpt-5.*mini/, /^gpt-4\.1-mini/, /^gpt-4o-mini/, /mini/, /^gpt-/],
  deepseek: [/chat/, /v\d/],
  openrouter: [/gpt-.*mini/, /flash/, /llama/],
  gemini: [/flash(?!.*(lite|image|tts|live|thinking))/, /flash/, /pro/]
};
const NOT_CHAT = /(whisper|tts|guard|embed|moderation|image|audio|transcribe|realtime|vision-preview|dall)/i;

export function pickModel(ids, providerId) {
  const usable = ids.filter((id) => id && !NOT_CHAT.test(id));
  for (const re of PREFER[providerId] || []) {
    const hit = usable.filter((id) => re.test(id)).sort().reverse()[0];
    if (hit) return hit;
  }
  return usable[0] || null;
}

async function discoverModel(provider, key) {
  if (discovered.has(provider.id)) return discovered.get(provider.id);
  try {
    let url, headers = {};
    if (provider.id === "gemini") url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key=" + encodeURIComponent(key);
    else {
      url = provider.endpoint.replace(/\/chat\/completions$/, "/models");
      headers.Authorization = "Bearer " + key;
    }
    const res = await fetch(url, { headers, signal: AbortSignal.timeout(20000) });
    if (!res.ok) return null;
    const data = await res.json();
    const ids = provider.id === "gemini"
      ? (data.models || []).filter((m) => (m.supportedGenerationMethods || []).includes("generateContent")).map((m) => String(m.name).replace(/^models\//, ""))
      : (data.data || []).map((m) => m.id);
    const chosen = pickModel(ids, provider.id);
    if (chosen) discovered.set(provider.id, chosen);
    return chosen;
  } catch {
    return null;
  }
}

async function callProvider(provider,systemPrompt,userPrompt,options={}) {
  provider={...provider,model:discovered.get(provider.id) || provider.model};
  const config=CONFIG.find(p=>p.id===provider.id);
  const keys=provider.id==="gemini"
    ? [process.env.GEMINI_API_KEY,process.env.GEMINI_API_KEY_FALLBACK].filter(Boolean)
    : [process.env[config.key]].filter(Boolean);
  const attempts=[];
  for (const key of keys) {
    try {
      const gemini=provider.id==="gemini";
      const endpoint=gemini
        ? "https://generativelanguage.googleapis.com/v1beta/models/"+encodeURIComponent(provider.model)+":generateContent?key="+encodeURIComponent(key)
        : provider.endpoint;
      const headers={"Content-Type":"application/json"};
      let body;
      if (gemini) {
        body={systemInstruction:{parts:[{text:systemPrompt}]},
          contents:[{role:"user",parts:[{text:userPrompt}]}],
          generationConfig:{temperature:options.temperature ?? 0.4,maxOutputTokens:options.maxTokens ?? 4096,
            ...(options.jsonMode ? {responseMimeType:"application/json"} : {})}};
      } else {
        headers.Authorization="Bearer "+key;
        if (provider.id==="openrouter") {
          headers["HTTP-Referer"]=process.env.OPENROUTER_SITE_URL || "https://smart-tutor.example";
          headers["X-Title"]="Smart Tutor";
        }
        body={model:provider.model,messages:[{role:"system",content:systemPrompt},{role:"user",content:userPrompt}],
          ...(noTemperature.has(provider.id) ? {} : {temperature:options.temperature ?? 0.4}),
          ...(options.jsonMode ? {response_format:{type:"json_object"}} : {}),
          max_tokens:Math.min(options.maxTokens ?? 4096, provider.id==="openrouter" ? 3000 : 16384)};
      }
      const response=await fetch(endpoint,{method:"POST",headers,body:JSON.stringify(body),
        signal:AbortSignal.timeout(options.timeoutMs ?? 60000)});
      if (!response.ok) {
        if (response.status===404 && !options._rediscovered && keys[0]) {
          const found=await discoverModel(provider,key);
          if (found && found!==provider.model) {
            attempts.push({provider:provider.id,model:provider.model,status:404,kind:"model_retired",
              error:"switched to "+found});
            const retry=await callProvider({...provider,model:found},systemPrompt,userPrompt,{...options,_rediscovered:true});
            attempts.push(...retry.attempts);
            return {text:retry.text,attempts};
          }
        }
        const kind=classifyProviderFailure(response.status);
        const message=await errorMessage(response,keys);
        if (response.status===400 && /temperature/i.test(message) && !noTemperature.has(provider.id)) {
          noTemperature.add(provider.id);
          return callProvider(provider,systemPrompt,userPrompt,options);
        }
        if (response.status===400 && options.jsonMode && !options._retriedWithoutJsonMode && /response_format|responseMimeType|json_object|json mode/i.test(message)) {
          return callProvider(provider,systemPrompt,userPrompt,{...options,jsonMode:false,_retriedWithoutJsonMode:true});
        }
        attempts.push({provider:provider.id,model:provider.model,status:response.status,kind,
          error:message});
        if (kind==="quota_exhausted") await persistQuotaCooldown(provider.id,quotaResetAt(response,attempts[attempts.length-1].error),"quota_exhausted");
        if (kind==="configuration_error") await persistQuotaCooldown(provider.id,Date.now()+DAY_MS,"configuration_error");
        if (kind==="request_error") break;
        continue;
      }
      const data=await response.json();
      const text=extractText(data,provider.id).trim();
      if (text) {
        attempts.push({provider:provider.id,model:provider.model,status:"success"});
        return {text,attempts};
      }
      attempts.push({provider:provider.id,model:provider.model,status:"empty_response"});
    } catch (error) {
      attempts.push({provider:provider.id,model:provider.model,status:"network_error",
        error:redact(error?.message,keys)});
    }
  }
  return {text:null,attempts};
}

/** If every provider is cooling down but one recovers soon, wait for it (rate limits, not daily quotas). */
async function waitForProvider(maxWaitMs=90_000) {
  if (availableProviders().length) return;
  const now=Date.now();
  const soonest=[...states.values()].filter(s=>!s.disabled && s.until!==Infinity).map(s=>s.until).sort((a,b)=>a-b)[0];
  if (soonest && soonest-now<=maxWaitMs) await new Promise(r=>setTimeout(r,Math.max(soonest-now,0)+500));
}
async function generate(systemPrompt,userPrompt,options={}) {
  await loadPersistedCooldowns();
  await waitForProvider();
  const attempts=[];
  for (const provider of shuffleProviders(availableProviders())) {
    const result=await callProvider(provider,systemPrompt,userPrompt,options);
    attempts.push(...result.attempts);
    if (result.text) return {text:result.text,attempts};
  }
  noteOutage(attempts);
  return {text:null,attempts};
}
export async function aiComplete(systemPrompt,userPrompt,options={}) {
  return (await generate(systemPrompt,userPrompt,options)).text;
}
export async function aiJsonWithDiagnostics(systemPrompt,userPrompt,options={}) {
  const prompt=systemPrompt+"\nأعد الإجابة بصيغة JSON صالحة فقط دون نص إضافي أو علامات Markdown.";
  const attempts=[];
  await loadPersistedCooldowns();
  await waitForProvider();
  for (const provider of shuffleProviders(availableProviders({ structured: true }))) {
    const result=await callProvider(provider,prompt,userPrompt,{...options,jsonMode:true});
    attempts.push(...result.attempts);
    if (!result.text) continue;
    const value=parseDiagnosticJson(result.text);
    if (value!==null) {
      await clearProviderCooldown(provider.id);
      return {value,attempts};
    }
    attempts.push({provider:provider.id,model:provider.model,status:"invalid_json",kind:"invalid_json",
      error:"Provider returned empty or invalid JSON"});
    await persistQuotaCooldown(provider.id,Date.now()+60*60_000,"invalid_json");
  }
  noteOutage(attempts);
  return {value:null,attempts};
}
export async function aiJson(systemPrompt,userPrompt,options={}) {
  return (await aiJsonWithDiagnostics(systemPrompt,userPrompt,options)).value;
}


/** Test one configured provider directly; used by the manual diagnostic workflow. */
export async function testAiProvider(providerId) {
  const provider = getAiProviders().find((item) => item.id === providerId);
  if (!provider) return { provider: providerId, status: "not_configured" };
  const result = await callProvider(
    provider,
    "You are a structured-output provider test. Return only a JSON object with the boolean property ready set to true.",
    'Return exactly: {"ready":true}',
    { maxTokens: 96, timeoutMs: 45000, jsonMode: true }
  );
  const last = [...result.attempts].reverse().find((item) => item.provider === providerId) || {};
  const parsed = parseDiagnosticJson(result.text);
  const jsonReady = parsed?.ready === true;
  if (jsonReady) await clearProviderCooldown(providerId, true);
  else if (result.text) await persistQuotaCooldown(providerId,Date.now()+60*60_000,"invalid_json");
  return {
    provider: providerId,
    model: provider.model,
    status: jsonReady ? "success" : result.text ? "invalid_json" : (last.kind || last.status || "failed"),
    jsonStatus: jsonReady ? "supported" : result.text ? "unsupported_or_invalid" : "unavailable",
    httpStatus: typeof last.status === "number" ? last.status : undefined,
    error: last.error || undefined
  };
}
