const AFFILIATE_ID = process.env.DIGISTORE24_ID || "ahmedmtwaly012345678a793";
const CATALOG_URL =
  process.env.CATALOG_URL ||
  "https://raw.githubusercontent.com/ahmedmtwaly0123456789-ai/affiliate-agent/main/catalog.json";

const FALLBACK_CATALOG = [
  {
    id: "fit-1",
    name: "برنامج لياقة وتغذية منزلية",
    category: "health",
    lang: "en",
    price_display: "$49",
    pro: "خطة عملية يومية ومناسبة للمبتدئين",
    con: "المحتوى الأساسي بالإنجليزية",
    url: `https://www.digistore24.com/redir/283791/${AFFILIATE_ID}/`
  },
  {
    id: "biz-1",
    name: "دورة وأدوات بدء العمل الحر أونلاين",
    category: "business",
    lang: "en",
    price_display: "$67",
    pro: "شرح خطوة بخطوة لبناء مصدر دخل رقمي",
    con: "يتطلب وقتًا وتطبيقًا عمليًا",
    url: `https://www.digistore24.com/redir/461466/${AFFILIATE_ID}/`
  },
  {
    id: "prod-1",
    name: "أداة تنظيم الوقت والإنتاجية",
    category: "productivity",
    lang: "en",
    price_display: "$37",
    pro: "سهل الاستخدام ويوفر ساعات أسبوعيًا",
    con: "بعض الميزات الإضافية مدفوعة",
    url: `https://www.digistore24.com/redir/399234/${AFFILIATE_ID}/`
  }
];

const DISCLOSURE =
  process.env.DEFAULT_DISCLOSURE_AR ||
  "إفصاح: قد نحصل على عمولة عند الشراء عبر الروابط التالية.";

let cachedCatalog = null;
let cacheTime = 0;

async function getCatalog() {
  const now = Date.now();
  if (cachedCatalog && now - cacheTime < 5 * 60 * 1000) {
    return cachedCatalog;
  }
  try {
    const res = await fetch(CATALOG_URL, { cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data) && data.length > 0) {
        cachedCatalog = data
          .map((item) => ({
            ...item,
            url:
              item.url ||
              (item.product_id
                ? `https://www.digistore24.com/redir/${item.product_id}/${AFFILIATE_ID}/`
                : "")
          }))
          .filter((item) => item && item.id && item.url);
        if (cachedCatalog.length > 0) {
          cacheTime = now;
          return cachedCatalog;
        }
      }
    }
  } catch {
    // Fallback to local catalog if GitHub raw is unreachable or invalid JSON
  }
  return FALLBACK_CATALOG;
}

async function readJsonBody(req) {
  if (req.body && typeof req.body === "object") return req.body;
  if (typeof req.body === "string") {
    try {
      return JSON.parse(req.body || "{}");
    } catch {
      return {};
    }
  }
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const raw = Buffer.concat(chunks).toString("utf8").trim();
  if (!raw) return {};
  try {
    return JSON.parse(raw);
  } catch {
    return {};
  }
}

function buildFallbackReply(catalog, text, base) {
  const q = text.toLowerCase();
  let matches = catalog;

  if (
    q.includes("لياقة") ||
    q.includes("صحة") ||
    q.includes("وزن") ||
    q.includes("health") ||
    q.includes("fit")
  ) {
    matches = catalog.filter((it) => it.category === "health");
  } else if (
    q.includes("ربح") ||
    q.includes("عمل") ||
    q.includes("بيزنس") ||
    q.includes("business")
  ) {
    matches = catalog.filter((it) => it.category === "business");
  } else if (
    q.includes("وقت") ||
    q.includes("إنتاجية") ||
    q.includes("تنظيم") ||
    q.includes("productivity")
  ) {
    matches = catalog.filter((it) => it.category === "productivity");
  }

  if (!matches.length) matches = catalog;

  const lines = matches
    .slice(0, 3)
    .map(
      (it) =>
        `• ${it.name} (${it.price_display || ""})\n  ميزة: ${it.pro || "-"} | عيب: ${it.con || "-"}\n  الرابط: ${base}/api/r?id=${it.id}&ch=telegram`
    )
    .join("\n\n");

  return `ترشيحاتنا حسب طلبك:\n\n${lines}\n\n${DISCLOSURE}`;
}

