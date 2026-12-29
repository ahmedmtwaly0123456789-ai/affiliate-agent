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
import { lookup } from "node:dns/promises";
import { isIP } from "node:net";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

const execFileAsync = promisify(execFile);

const FETCH_TIMEOUT_MS = 90000;
const MAX_HTML_BYTES = 2_000_000;
const MAX_PDF_BYTES = 100_000_000;
const MAX_TEXT_CHARS = 60000;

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
  // dedicated search APIs first (free tiers, Egypt-geo-targeted); each cools down on quota errors
  for (const provider of SEARCH_PROVIDERS) {
    if (!process.env[provider.key] || searchCooldown.get(provider.id) > Date.now()) continue;
    const results = await provider.run(query, limit, process.env[provider.key]);
    if (results.length) return results;
  }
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


/* ------------------- dedicated search APIs (free tiers) ------------------- */

const searchCooldown = new Map();

function searchFailed(id, status) {
  if (status === 429 || status === 402 || status === 401 || status === 403) {
    searchCooldown.set(id, Date.now() + (status === 429 || status === 402 ? 6 * 3600_000 : 24 * 3600_000));
  }
}

async function serperSearch(query, limit, key) {
  try {
    const res = await fetch("https://google.serper.dev/search", {
      method: "POST",
      headers: { "X-API-KEY": key, "Content-Type": "application/json" },
      body: JSON.stringify({ q: query, gl: "eg", hl: "ar", num: Math.min(limit, 10) }),
      signal: AbortSignal.timeout(FETCH_TIMEOUT_MS)
    });
    if (!res.ok) return searchFailed("serper", res.status), [];
    const data = await res.json();
    return (data.organic || []).filter((r) => r.link).slice(0, limit)
      .map((r) => ({ title: r.title || "", url: r.link, snippet: r.snippet || "" }));
  } catch {
    return [];
  }
}

async function tavilySearch(query, limit, key) {
  try {
    const res = await fetch("https://api.tavily.com/search", {
      method: "POST",
      headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
      body: JSON.stringify({ query: query.replace(/site:\S+(\s+OR\s+site:\S+)*/g, "").trim(), max_results: Math.min(limit, 10), search_depth: "basic" }),
      signal: AbortSignal.timeout(FETCH_TIMEOUT_MS)
    });
    if (!res.ok) return searchFailed("tavily", res.status), [];
    const data = await res.json();
    return (data.results || []).filter((r) => r.url).slice(0, limit)
      .map((r) => ({ title: r.title || "", url: r.url, snippet: r.content || "" }));
  } catch {
    return [];
  }
}

async function braveSearch(query, limit, key) {
  try {
    const res = await fetch(
      `https://api.search.brave.com/res/v1/web/search?q=${encodeURIComponent(query)}&country=EG&search_lang=ar&count=${Math.min(limit, 20)}`,
      { headers: { "X-Subscription-Token": key, Accept: "application/json" }, signal: AbortSignal.timeout(FETCH_TIMEOUT_MS) }
    );
    if (!res.ok) return searchFailed("brave", res.status), [];
    const data = await res.json();
    return (data?.web?.results || []).filter((r) => r.url).slice(0, limit)
      .map((r) => ({ title: r.title || "", url: r.url, snippet: r.description || "" }));
  } catch {
    return [];
  }
}

export const SEARCH_PROVIDERS = [
  { id: "serper", key: "SERPER_API_KEY", run: serperSearch },
  { id: "tavily", key: "TAVILY_API_KEY", run: tavilySearch },
  { id: "brave", key: "BRAVE_API_KEY", run: braveSearch }
];

