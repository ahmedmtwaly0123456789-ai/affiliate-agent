#!/usr/bin/env node
/** Prints WHY search providers fail (status + error text, never the key). */
const key = process.env.GEMINI_API_KEY || process.env.GEMINI_API_KEY_FALLBACK;
const models = [process.env.GEMINI_MODEL, "gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest"].filter(Boolean);
const q = "منهج الرياضيات الصف الخامس الابتدائي وزارة التربية والتعليم المصرية الوحدات";
if (!key) console.log("no GEMINI key");
for (const m of [...new Set(models)]) {
  for (const tool of [{ google_search: {} }, { googleSearch: {} }]) {
    try {
      const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent?key=${key}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contents: [{ role: "user", parts: [{ text: `ابحث في الإنترنت عن: ${q}` }] }], tools: [tool] }),
        signal: AbortSignal.timeout(30000)
      });
      const j = await r.json().catch(() => ({}));
      const n = j?.candidates?.[0]?.groundingMetadata?.groundingChunks?.length || 0;
      console.log(`gemini ${m} ${Object.keys(tool)[0]}: HTTP ${r.status} grounding=${n}${r.ok ? "" : " err=" + String(j?.error?.message || "").slice(0, 160)}`);
      if (n) for (const c of j.candidates[0].groundingMetadata.groundingChunks.slice(0, 5)) console.log("   ", c?.web?.title, "|", (c?.web?.uri || "").slice(0, 80));
    } catch (e) { console.log(`gemini ${m}: ${e.message}`); }
  }
}
for (const [name, url] of [
  ["bing-rss", `https://www.bing.com/search?q=${encodeURIComponent(q)}&format=rss&setlang=ar&cc=EG`],
  ["ddg", `https://html.duckduckgo.com/html/?q=${encodeURIComponent(q)}&kl=eg-ar`]
]) {
  try {
    const r = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0", "Accept-Language": "ar" }, signal: AbortSignal.timeout(15000) });
    const t = await r.text();
    const hosts = [...t.matchAll(/https?:\/\/[^\s"'<>]+/g)].map((m) => { try { return new URL(m[0]).hostname; } catch { return ""; } }).filter((h) => h && !/bing|duckduckgo|w3\.org|microsoft/.test(h));
    console.log(`${name}: HTTP ${r.status}, ${t.length} bytes, hosts: ${[...new Set(hosts)].slice(0, 8).join(", ")}`);
  } catch (e) { console.log(`${name}: ${e.message}`); }
}
for (const u of ["https://ekb.eg", "https://moe.gov.eg", "https://elearning.moe.gov.eg", "https://www.nafham.com", "https://www.azhar.eg"]) {
  try { const r = await fetch(u, { headers: { "User-Agent": "Mozilla/5.0" }, signal: AbortSignal.timeout(15000), redirect: "follow" }); console.log(`fetch ${u}: HTTP ${r.status}`); }
  catch (e) { console.log(`fetch ${u}: ${e.cause?.code || e.message}`); }
}
