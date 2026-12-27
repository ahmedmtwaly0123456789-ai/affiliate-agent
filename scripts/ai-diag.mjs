#!/usr/bin/env node
/** Pings every configured AI provider once (tiny prompt) and prints status — never prints keys. */
import { getAiProviders, aiJsonWithDiagnostics } from "../lib/ai.js";
import { searchProvidersConfigured, webSearch } from "../lib/websearch.js";
const providers = getAiProviders();
console.log("AI providers configured:", providers.map((p) => `${p.id}(${p.model})`).join(", ") || "none");
console.log("Search providers configured:", searchProvidersConfigured().join(", ") || "none");
// one call per provider: ask the router repeatedly until each provider has been tried or enough rounds pass
const seen = new Map();
for (let i = 0; i < providers.length * 3 && seen.size < providers.length; i += 1) {
  const { value, attempts } = await aiJsonWithDiagnostics("أجب بـ JSON فقط", 'أعد {"ok": true}', { maxTokens: 1024, timeoutMs: 30000 });
  for (const a of attempts) if (!seen.has(a.provider) || a.status === "success") seen.set(a.provider, a);
  if (!value && attempts.length === 0) break;
}
for (const p of providers) {
  const a = seen.get(p.id);
  console.log(`  ${p.id}: ${a ? `${a.status}${a.kind ? " (" + a.kind + ")" : ""}${a.error ? " — " + a.error : ""}` : "not reached (an earlier provider answered)"}`);
}
const r = await webSearch("منهج الرياضيات الصف الخامس الابتدائي وزارة التربية والتعليم المصرية", { limit: 5 });
console.log(`search test: ${r.length} results`);
for (const x of r) console.log("   ", x.url.slice(0, 90), "|", (x.title || "").slice(0, 50));
