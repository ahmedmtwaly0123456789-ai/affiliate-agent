/**
 * Web search + fetch + HTML sanitization layer for the Curriculum Pipeline.
 *
 * Search providers (in order):
 *   1. Gemini with Google Search grounding (GEMINI_API_KEY) — returns grounded
 *      results with source URLs, best signal-to-noise for Arabic curricula.
 *   2. DuckDuckGo HTML endpoint — no key required, parsed server-side.
 *
 * Fetching: fetch() with timeout + size cap; HTML is stripped to readable
 * Arabic text (scripts/styles/nav removed) before being handed to agents.
 */
import { aiJson, isAiEnabled } from "./ai.js";

const FETCH_TIMEOUT_MS = 15000;
const MAX_HTML_BYTES = 2_000_000;
const MAX_TEXT_CHARS = 20000;

const USER_AGENT =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 SmartTutorBot/1.0";

/* ----------------------------- search ----------------------------- */

export function isSearchEnabled() {
  return isAiEnabled() || true; // DDG fallback always available
}

/**
 * Search the web. Returns [{ title, url, snippet }].
 * Provider chain:
 *   1. Gemini grounded search (has real source URLs, needs GEMINI_API_KEY)
 *   2. z-ai CLI web_search function (sandbox/CI environment tool)
 *   3. Bing RSS → SearXNG → DuckDuckGo (public engines, region-sensitive)
 */
export async function webSearch(query, { limit = 8 } = {}) {
  const grounded = await geminiGroundedSearch(query, limit);
  if (grounded && grounded.length) return grounded;
  const zai = await zaiWebSearch(query, limit);
  if (zai.length) return zai;
  const bing = await bingRssSearch(query, limit);
  if (bing.length) return bing;
  const searx = await searxSearch(query, limit);
  if (searx.length) return searx;
  return duckDuckGoSearch(query, limit);
}

/**
 * Use the z-ai CLI web_search function when available (it routes through a
 * search backend that handles Arabic queries well). Only usable where the
 * `z-ai` binary exists — e.g. this sandbox and CI runners that install it.
 */
async function zaiWebSearch(query, limit) {
  const { execFile } = await import("node:child_process");
  return new Promise((resolve) => {
    execFile(
      "z-ai",
      ["function", "-n", "web_search", "-a", JSON.stringify({ query, num: limit })],
      { timeout: 25000, maxBuffer: 4 * 1024 * 1024 },
      (error, stdout) => {
        if (error) return resolve([]);
        try {
          // stdout wraps the JSON array between "🚀 Invoking..." lines
          const start = stdout.indexOf("[");
          const end = stdout.lastIndexOf("]");
          if (start === -1 || end === -1) return resolve([]);
          const arr = JSON.parse(stdout.slice(start, end + 1));
          const results = (Array.isArray(arr) ? arr : [])
            .filter((r) => r && r.url)
            .slice(0, limit)
            .map((r) => ({ title: r.name || r.title || "", url: r.url, snippet: r.snippet || "" }));
          resolve(results);
        } catch {
          resolve([]);
        }
      }
    );
  });
}

async function bingRssSearch(query, limit) {
  try {
    // NOTE: no setlang param — it triggers a JS challenge page for Arabic queries
    const res = await fetch(
      `https://www.bing.com/search?q=${encodeURIComponent(query)}&format=rss&count=${Math.max(limit, 10)}`,
      {
        headers: {
          "User-Agent": "Mozilla/5.0",
          Accept: "application/rss+xml, application/xml, text/xml, */*"
        },
        signal: AbortSignal.timeout(FETCH_TIMEOUT_MS)
      }
    );
    if (!res.ok) return [];
    const xml = await res.text();
    if (!xml.includes("<item>")) return [];
    const items = xml.split("<item>").slice(1, limit + 1);
    const results = [];
    for (const item of items) {
      const title = decodeXml(tag(item, "title"));
      const url = tag(item, "link");
      const snippet = decodeXml(tag(item, "description"));
      if (!url || !/^https?:\/\//.test(url)) continue;
      results.push({ title, url, snippet });
    }
    return results;
  } catch {
    return [];
  }
}

/** Third fallback: public SearXNG instance with JSON output. */
async function searxSearch(query, limit) {
  const instances = (process.env.SEARX_INSTANCES || "https://searx.be").split(",").map((s) => s.trim()).filter(Boolean);
  for (const base of instances) {
    try {
      const res = await fetch(`${base}/search?q=${encodeURIComponent(query)}&format=json&language=ar`, {
        headers: { "User-Agent": "Mozilla/5.0", Accept: "application/json" },
        signal: AbortSignal.timeout(10000)
      });
      if (!res.ok) continue;
      const data = await res.json();
      const results = (data?.results || [])
        .filter((r) => r.url)
        .slice(0, limit)
        .map((r) => ({ title: r.title || "", url: r.url, snippet: r.content || "" }));
      if (results.length) return results;
    } catch {
      continue;
    }
  }
  return [];
}

function tag(xml, name) {
  const m = xml.match(new RegExp(`<${name}[^>]*>([\\s\\S]*?)</${name}>`, "i"));
  return m ? m[1].trim() : "";
}

function decodeXml(s) {
  return String(s || "")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&amp;/g, "&")
    .trim();
}

