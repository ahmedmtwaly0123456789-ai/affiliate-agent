const CATALOG = [
  {
    id: "hp-1",
    name: "سماعة لاسلكية للمكالمات",
    price_display: "$120",
    pro: "عزل ضوضاء واضح للمكالمات",
    con: "البطارية متوسطة",
    url: "https://example.com/offer/hp-1"
  },
  {
    id: "cf-1",
    name: "ماكينة قهوة مقطرة منزلية",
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

export default async function handler(req, res) {
  const host = req.headers.host || "localhost";
  const url = new URL(req.url || "/", `https://${host}`);
  const route = url.searchParams.get("route");
  const pathname = url.pathname.replace(/\/+$/, "") || "/";

  if (pathname === "/api/health" || pathname === "/health" || route === "health") {
    return res.status(200).json({ ok: true });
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
    const lines = CATALOG.map(
      (it) => `• ${it.name} (${it.price_display})\n${base}/api/r?id=${it.id}`
    ).join("\n");

    const reply = `ترشيحاتنا:\n${lines}\n${DISCLOSURE}`;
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
