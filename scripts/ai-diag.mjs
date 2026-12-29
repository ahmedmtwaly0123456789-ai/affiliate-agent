#!/usr/bin/env node
/** Pings every configured AI provider once (tiny prompt) and prints status — never prints keys. */
import { getAiProviders, getAiProviderCatalog, testAiProvider } from "../lib/ai.js";
import { searchProvidersConfigured, webSearch } from "../lib/websearch.js";
const providers = getAiProviders();
const catalog = getAiProviderCatalog();
console.log(`AI provider catalogue: ${catalog.length}; configured: ${providers.length}`);
console.log("Search providers configured:", searchProvidersConfigured().join(", ") || "none");
// Probe each configured provider directly once; random routing cannot prove every provider works.
for (const provider of catalog) {
  if (!provider.configured) {
    console.log(`  ${provider.id}: not_configured`);
    continue;
  }
  const result = await testAiProvider(provider.id);
  console.log(`  ${provider.id} (${provider.model}): ${result.status}${result.httpStatus ? " HTTP " + result.httpStatus : ""}${result.error ? " — " + result.error : ""}`);
}
const r = await webSearch("منهج الرياضيات الصف الخامس الابتدائي وزارة التربية والتعليم المصرية", { limit: 5 });
console.log(`search test: ${r.length} results`);
for (const x of r) console.log("   ", x.url.slice(0, 90), "|", (x.title || "").slice(0, 50));

if (process.env.DATABASE_URL) {
  try {
    const { neon } = await import("@neondatabase/serverless");
    const sql = neon(process.env.DATABASE_URL);
    const cooldowns = await sql.query(
      "SELECT provider_id, cooldown_until FROM ai_provider_cooldowns WHERE cooldown_until > NOW() ORDER BY cooldown_until DESC"
    );
    console.log("Persisted quota cooldowns:", cooldowns.map((row) =>
      `${row.provider_id} until ${new Date(row.cooldown_until).toISOString()}`
    ).join(", ") || "none");
  } catch (error) {
    console.log("Persisted quota cooldown check unavailable:", String(error?.message || error).slice(0, 160));
  }
}