async function geminiGroundedSearch(query, limit) {
  const key = process.env.GEMINI_API_KEY || process.env.GEMINI_API_KEY_FALLBACK;
  if (!key) return null;
  const model = process.env.GEMINI_MODEL || "gemini-2.0-flash";
  try {
    const res = await fetch(
      `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(key)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contents: [{ role: "user", parts: [{ text: `ابحث في الإنترنت عن: ${query}` }] }],
          tools: [{ google_search: {} }],
          generationConfig: { temperature: 0.2, maxOutputTokens: 2048 }
        }),
        signal: AbortSignal.timeout(FETCH_TIMEOUT_MS)
      }
    );
    if (!res.ok) return null;
    const data = await res.json();
    const chunks = data?.candidates?.[0]?.content?.parts || [];
    // grounding metadata carries the real source URLs
    const meta = data?.candidates?.[0]?.groundingMetadata || {};
    const sources = (meta.groundingChunks || [])
      .map((c) => ({ title: c?.web?.title || "", url: c?.web?.uri || "" }))
      .filter((s) => s.url);
    const text = chunks.map((p) => p.text || "").join("\n");
    if (sources.length) {
      return sources.slice(0, limit).map((s) => ({ title: s.title, url: s.url, snippet: text.slice(0, 300) }));
    }
    return null;
  } catch {
    return null;
  }
}

async function duckDuckGoSearch(query, limit) {
  try {
    const res = await fetch(
      `https://html.duckduckgo.com/html/?q=${encodeURIComponent(query)}`,
      {
        headers: { "User-Agent": USER_AGENT, "Accept-Language": "ar,en;q=0.8" },
        signal: AbortSignal.timeout(FETCH_TIMEOUT_MS)
      }
    );
    if (!res.ok) return [];
    const html = await res.text();
    const results = [];
    // result links look like: <a rel="nofollow" class="result__a" href="...">title</a>
    const linkRe = /<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/g;
    const snippetRe = /<a[^>]*class="result__snippet"[^>]*>([\s\S]*?)<\/a>/g;
    const snippets = [];
    let sm;
    while ((sm = snippetRe.exec(html))) snippets.push(stripHtml(sm[1]));
    let m;
    let i = 0;
    while ((m = linkRe.exec(html)) && results.length < limit) {
      let url = decodeDdgUrl(m[1]);
      results.push({
        title: stripHtml(m[2]),
        url,
        snippet: snippets[i] || ""
      });
      i += 1;
    }
    return results;
  } catch {
    return [];
  }
}

function decodeDdgUrl(href) {
  // DDG wraps urls like //duckduckgo.com/l/?uddg=<encoded>&rut=...
  try {
    if (href.includes("uddg=")) {
      const u = new URL(href.startsWith("//") ? `https:${href}` : href, "https://duckduckgo.com");
      return u.searchParams.get("uddg") || href;
    }
  } catch {
    /* keep raw */
  }
  return href;
}

/* ----------------------------- fetch + sanitize ----------------------------- */

