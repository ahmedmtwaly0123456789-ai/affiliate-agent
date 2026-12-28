#!/usr/bin/env node
/** Can this machine open the official Egyptian education sites? (prints status, size, a text sample) */
const SITES = [
  "https://moe.gov.eg", "https://www.moe.gov.eg", "https://ekb.eg", "https://www.ekb.eg",
  "https://elearning.moe.gov.eg", "https://study.ekb.eg", "https://www.azhar.eg",
  "https://ellibrary.moe.gov.eg", "https://curriculum.moe.gov.eg", "https://sec.moe.gov.eg",
  "https://www.nafham.com", "https://www.ta3lemy.com"
];
const strip = (h) => h.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>/g, " ").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
for (const u of SITES) {
  const t0 = Date.now();
  try {
    const r = await fetch(u, { headers: { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124 Safari/537.36", "Accept-Language": "ar,en;q=0.8" }, redirect: "follow", signal: AbortSignal.timeout(20000) });
    const t = await r.text();
    const text = strip(t);
    console.log(`${r.ok ? "OK " : "ERR"} ${r.status} ${u} -> ${new URL(r.url).host} | ${t.length}b, ${text.length} chars | ${((Date.now() - t0) / 1000).toFixed(1)}s | ${text.slice(0, 90)}`);
  } catch (e) {
    console.log(`FAIL ${u}: ${e.cause?.code || e.message} (${((Date.now() - t0) / 1000).toFixed(1)}s)`);
  }
}
