#!/usr/bin/env node
/** Print the structure (tags, classes, links) of a page to the log. Usage: node scripts/site-peek.mjs <url> [maxChars] */
const url = process.argv[2];
const max = Number(process.argv[3]) || 9000;
const res = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0 (compatible; SmartTutorBot/1.0)", "Accept-Language": "ar,en;q=0.8" }, signal: AbortSignal.timeout(30000) });
console.log("STATUS", res.status, res.headers.get("content-type"));
let html = await res.text();
html = html.replace(/<script[\s\S]*?<\/script>/gi, "").replace(/<style[\s\S]*?<\/style>/gi, "").replace(/<svg[\s\S]*?<\/svg>/gi, "");
const main = html.match(/<main[\s\S]*<\/main>/i)?.[0] || html.match(/<body[\s\S]*<\/body>/i)?.[0] || html;
console.log("LENGTH", html.length, "MAIN", main.length);
console.log(main.replace(/\s+/g, " ").slice(0, max));