async function askGeminiForReply(catalog, text, base) {
  const keys = [
    process.env.GEMINI_API_KEY,
    process.env.GEMINI_API_KEY_FALLBACK
  ].filter(Boolean);
  if (!keys.length) return null;

  const catalogText = catalog
    .map(
      (it) =>
        `- id: ${it.id} | التصنيف: ${it.category || "general"} | اللغة: ${it.lang || "en"} | الاسم: ${it.name} | السعر: ${it.price_display || ""} | ميزة: ${it.pro || ""} | عيب: ${it.con || ""} | رابط التحويل: ${base}/api/r?id=${it.id}&ch=telegram`
    )
    .join("\n");

  const prompt = [
    "أنت مساعد ترشيح منتجات بالعربية بأسلوب مختصر ومباشر.",
    "اختر المنتج الأنسب من الكتالوج فقط بناءً على رسالة المستخدم.",
    "استخدم روابط التحويل المذكورة في الكتالوج حرفيًا ولا تخترع روابط جديدة.",
    "اختم الرد دائمًا بجملة الإفصاح التالية حرفيًا:",
    DISCLOSURE,
    "\nالكتالوج:\n" + catalogText,
    "\nرسالة المستخدم: " + text
  ].join("\n");

  for (const apiKey of keys) {
    try {
      const response = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=${encodeURIComponent(apiKey)}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contents: [{ role: "user", parts: [{ text: prompt }] }]
          })
        }
      );

      if (!response.ok) continue;
      const data = await response.json();
      const candidate = data?.candidates?.[0]?.content?.parts?.[0]?.text;
      if (candidate && candidate.trim()) return candidate.trim();
    } catch {
      continue;
    }
  }
  return null;
}

export default async function handler(req, res) {
  const host = req.headers.host || "localhost";
  const rawUrl = req.url || "/";
  const cleanPath = rawUrl.split("?")[0].replace(/\/+$/, "") || "/";
  const url = new URL(rawUrl, `https://${host}`);
  const route = url.searchParams.get("route");
  const isIndexPath = cleanPath === "/api/index.js" || cleanPath === "/index.js";

  if (
    cleanPath === "/api/health" ||
    cleanPath === "/health" ||
    route === "health" ||
    (isIndexPath && !route && req.method === "GET")
  ) {
    const catalog = await getCatalog();
    return res.status(200).json({
      ok: true,
      rawUrl,
      cleanPath,
      ai: Boolean(process.env.GEMINI_API_KEY),
      catalog_count: catalog.length,
      affiliate_id: AFFILIATE_ID
    });
  }

  if (cleanPath === "/api/r" || cleanPath === "/r" || route === "r") {
    const id = url.searchParams.get("id");
    const catalog = await getCatalog();
    const item = catalog.find((x) => x.id === id);
    if (!item || !item.url) return res.status(404).send("Not found");

    console.log(
      "CLICK",
      JSON.stringify({
        id: item.id,
        name: item.name || "",
        ch: url.searchParams.get("ch") || "direct",
        sub: url.searchParams.get("sub") || "-",
        time: new Date().toISOString()
      })
    );

    return res.redirect(302, item.url);
  }

  if (
    (cleanPath === "/api/telegram" ||
      cleanPath === "/telegram" ||
      route === "telegram" ||
      (isIndexPath && req.method === "POST")) &&
    req.method === "POST"
  ) {
    const body = await readJsonBody(req);
    const msg = body.message || body.edited_message;
    const chatId = msg?.chat?.id;
    const text = String(msg?.text || "").trim();

    if (!chatId || !text) return res.status(200).send("OK");

    const base = `https://${host}`;
    const catalog = await getCatalog();
    const aiReply = await askGeminiForReply(catalog, text, base);
    const reply = aiReply || buildFallbackReply(catalog, text, base);
    const token = process.env.TELEGRAM_BOT_TOKEN;

    if (token) {
      await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chat_id: chatId, text: reply })
      });
    }

    return res.status(200).send("OK");
  }

  return res.status(404).send("Not found");
}
