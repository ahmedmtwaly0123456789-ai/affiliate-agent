#!/usr/bin/env node
/** Dump a page's structure: scripts, inline data and API-looking URLs found in its JS. */
const UA = { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124 Safari/537.36", "Accept-Language": "ar,en;q=0.8" };
const get = async (u) => { const r = await fetch(u, { headers: UA, redirect: "follow", signal: AbortSignal.timeout(25000) }); return { r, t: await r.text() }; };
for (const base of process.argv.slice(2)) {
  console.log(`\n## ${base}`);
  try {
    const { r, t } = await get(base);
    console.log(`status ${r.status}, ${t.length}b`);
    console.log("HTML head:", t.replace(/\s+/g, " ").slice(0, 1500));
    const scripts = [...t.matchAll(/<script[^>]+src=["']([^"']+)["']/gi)].map((m) => new URL(m[1], r.url).href);
    console.log("scripts:", scripts.join(" , "));
    for (const s of scripts.slice(0, 6)) {
      try {
        const js = (await get(s)).t;
        const apis = new Set([...js.matchAll(/["'`](\/?(?:api|Api)\/[^"'`\s]{2,80}|https?:\/\/[^"'`\s]{6,100}(?:api|json|books?|library)[^"'`\s]{0,60})["'`]/g)].map((m) => m[1]));
        console.log(`  ${s.split("/").pop()} (${js.length}b): ${[...apis].slice(0, 25).join(" | ") || "no api strings"}`);
      } catch (e) { console.log("  script fail", s, e.message); }
    }
  } catch (e) { console.log("FAIL", e.cause?.code || e.message); }
}
