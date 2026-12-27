import fs from "node:fs";
import path from "node:path";
import { kvGetJson, StorageError } from "./storage.js";

export const DEFAULT_AFFILIATE_ID =
  process.env.DIGISTORE24_ID || "ahmedmtwaly012345678a793";

export const DEFAULT_DISCLOSURE_AR =
  process.env.DEFAULT_DISCLOSURE_AR ||
  "إفصاح: قد نحصل على عمولة صغيرة عند الشراء عبر الروابط التالية دون أي تكلفة إضافية عليك.";

export const CATALOG_URL =
  process.env.CATALOG_URL ||
  "https://raw.githubusercontent.com/ahmedmtwaly0123456789-ai/affiliate-agent/main/catalog.json";

const FALLBACK_ITEMS = [
  {
    id: "fit-1",
    product_id: "283791",
    name: "برنامج لياقة وتغذية منزلية متكامل",
    name_en: "Home Fitness & Nutrition Program",
    category: "health",
    lang: "en",
    price_display: "$49",
    pro: "خطة عملية يومية ومناسبة للمبتدئين",
    con: "المحتوى الأساسي بالإنجليزية",
    tags: ["لياقة", "صحة", "وزن", "fitness", "health"],
    url: `https://www.digistore24.com/redir/283791/${DEFAULT_AFFILIATE_ID}/`,
    priority: 1.1,
    dynamic_score: 1.1,
    active: true
  },
  {
    id: "biz-1",
    product_id: "461466",
    name: "دورة وأدوات بناء العمل الحر أونلاين",
    name_en: "Online Freelance & Digital Business Kit",
    category: "business",
    lang: "en",
    price_display: "$67",
    pro: "شرح خطوة بخطوة لبناء مصدر دخل رقمي",
    con: "يتطلب وقتاً وتطبيقاً عملياً",
    tags: ["عمل", "ربح", "بيزنس", "business", "income"],
    url: `https://www.digistore24.com/redir/461466/${DEFAULT_AFFILIATE_ID}/`,
    priority: 1.2,
    dynamic_score: 1.2,
    active: true
  },
  {
    id: "prod-1",
    product_id: "399234",
    name: "نظام تنظيم الوقت ورفع الإنتاجية",
    name_en: "Time Management & Productivity System",
    category: "productivity",
    lang: "en",
    price_display: "$37",
    pro: "سهل الاستخدام ويوفر ساعات أسبوعياً",
    con: "بعض الميزات الإضافية مدفوعة",
    tags: ["وقت", "إنتاجية", "تنظيم", "productivity", "focus"],
    url: `https://www.digistore24.com/redir/399234/${DEFAULT_AFFILIATE_ID}/`,
    priority: 1.0,
    dynamic_score: 1.0,
    active: true
  }
];

let cachedCatalog = null;
let cachedCatalogAt = 0;
let cachedPosts = null;
let cachedPostsAt = 0;
const CACHE_TTL_MS = 3 * 60 * 1000;

export function sanitizeTrackingToken(value, maxLen = 64) {
  return String(value || "")
    .trim()
    .replace(/[^A-Za-z0-9._,-]/g, "_")
    .replace(/_+/g, "_")
    .replace(/^_|_$/g, "")
    .slice(0, maxLen);
}

export function normalizeCatalogPayload(raw, affiliateId = DEFAULT_AFFILIATE_ID) {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.items)
      ? raw.items
      : [];

  return list
    .map((item) => {
      if (!item || !item.id) return null;
      const productId = item.product_id ? String(item.product_id).trim() : "";
      const url =
        item.url ||
        (productId
          ? `https://www.digistore24.com/redir/${encodeURIComponent(productId)}/${encodeURIComponent(affiliateId)}/`
          : "");
      if (!url) return null;
      const priority = Number(item.priority ?? 1.0);
      const dynamicScore = Number(item.dynamic_score ?? priority);
      return {
        ...item,
        id: String(item.id).trim(),
        product_id: productId,
        category: String(item.category || "general").toLowerCase(),
        url,
        priority: Number.isFinite(priority) ? priority : 1.0,
        dynamic_score: Number.isFinite(dynamicScore) ? dynamicScore : 1.0,
        active: item.active !== false
      };
    })
    .filter(Boolean);
}

export function rankActiveCatalog(items) {
  return items
    .filter((item) => item.active !== false)
    .sort((a, b) => (b.dynamic_score ?? 1) - (a.dynamic_score ?? 1));
}

