#!/usr/bin/env node
/** Pings every configured AI provider once (tiny prompt) and prints status — never prints keys. */
import { getAiProviders, testAiProvider } from "../lib/ai.js";
import { searchProvidersConfigured, webSearch } from "../lib/websearch.js";
const providers = getAiProviders();
console.log("AI providers configured:", providers.map((p) => `${p.id}(${p.model})`).join(", ") || "none");
console.log("Search providers configured:", searchProvidersConfigured().join(", ") || "none");
// Probe each configured provider directly once; random routing cannot prove every provider works.
for (const provider of providers) {
  const result = await testAiProvider(provider.id);
  console.log(`  ${provider.id} (${provider.model}): ${result.status}${result.httpStatus ? " HTTP " + result.httpStatus : ""}${result.error ? " — " + result.error : ""}`);
}
const r = await webSearch("منهج الرياضيات الصف الخامس الابتدائي وزارة التربية والتعليم المصرية", { limit: 5 });
console.log(`search test: ${r.length} results`);
for (const x of r) console.log("   ", x.url.slice(0, 90), "|", (x.title || "").slice(0, 50));