export async function fetchPageText(url) {
  try {
    const res = await fetch(url, {
      headers: { "User-Agent": USER_AGENT, "Accept-Language": "ar,en;q=0.8" },
      signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
      redirect: "follow"
    });
    if (!res.ok) return null;
    const contentType = String(res.headers.get("content-type") || "");
    if (!contentType.includes("text/html") && !contentType.includes("text/plain")) return null;
    const buf = await res.arrayBuffer();
    if (buf.byteLength > MAX_HTML_BYTES) return null;
    const html = new TextDecoder("utf-8").decode(buf);
    const text = htmlToText(html);
    if (!text || text.length < 200) return null; // too thin to be useful
    return { url, contentType, text: text.slice(0, MAX_TEXT_CHARS), fetchedAt: new Date().toISOString() };
  } catch {
    return null;
  }
}

/** Strip HTML to readable text: remove scripts/styles/headers/nav, keep headings order. */
export function htmlToText(html) {
  return String(html || "")
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<noscript[\s\S]*?<\/noscript>/gi, " ")
    .replace(/<svg[\s\S]*?<\/svg>/gi, " ")
    .replace(/<header[\s\S]*?<\/header>/gi, " ")
    .replace(/<footer[\s\S]*?<\/footer>/gi, " ")
    .replace(/<nav[\s\S]*?<\/nav>/gi, " ")
    .replace(/<aside[\s\S]*?<\/aside>/gi, " ")
    .replace(/<form[\s\S]*?<\/form>/gi, " ")
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/(p|div|li|tr|h[1-6]|section|article)>/gi, "\n")
    .replace(/<li[^>]*>/gi, "• ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&[a-z]+;/gi, " ")
    .replace(/[ \t\u00a0]+/g, " ")
    .replace(/\n\s*\n\s*\n+/g, "\n\n")
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .join("\n")
    .slice(0, MAX_TEXT_CHARS);
}

function stripHtml(s) {
  return String(s || "")
    .replace(/<[^>]+>/g, "")
    .replace(/&amp;/g, "&")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/* ----------------------------- domain trust ----------------------------- */

/** Trusted Egyptian curriculum domains score higher during verification. */
export const TRUSTED_DOMAINS = [
  { domain: "ekb.moe.gov.eg", weight: 1.0, name: "المكتبة الإلكترونية - وزارة التربية والتعليم" },
  { domain: "moe.gov.eg", weight: 0.95, name: "وزارة التربية والتعليم" },
  { domain: "azhar.eg", weight: 1.0, name: "الأزهر الشريف - قطاع المعاهد" },
  { domain: "ebtedayaa.com", weight: 0.7, name: "ابتدايا" },
  { domain: "aladwaa.com", weight: 0.65, name: "الضوء" },
  { domain: "sahl.io", weight: 0.6, name: "سهل" },
  { domain: "elschoola.com", weight: 0.6, name: "الصولا" },
  { domain: "darsaat.com", weight: 0.6, name: "دروسات" },
  { domain: "drosat.com", weight: 0.6, name: "دروسات" },
  { domain: "tahdiri.com", weight: 0.6, name: "تحضيري" },
  { domain: "mnhaji.com", weight: 0.55, name: "مناهجي" },
  { domain: "nafham.com", weight: 0.6, name: "نفهم" },
  { domain: "study.com.eg", weight: 0.6, name: "استودي" },
  { domain: "wikipedia.org", weight: 0.5, name: "ويكيبيديا" }
];

/** Domains that never contain curriculum text (video/social platforms). */
export const BLOCKED_DOMAINS = [
  "youtube.com", "facebook.com", "instagram.com", "twitter.com", "x.com",
  "tiktok.com", "whatsapp.com", "telegram.org", "t.me", "pinterest.com",
  "amazon.com", "play.google.com", "apps.apple.com"
];

export function isBlockedDomain(url) {
  try {
    const host = new URL(url).hostname.replace(/^www\./, "");
    return BLOCKED_DOMAINS.some((d) => host === d || host.endsWith(`.${d}`));
  } catch {
    return true;
  }
}

export function domainTrust(url) {
  try {
    const host = new URL(url).hostname.replace(/^www\./, "");
    for (const t of TRUSTED_DOMAINS) {
      if (host === t.domain || host.endsWith(`.${t.domain}`)) return t.weight;
    }
  } catch {
    /* invalid url */
  }
  return 0.25; // unknown domain baseline
}

/** Group search results by how many independent domains agree. */
export function countIndependentDomains(urls) {
  const hosts = new Set();
  for (const u of urls) {
    try {
      hosts.add(new URL(u).hostname.replace(/^www\./, ""));
    } catch {
      /* skip */
    }
  }
  return hosts.size;
}