export function buildAffiliateRedirectUrl(item, { clickId = "", channel = "direct", sub = "" } = {}) {
  const baseUrl = item.url;
  try {
    const parsed = new URL(baseUrl);
    if (parsed.hostname.includes("digistore24.com")) {
      const cam = sanitizeTrackingToken(channel || "direct", 64);
      const cid = sanitizeTrackingToken(clickId, 64);
      const sid2 = sanitizeTrackingToken(sub, 64);
      if (cam && !parsed.searchParams.has("cam")) parsed.searchParams.set("cam", cam);
      if (cid) parsed.searchParams.set("cid", cid);
      if (cam) parsed.searchParams.set("sid1", cam);
      if (sid2 && sid2 !== "-") parsed.searchParams.set("sid2", sid2);
    }
    return parsed.toString();
  } catch {
    return baseUrl;
  }
}

function readLocalJson(relativePath) {
  try {
    const abs = path.join(process.cwd(), relativePath);
    if (!fs.existsSync(abs)) return null;
    return JSON.parse(fs.readFileSync(abs, "utf8"));
  } catch {
    return null;
  }
}

export async function getCatalog({ includeInactive = false } = {}) {
  const now = Date.now();
  let items = null;

  if (cachedCatalog && now - cachedCatalogAt < CACHE_TTL_MS) {
    items = cachedCatalog;
  } else {
    // 1. Live cloud KV (updated by self-learning & discovery workflows)
    let kvData = null;
    try {
      kvData = await kvGetJson("ACTIVE_CATALOG", { scope: "catalog" });
    } catch (error) {
      if (error instanceof StorageError) {
        console.error("ACTIVE_CATALOG storage read failed; using bundled catalog", error);
      } else {
        throw error;
      }
    }
    if (kvData) {
      const normalized = normalizeCatalogPayload(kvData);
      if (normalized.length) items = normalized;
    }

    // 2. Local bundled catalog.json (always in sync with Vercel deployment)
    if (!items) {
      const localData = readLocalJson(process.env.CATALOG_FILE || "catalog.json");
      if (localData) {
        const normalized = normalizeCatalogPayload(localData);
        if (normalized.length) items = normalized;
      }
    }

    // 3. Remote GitHub raw fallback
    if (!items) {
      try {
        const res = await fetch(CATALOG_URL, { cache: "no-store" });
        if (res.ok) {
          const remote = await res.json();
          const normalized = normalizeCatalogPayload(remote);
          if (normalized.length) items = normalized;
        }
      } catch {
        // fall through to embedded fallback
      }
    }

    if (!items) {
      items = normalizeCatalogPayload(FALLBACK_ITEMS);
    }

    cachedCatalog = items;
    cachedCatalogAt = now;
  }

  return includeInactive ? items : rankActiveCatalog(items);
}

export async function getPosts({ limit = 20 } = {}) {
  const now = Date.now();
  let posts = null;

  if (cachedPosts && now - cachedPostsAt < CACHE_TTL_MS) {
    posts = cachedPosts;
  } else {
    const localData = readLocalJson("data/posts.json");
    if (Array.isArray(localData?.posts)) {
      posts = localData.posts;
    } else if (Array.isArray(localData)) {
      posts = localData;
    } else {
      posts = [];
    }
    cachedPosts = posts;
    cachedPostsAt = now;
  }

  return posts.slice(0, limit);
}

export function matchCatalogByQuery(catalog, text) {
  const q = String(text || "").toLowerCase();
  if (!q.trim()) return catalog.slice(0, 3);

  const scored = catalog.map((item) => {
    let score = (item.dynamic_score ?? 1.0) * 0.1;
    const category = String(item.category || "").toLowerCase();
    const tags = Array.isArray(item.tags) ? item.tags.map((t) => String(t).toLowerCase()) : [];
    const haystack = `${item.name || ""} ${item.name_en || ""} ${item.description || ""} ${item.pro || ""} ${category} ${tags.join(" ")}`.toLowerCase();

    if (category === "health" && /لياقة|صحة|وزن|تغذية|تمارين|health|fit|weight|diet/.test(q)) score += 5;
    if (category === "business" && /ربح|عمل|بيزنس|تسويق|دخل|مشروع|business|money|freelance|income/.test(q)) score += 5;
    if (category === "productivity" && /وقت|إنتاجية|تنظيم|تركيز|مهام|productivity|focus|time|task/.test(q)) score += 5;
    if (category === "software" && /برنامج|أداة|تطبيق|software|tool|app|ai|ذكاء/.test(q)) score += 5;
    if (category === "education" && /دورة|كورس|تعلم|course|learn|study/.test(q)) score += 5;

    for (const tag of tags) {
      if (tag && q.includes(tag)) score += 3;
    }
    for (const word of q.split(/\s+/)) {
      if (word.length >= 3 && haystack.includes(word)) score += 1.2;
    }
    return { item, score };
  });

  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, 3).map((x) => x.item);
}
