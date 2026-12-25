const CATALOG = [
  {
    id: "hp-1",
    name: "سماعة لاسلكية للمكالمات",
    category: "audio",
    price_display: "$120",
    pro: "عزل ضوضاء واضح للمكالمات",
    con: "البطارية متوسطة",
    url: "https://example.com/offer/hp-1"
  },
  {
    id: "cf-1",
    name: "ماكينة قهوة مقطرة منزلية",
    category: "coffee",
    price_display: "$95",
    pro: "تحضير سريع وسهل التنظيف",
    con: "تحتاج فلاتر ورقية",
    url: "https://example.com/offer/cf-1"
  }
];

const DISCLOSURE =
  process.env.DEFAULT_DISCLOSURE_AR ||
  "إفصاح: قد نحصل على عمولة عند الشراء عبر الروابط التالية.";

async function readJsonBody(req) {
  if (req.body && typeof req.body === "object") {
    return req.body;
  }
  if (typeof req.body === "string") {
    try {
      return JSON.parse(req.body || "{}");
    } catch {
      return {};
    }
  }
  const chunks = [];
  for await (const chunk of req) {
    chunks.push(chunk);
  }
  const raw = Buffer.concat(chunks).toString("utf8").trim();
  if (!raw) return {};
  try {
    return JSON.parse(raw);
  } catch {
    return {};
  }
}

function buildFallbackReply(text, base) {
  const q = text.toLowerCase();
  let matches = CATALOG;

  if (q.includes("سماعة") || q.includes("مكالمات") || q.includes("صوت") || q.includes("headset")) {
    matches = CATALOG.filter((it) => it.id === "hp-1");
  } else if (q.includes("قهوة") || q.includes("مقطرة") || q.includes("coffee")) {
    matches = CATALOG.filter((it) => it.id === "cf-1");
  }

  const lines = matches
    .map(
      (it) =>
        `• ${it.name} (${it.price_display})\n  ميزة: ${it.pro} | عيب: ${it.con}\n  الرابط: ${base}/api/r?id=${it.id}`
    )
    .join("\n\n");

  return `ترشيحاتنا حسب طلبك:\n\n${lines}\n\n${DISCLOSURE}`;
}

async function askGeminiForReply(text, base) {
  const keys = [process.env.GEMINI_API_KEY, process.env.GEMINI_API_KEY_FALLBACK].filter(Boolean);
  if (!keys.length) return null;

  const catalogText = CATALOG.map(
    (it) =>
      `- id: ${it.id} | الاسم: ${it.name} | السعر: ${it.price_display} | ميزة: ${it.pro} | عيب: ${it.con} | رابط التحويل: ${base}/api/r?id=${it.id}`
  ).join("\n");

  const prompt = [
    "أنت مساعد ترشيح منتجات بالعربية بأسلوب مختصر ومباشر.",
    "اختر المنتج الأنسب من الكتالوج فقط بناءً على رسالة المستخدم (وإذا كانت الرسالة عامة مثل 'مرحبا' أو 'أريد ترشيح' اطرح سؤالًا واحدًا قصيرًا عن الميزانية أو الاستخدام مع ذكر أقرب خيار).",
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
      if (candidate && candidate.trim()) {
        return candidate.trim();
      }
    } catch {
      continue;
    }
  }

  return null;
}

export default async function handler(req, res) {
  const host = req.headers.host || "localhost";
  const url = new URL(req.url || "/", `https://${host}`);
  const route = url.searchParams.get("route");
  const pathname = url.pathname.replace(/\/+$/, "") || "/";

  if (pathname === "/api/health" || pathname === "/health" || route === "health") {
    return res.status(200).json({ ok: true, ai: Boolean(process.env.GEMINI_API_KEY) });
  }

  if (pathname === "/api/r" || pathname === "/r" || route === "r") {
    const id = url.searchParams.get("id");
    const item = CATALOG.find((x) => x.id === id);
    if (!item) return res.status(404).send("Not found");
    return res.redirect(302, item.url);
  }

  if (
    (pathname === "/api/telegram" || pathname === "/telegram" || route === "telegram") &&
    req.method === "POST"
  ) {
    const body = await readJsonBody(req);
    const msg = body.message || body.edited_message;
    const chatId = msg?.chat?.id;
    const text = String(msg?.text || "").trim();

    if (!chatId || !text) {
      return res.status(200).send("OK");
    }

    const base = `https://${host}`;
    const aiReply = await askGeminiForReply(text, base);
    const reply = aiReply || buildFallbackReply(text, base);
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