export function searchProvidersConfigured() {
  return SEARCH_PROVIDERS.filter((p) => process.env[p.key]).map((p) => p.id);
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
  const m = xml.match(new RegExp(`<${name}[^>]*>([\s\\S]*?)</${name}>`, "i"));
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

const REDIRECT_LIMIT = 3;

function ipv4IsPublic(address) {
  const octets = address.split(".").map(Number);
  if (octets.length !== 4 || octets.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return false;
  const [a, b, c] = octets;
  if (a === 0 || a === 10 || a === 127 || a >= 224) return false;
  if (a === 100 && b >= 64 && b <= 127) return false;
  if (a === 169 && b === 254) return false;
  if (a === 172 && b >= 16 && b <= 31) return false;
  if (a === 192 && (b === 168 || (b === 0 && c === 0) || (b === 0 && c === 2))) return false;
  if (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) return false;
  if (a === 203 && b === 0 && c === 113) return false;
  if (a === 255) return false;
  return true;
}

export function isPublicAddress(address) {
  const family = isIP(String(address || ""));
  if (family === 4) return ipv4IsPublic(address);
  if (family !== 6) return false;
  const value = address.toLowerCase().split("%")[0];
  // Only globally-routable 2000::/3 unicast addresses are eligible.
  const first = Number.parseInt(value.split(":")[0] || "0", 16);
  if (first < 0x2000 || first > 0x3fff) return false;
  if (value.startsWith("2001:db8:") || value.startsWith("2002:")) return false;
  return true;
}

async function validatePublicHttpUrl(input) {
  let parsed;
  try {
    parsed = new URL(input);
  } catch {
    return null;
  }
  if (!["http:", "https:"].includes(parsed.protocol) || parsed.username || parsed.password) return null;
  if (parsed.port && !["80", "443"].includes(parsed.port)) return null;
  const hostname = parsed.hostname.toLowerCase().replace(/^\[|\]$/g, "").replace(/\.$/, "");
  if (!hostname || hostname === "localhost" || hostname.endsWith(".localhost") ||
      hostname.endsWith(".local") || hostname.endsWith(".internal") ||
      hostname.endsWith(".test") || hostname.endsWith(".invalid")) return null;

  if (isIP(hostname)) return isPublicAddress(hostname) ? parsed : null;
  try {
    const records = await lookup(hostname, { all: true, verbatim: true });
    if (!records.length || records.some((record) => !isPublicAddress(record.address))) return null;
  } catch {
    return null;
  }
  return parsed;
}

async function readLimitedBody(response, maxBytes = MAX_HTML_BYTES) {
  const reader = response.body?.getReader();
  if (!reader) return new Uint8Array();
  const chunks = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) {
        await reader.cancel();
        return null;
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const output = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    output.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return output;
}

/** Extract text from searchable or scanned PDFs. Requires pdftotext, pdftoppm and Arabic Tesseract. */
/** A PDF page with only cover/header fragments needs OCR, even if other pages have text. */
export function pdfPageNeedsOcr(text) {
  const value = String(text || "");
  const visible = [...value.replace(/\s/gu, "")].length;
  const words = value.match(/[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]{3,}|[A-Za-z]{3,}/g) || [];
  const wordChars = words.reduce((total, word) => total + word.length, 0);
  const wordDensity = visible ? wordChars / visible : 0;
  const common = new Set([
    "الدرس", "الوحدة", "الفصل", "المثال", "تدريب", "سؤال", "الطالب", "الكتاب",
    "المسألة", "الاجابة", "اوجد", "احسب", "قارن", "اختر", "اذكر", "حدد",
    "اشرح", "استنتج", "يكون", "يمكن", "حيث", "لان", "اذا", "هذا", "هذه",
    "التي", "الذي", "بين", "بعد", "قبل", "عدد", "ناتج", "حل", "كل",
    "the", "and", "for", "with", "from", "this", "that", "student", "lesson",
    "unit", "chapter", "example", "exercise", "question", "answer", "find",
    "solve", "calculate", "compare", "number", "equation", "area", "volume",
    "fraction", "ratio", "data", "graph", "triangle", "angle", "book"
  ]);
  const meaningful = words.filter((word) => common.has(word.toLowerCase()) ||
    /^(ال)?(رياض|عدد|درس|وحد|فصل|مثال|تدريب|سؤال|طالب|كتاب|مسال|اجاب|حل|احسب|قارن|اوجد|اشرح|حدد|اذكر|استنتج|معادل|كسور|نسب|مجموع|فرق|ضرب|قسم|مساح|حجم|بيان|احصاء|مثلث|زاوي)/.test(word));
  const meaningfulRatio = words.length ? meaningful.length / words.length : 0;
  // PDF text layers can contain thousands of mojibake fragments. Character
  // count alone is not evidence that Arabic/English textbook text is readable.
  return visible < 120 || words.length < 8 || wordDensity < 0.32 ||
    (words.length >= 12 && meaningfulRatio < 0.08);
}

/** Prefer OCR when it improves readability, even if the OCR output is shorter. */
export function chooseBetterPdfPageText(extractedText, ocrText) {
  const extracted = String(extractedText || "").trim();
  const ocr = String(ocrText || "").trim();
  if (!ocr) return extracted;
  const extractedNeedsOcr = pdfPageNeedsOcr(extracted);
  const ocrNeedsOcr = pdfPageNeedsOcr(ocr);
  if (extractedNeedsOcr && !ocrNeedsOcr) return ocr;
  if (!extractedNeedsOcr && ocrNeedsOcr) return extracted;
  return ocr.length > extracted.length ? ocr : extracted;
}

export function parsePdfPageCount(infoText) {
  const match = String(infoText || "").match(/^Pages: +([0-9]+)/m);
  return Number(match?.[1] || 0);
}

export function splitPdfTextPages(text) {
  return String(text || "").split(String.fromCharCode(12));
}

/** Extract searchable text page-by-page and OCR only sparse/scanned pages. */
async function pdfToText(bytes) {
  const dir = await mkdtemp(path.join(tmpdir(), "smart-tutor-pdf-"));
  const pdfPath = path.join(dir, "source.pdf");
  try {
    await writeFile(pdfPath, bytes);
    let pageCount = 0;
    try {
      const info = await execFileAsync("pdfinfo", [pdfPath], { timeout: 15000, maxBuffer: 256 * 1024 });
      pageCount = parsePdfPageCount(info.stdout);
    } catch { /* use extracted form-feed count if pdfinfo is unavailable */ }

    let fullText = "";
    try {
      const extracted = await execFileAsync("pdftotext", ["-layout", pdfPath, "-"], { timeout: 60000, maxBuffer: 16 * 1024 * 1024 });
      fullText = String(extracted.stdout || "").replace(/\u0000/g, "").trim();
    } catch { /* scanned PDF or Poppler extraction issue; continue with per-page OCR */ }

    const extractedPages = fullText ? splitPdfTextPages(fullText) : [];
    const totalPages = pageCount || extractedPages.length;
    if (!totalPages) return fullText.slice(0, MAX_TEXT_CHARS);
    const readablePages = extractedPages.filter((page) => !pdfPageNeedsOcr(page)).length;
    const coverage = totalPages ? readablePages / totalPages : 0;

    // A few searchable cover pages must not suppress OCR of the scanned body.
    if (fullText.length >= 500 && coverage >= 0.65) return fullText.slice(0, MAX_TEXT_CHARS);

    const output = [];
    const pagesToProcess = Math.min(totalPages, 120);
    for (let page = 1; page <= pagesToProcess; page += 1) {
      let pageText = String(extractedPages[page - 1] || "").trim();
      if (pdfPageNeedsOcr(pageText)) {
        const prefix = path.join(dir, `page-${page}`);
        try {
          await execFileAsync("pdftoppm", ["-f", String(page), "-l", String(page), "-r", "180", "-png", "-singlefile", pdfPath, prefix], { timeout: 30000, maxBuffer: 1024 * 1024 });
          const runOcr = async (psm) => {
            const result = await execFileAsync("tesseract", [`${prefix}.png`, "stdout", "-l", "ara+eng", "--psm", String(psm)], { timeout: 45000, maxBuffer: 2 * 1024 * 1024 });
            return String(result.stdout || "").trim();
          };
          let ocrText = await runOcr(6);
          // PSM 1 enables orientation/script detection; retry sparse or garbled
          // first-pass output so upside-down scanned pages are not discarded.
          if (pdfPageNeedsOcr(ocrText)) {
            try {
              ocrText = chooseBetterPdfPageText(ocrText, await runOcr(1));
            } catch (orientationError) {
              console.warn(`PDF page ${page} orientation-aware OCR failed:`, String(orientationError?.message || orientationError).slice(0, 120));
            }
          }
          pageText = chooseBetterPdfPageText(pageText, ocrText);
        } catch (error) {
          console.warn(`PDF page ${page} OCR failed:`, String(error?.message || error).slice(0, 120));
        }
      }
      if (pageText) output.push(`[PDF page ${page}]\\n${pageText}`);
      if (output.join("\\n").length >= MAX_TEXT_CHARS) break;
    }
    return output.join("\\n").slice(0, MAX_TEXT_CHARS);
  } catch (error) {
    console.warn("PDF text extraction/OCR failed:", String(error?.message || error).slice(0, 160));
    return "";
  } finally {
    await rm(dir, { recursive: true, force: true }).catch(() => {});
  }
}

export async function fetchPageText(inputUrl) {
  try {
    let current = inputUrl;
    let res = null;
    for (let hop = 0; hop <= REDIRECT_LIMIT; hop += 1) {
      const parsed = await validatePublicHttpUrl(current);
      if (!parsed) return null;
      res = await fetch(parsed, {
        headers: { "User-Agent": USER_AGENT, "Accept-Language": "ar,en;q=0.8" },
        signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
        redirect: "manual"
      });
      if ([301, 302, 303, 307, 308].includes(res.status)) {
        const location = res.headers.get("location");
        if (!location || hop === REDIRECT_LIMIT) return null;
        current = new URL(location, parsed).toString();
        continue;
      }
      break;
    }
    if (!res?.ok) return null;
    const contentType = String(res.headers.get("content-type") || "").toLowerCase();
    const isPdf = contentType.includes("application/pdf") || new URL(current).pathname.toLowerCase().endsWith(".pdf");
    if (!isPdf && !contentType.includes("text/html") && !contentType.includes("text/plain")) return null;
    const limit = isPdf ? MAX_PDF_BYTES : MAX_HTML_BYTES;
    const declaredLength = Number(res.headers.get("content-length") || 0);
    if (declaredLength > limit) return null;
    const bytes = await readLimitedBody(res, limit);
    if (!bytes) return null;
    if (isPdf) {
      if (bytes.length < 5 || new TextDecoder().decode(bytes.slice(0, 5)) !== "%PDF-") return null;
      const text = await pdfToText(bytes);
      if (!text || text.length < 200) return null;
      return { url: current, contentType: "application/pdf", text, fetchedAt: new Date().toISOString(), extraction: "pdf_text_or_ocr" };
    }
    const html = new TextDecoder("utf-8").decode(bytes);
    const text = htmlToText(html);
    if (!text || text.length < 200) return null;
    return { url: current, contentType, text: text.slice(0, MAX_TEXT_CHARS), fetchedAt: new Date().toISOString() };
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
  { domain: "elearnningcontent.blob.core.windows.net", weight: 1.0, name: "مكتبة كتب وزارة التربية والتعليم المصرية (CDN رسمي)" },
  { domain: "ekb.eg", weight: 0.95, name: "بنك المعرفة المصري" },
  { domain: "elearning.moe.gov.eg", weight: 0.95, name: "التعلم الإلكتروني - وزارة التربية والتعليم" },
  { domain: "ekb.moe.gov.eg", weight: 1.0, name: "المكتبة الإلكترونية - وزارة التربية والتعليم" },
  { domain: "studentbooks.moe.gov.eg", weight: 1.0, name: "مكتبة الكتب المدرسية - الوزارة" },
  { domain: "study.ekb.eg", weight: 0.95, name: "بنك المعرفة المصري - منصة التعلم" },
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
  { domain: "elfahras.com", weight: 0.5, name: "الفهرس التعليمي المصري" },
  { domain: "aloostaz.com", weight: 0.55, name: "الأستاذ" },
  { domain: "net-alem.com", weight: 0.5, name: "نت عالم" },
  { domain: "tahdiri.net", weight: 0.5, name: "تحضيري" },
  { domain: "afedne.com", weight: 0.5, name: "أفدني" },
  { domain: "highskillsacademy.com", weight: 0.55, name: "أكاديمية المهارات العالية" },
  { domain: "mlzamty.com", weight: 0.55, name: "ملزمتي - مذكرات وملخصات" },
  { domain: "daafoor.com", weight: 0.55, name: "دفور - المناهج المصرية" },
  { domain: "askaronline.net", weight: 0.55, name: "عسكر أونلاين - ملفات ومراجعات" },
  { domain: "makhsous.com", weight: 0.55, name: "منصة مخصوص - شروح" },
  { domain: "madrsah.com", weight: 0.55, name: "مدرسة دوت كوم - شروح وتدريبات" },
  { domain: "kodwa1.com", weight: 0.5, name: "قدوة" },
  { domain: "youm7.com", weight: 0.55, name: "اليوم السابع (أخبار التعليم)" },
  { domain: "nabd.com", weight: 0.5, name: "نبض" },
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
