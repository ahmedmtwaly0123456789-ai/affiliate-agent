#!/usr/bin/env node
/** Lists links (text + href) on the given pages that look like books / curricula, one level deep. */
const START = process.argv.slice(2).length ? process.argv.slice(2) : ["https://moe.gov.eg", "https://ellibrary.moe.gov.eg"];
const UA = { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124 Safari/537.36", "Accept-Language": "ar,en;q=0.8" };
const KEY = /(كتب|كتاب|منهج|مناهج|مقرر|book|curricul|pdf|ebook|library|مكتبة|الصف|مرحلة|ابتدائ|اعدادي|إعدادي)/i;
async function links(u) {
  try {
    const r = await fetch(u, { headers: UA, redirect: "follow", signal: AbortSignal.timeout(20000) });
    const h = await r.text();
    const out = [];
    for (const m of h.matchAll(/<a\b[^>]*href=["']([^"'#]+)["'][^>]*>([\s\S]*?)<\/a>/gi)) {
      const text = m[2].replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
      let href; try { href = new URL(m[1], r.url).href; } catch { continue; }
      if (KEY.test(text) || KEY.test(href)) out.push({ text: text.slice(0, 60), href });
    }
    return { status: r.status, out, html: h.length };
  } catch (e) { return { status: e.cause?.code || e.message, out: [], html: 0 }; }
}
for (const u of START) {
  const { status, out, html } = await links(u);
  console.log(`\n## ${u} → ${status}, ${html}b, ${out.length} matching links`);
  const seen = new Set();
  for (const l of out) { if (seen.has(l.href)) continue; seen.add(l.href); if (seen.size > 45) break; console.log(`  ${l.text || "(بلا نص)"} | ${l.href.slice(0, 120)}`); }
}
