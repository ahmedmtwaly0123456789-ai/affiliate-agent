import crypto from "node:crypto";
import {
  DEFAULT_AFFILIATE_ID,
  DEFAULT_DISCLOSURE_AR,
  buildAffiliateRedirectUrl,
  getCatalog,
  getPosts,
  matchCatalogByQuery,
  sanitizeTrackingToken
} from "../lib/catalog.js";
import { askGeminiForRecommendation, generateWithGemini, isGeminiEnabled } from "../lib/gemini.js";
import {
  getStorageMode,
  kvGetJson,
  kvListJson,
  kvSetJson,
  StorageError
} from "../lib/storage.js";
import { databaseQuery, DatabaseError, getDatabaseUrl } from "../lib/database.js";
import { handleCrmB2b } from "../lib/crm-b2b.js";
import { handleCampaigns, handleLinks, handleGo } from "../lib/affiliate-campaigns.js";

function safeCompare(a, b) {
  if (!a || !b) return false;
  const bufA = Buffer.from(String(a));
  const bufB = Buffer.from(String(b));
  if (bufA.length !== bufB.length) return false;
  return crypto.timingSafeEqual(bufA, bufB);
}

function escapeXml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function getBaseUrl(req) {
  const proto = String(req.headers["x-forwarded-proto"] || "https").split(",")[0].trim();
  const host = String(req.headers["x-forwarded-host"] || req.headers.host || "localhost").split(",")[0].trim();
  return `${proto}://${host}`;
}

const BOT_UA =
  /bot\b|bot\/|crawler|spider|slurp|preview|facebookexternalhit|whatsapp|curl|wget|python-|headless|monitor/i;

export function isAutomatedRequest(req) {
  const ua = String(req.headers["user-agent"] || "");
  return req.method === "HEAD" || BOT_UA.test(ua);
}

export function scrubQuestion(text) {
  return String(text || "")
    .replace(/https?:\/\/\S+/g, "[رابط]")
    .replace(/\S+@\S+/g, "[بريد]")
    .replace(/@\w+/g, "[مستخدم]")
    .replace(/\+?[\d٠-٩][\d٠-٩\s-]{5,}[\d٠-٩]/g, "[رقم]")
    .slice(0, 200)
    .trim();
}

async function readBody(req) {
  if (req.body && typeof req.body === "object") return req.body;
  if (typeof req.body === "string") {
    const raw = req.body.trim();
    if (!raw) return {};
    try {
      return JSON.parse(raw);
    } catch {
      return Object.fromEntries(new URLSearchParams(raw));
    }
  }
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const raw = Buffer.concat(chunks).toString("utf8").trim();
  if (!raw) return {};
  const contentType = String(req.headers["content-type"] || "");
  if (contentType.includes("application/x-www-form-urlencoded")) {
    return Object.fromEntries(new URLSearchParams(raw));
  }
  try {
    return JSON.parse(raw);
  } catch {
    return Object.fromEntries(new URLSearchParams(raw));
  }
}

function extractAdminToken(req, url) {
  const auth = String(req.headers.authorization || "");
  if (auth.startsWith("Bearer ")) return auth.slice(7).trim();
  return String(url.searchParams.get("secret") || req.headers["x-admin-secret"] || "").trim();
}

async function sendTelegram(method, payload) {
  const token = process.env.TELEGRAM_BOT_TOKEN;
  if (!token) return false;
  try {
    const res = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    return res.ok;
  } catch {
    return false;
  }

  async function recordAffiliateConversion(record) {
    if (!getDatabaseUrl()) return;
    let campaignId = null;
    let shortLinkId = null;
    if (record.click_id) {
      const clickRows = await databaseQuery(
        `SELECT campaign_id, short_link_id FROM affiliate_click_events
         WHERE click_id = $1 LIMIT 1`,
        [record.click_id]
      );
      campaignId = clickRows[0]?.campaign_id || null;
      shortLinkId = clickRows[0]?.short_link_id || null;
    }
    await databaseQuery(
      `INSERT INTO affiliate_conversions
       (transaction_id, click_id, short_link_id, campaign_id, product_id, amount, refunded)
       VALUES ($1, $2, $3, $4, $5, $6, $7)
       ON CONFLICT (transaction_id) DO NOTHING`,
      [
        record.tx_id,
        record.click_id || null,
        shortLinkId,
        campaignId,
        record.product_id,
        record.revenue_usd,
        record.refunded
      ]
    );
  }
}

function buildCategoryKeyboard() {
  return {
    inline_keyboard: [
      [
        { text: "أفضل العروض", callback_data: "cat:top" },
        { text: "لياقة وصحة", callback_data: "cat:health" }
      ],
      [
        { text: "عمل حر وبيزنس", callback_data: "cat:business" },
        { text: "تنظيم وإنتاجية", callback_data: "cat:productivity" }
      ]
    ]
  };
}

function formatFallbackReply(items, baseUrl, channel = "telegram") {
  const list = items.slice(0, 3);
  if (!list.length) {
    return `لا توجد منتجات متاحة حالياً ضمن هذا التصنيف.\n\n${DEFAULT_DISCLOSURE_AR}`;
  }
  const lines = list.map((it) => {
    const price = it.price_display ? ` (${it.price_display})` : "";
    const link = `${baseUrl}/api/r?id=${encodeURIComponent(it.id)}&ch=${encodeURIComponent(channel)}`;
    return [
      `• ${it.name}${price}`,
      `  ميزة: ${it.pro || "-"}`,
      `  عيب: ${it.con || "-"}`,
      `  الرابط: ${link}`
    ].join("\n");
  });
  return `أفضل الترشيحات المتاحة الآن:\n\n${lines.join("\n\n")}\n\n${DEFAULT_DISCLOSURE_AR}`;
}

async function computeStats() {
  const [catalog, clicks, convs] = await Promise.all([
    getCatalog({ includeInactive: true }),
    kvListJson("click:", { scope: "events", limit: 20000 }),
    kvListJson("conv:", { scope: "events", limit: 5000 })
  ]);

  const clicksByProduct = {};
  const clicksByChannel = {};
  for (const c of clicks) {
    const pid = String(c.product_id || c.id || "unknown");
    const ch = String(c.ch || "direct");
    clicksByProduct[pid] = (clicksByProduct[pid] || 0) + 1;
    clicksByChannel[ch] = (clicksByChannel[ch] || 0) + 1;
  }

  let totalConversions = 0;
  let totalRevenue = 0;
  const convByProduct = {};
  for (const cv of convs) {
    if (cv.refunded) continue;
    const count = Number(cv.conversions ?? 1);
    const rev = Number(cv.revenue_usd ?? cv.amount ?? 0);
    const pid = String(cv.catalog_id || cv.product_id || "unknown");
    totalConversions += Number.isFinite(count) ? count : 0;
    totalRevenue += Number.isFinite(rev) ? rev : 0;
    if (!convByProduct[pid]) convByProduct[pid] = { conversions: 0, revenue_usd: 0 };
    convByProduct[pid].conversions += Number.isFinite(count) ? count : 0;
    convByProduct[pid].revenue_usd += Number.isFinite(rev) ? rev : 0;
  }

  const totalClicks = clicks.length;
  const epc = totalClicks > 0 ? totalRevenue / totalClicks : 0;
  const cr = totalClicks > 0 ? (totalConversions / totalClicks) * 100 : 0;

  return {
    ok: true,
    storage: getStorageMode(),
    generated_at: new Date().toISOString(),
    totals: {
      catalog_active: catalog.filter((x) => x.active !== false).length,
      catalog_total: catalog.length,
      clicks: totalClicks,
      conversions: totalConversions,
      revenue_usd: Number(totalRevenue.toFixed(2)),
      conversion_rate_pct: Number(cr.toFixed(2)),
      epc_usd: Number(epc.toFixed(3))
    },
    clicks_by_product: clicksByProduct,
    clicks_by_channel: clicksByChannel,
    conversions_by_product: convByProduct,
    top_catalog: catalog
      .filter((x) => x.active !== false)
      .sort((a, b) => (b.dynamic_score ?? 1) - (a.dynamic_score ?? 1))
      .slice(0, 10)
      .map((x) => ({
        id: x.id,
        name: x.name,
        category: x.category,
        price_display: x.price_display || "",
        dynamic_score: x.dynamic_score ?? 1,
        clicks: clicksByProduct[x.id] || 0
      }))
  };
}

function renderRssXml({ baseUrl, catalog, posts }) {
  const siteTitle = process.env.SITE_TITLE || "مُختار — ترشيحات وأدوات رقمية منتقاة";
  const siteDesc =
    process.env.SITE_DESCRIPTION ||
    "مراجعات مختصرة وترشيحات ذكية محدثة تلقائياً لأفضل الدورات والأدوات الرقمية.";

  const entries = [];

  for (const post of posts.slice(0, 20)) {
    const link = `${baseUrl}/api/r?id=${encodeURIComponent(post.product_id || "")}&ch=rss&sub=${encodeURIComponent(post.id || "")}`;
    const pubDate = post.created_at ? new Date(post.created_at).toUTCString() : new Date().toUTCString();
    entries.push(`
    <item>
      <title>${escapeXml(post.title || post.product_name || "ترشيح اليوم")}</title>
      <link>${escapeXml(link)}</link>
      <guid isPermaLink="false">${escapeXml(post.id || link)}</guid>
      <pubDate>${escapeXml(pubDate)}</pubDate>
      <category>${escapeXml(post.category || "affiliate")}</category>
      <description>${escapeXml(post.text || post.summary || "")}</description>
    </item>`);
  }

  if (!entries.length) {
    for (const item of catalog.slice(0, 12)) {
      const link = `${baseUrl}/api/r?id=${encodeURIComponent(item.id)}&ch=rss`;
      entries.push(`
    <item>
      <title>${escapeXml(item.name)} (${escapeXml(item.price_display || "")})</title>
      <link>${escapeXml(link)}</link>
      <guid isPermaLink="false">${escapeXml(`offer-${item.id}`)}</guid>
      <pubDate>${escapeXml(new Date().toUTCString())}</pubDate>
      <category>${escapeXml(item.category || "general")}</category>
      <description>${escapeXml(`${item.description || item.pro || ""} — ميزة: ${item.pro || "-"} | عيب: ${item.con || "-"} | ${DEFAULT_DISCLOSURE_AR}`)}</description>
    </item>`);
    }
  }

  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>${escapeXml(siteTitle)}</title>
    <link>${escapeXml(baseUrl)}</link>
    <description>${escapeXml(siteDesc)}</description>
    <language>ar</language>
    <atom:link href="${escapeXml(`${baseUrl}/api/feed`)}" rel="self" type="application/rss+xml"/>
    ${entries.join("\n")}
  </channel>
</rss>`;
}

export default async function handler(req, res) {
  const baseUrl = getBaseUrl(req);
  const rawUrl = req.url || "/";
  const cleanPath = rawUrl.split("?")[0].replace(/\/+$/, "") || "/";
  const url = new URL(rawUrl, baseUrl);
  const route = url.searchParams.get("route");
  const isIndexPath = cleanPath === "/api/index.js" || cleanPath === "/index.js";

  // All endpoints share this one function (Vercel Hobby allows at most 12 per deployment)
  const section = route || cleanPath.match(/^\/(?:api\/)?(crm|b2b|campaigns|links|go)(?:\/|$)/)?.[1];
  if (section === "crm" || section === "b2b") return handleCrmB2b(req, res, section);
  if (section === "campaigns") return handleCampaigns(req, res);
  if (section === "links") return handleLinks(req, res);
  if (section === "go") return handleGo(req, res);

  // 1. Health check
  if (
    cleanPath === "/api/health" ||
    cleanPath === "/health" ||
    route === "health" ||
    (isIndexPath && !route && req.method === "GET")
  ) {
    const [catalog, posts] = await Promise.all([getCatalog(), getPosts({ limit: 50 })]);
    return res.status(200).json({
      ok: true,
      storage: getStorageMode(),
      ai: isGeminiEnabled(),
      telegram_configured: Boolean(process.env.TELEGRAM_BOT_TOKEN),
      channel_configured: Boolean(process.env.TELEGRAM_CHANNEL_ID),
      catalog_count: catalog.length,
      posts_count: posts.length,
      affiliate_id: DEFAULT_AFFILIATE_ID,
      endpoints: {
        catalog: `${baseUrl}/api/catalog`,
        posts: `${baseUrl}/api/posts`,
        feed: `${baseUrl}/api/feed`,
        redirect: `${baseUrl}/api/r?id=fit-1&ch=web`,
        postback: `${baseUrl}/api/postback`,
        stats: `${baseUrl}/api/stats`,
        telegram: `${baseUrl}/api/telegram`
      }
    });
  }

  // 2. Public ranked catalog JSON
  if ((cleanPath === "/api/catalog" || route === "catalog") && req.method === "GET") {
    const category = String(url.searchParams.get("category") || "").toLowerCase();
    const catalog = await getCatalog();
    const filtered =
      category && category !== "all"
        ? catalog.filter((x) => x.category === category)
        : catalog;
    res.setHeader("Cache-Control", "public, s-maxage=120, stale-while-revalidate=300");
    return res.status(200).json({
      ok: true,
      count: filtered.length,
      disclosure: DEFAULT_DISCLOSURE_AR,
      items: filtered.map((it) => ({
        id: it.id,
        name: it.name,
        name_en: it.name_en || it.name,
        category: it.category,
        lang: it.lang || "en",
        price_display: it.price_display || "",
        pro: it.pro || "",
        pro_en: it.pro_en || it.pro || "",
        con: it.con || "",
        con_en: it.con_en || it.con || "",
        description: it.description || "",
        description_en: it.description_en || it.description || "",
        tags: it.tags || [],
        featured: Boolean(it.featured),
        dynamic_score: it.dynamic_score ?? 1.0,
        track_url: `/api/r?id=${encodeURIComponent(it.id)}&ch=web`
      }))
    });
  }

  // 3. Public auto-generated posts JSON (for Make/Zapier/n8n/syndication)
  if ((cleanPath === "/api/posts" || route === "posts") && req.method === "GET") {
    const limit = Math.min(50, Math.max(1, Number(url.searchParams.get("limit") || 20)));
    const posts = await getPosts({ limit });
    res.setHeader("Cache-Control", "public, s-maxage=120, stale-while-revalidate=300");
    return res.status(200).json({ ok: true, count: posts.length, posts });
  }

  // 4. Live RSS 2.0 XML Feed
  if ((cleanPath === "/api/feed" || cleanPath === "/feed.xml" || route === "feed") && req.method === "GET") {
    const [catalog, posts] = await Promise.all([getCatalog(), getPosts({ limit: 25 })]);
    const xml = renderRssXml({ baseUrl, catalog, posts });
    res.setHeader("Content-Type", "application/rss+xml; charset=utf-8");
    res.setHeader("Cache-Control", "public, s-maxage=300, stale-while-revalidate=600");
    return res.status(200).send(xml);
  }

  // 5. Tracked Redirect (/api/r?id=...&ch=...&sub=...)
  if (cleanPath === "/api/r" || cleanPath === "/r" || route === "r") {
    const id = String(url.searchParams.get("id") || "").trim();
    const channel = sanitizeTrackingToken(url.searchParams.get("ch") || "direct", 48) || "direct";
    const sub = sanitizeTrackingToken(url.searchParams.get("sub") || "-", 48) || "-";
    const catalog = await getCatalog({ includeInactive: true });
    const item = catalog.find((x) => x.id === id);
    if (!item || !item.url) {
      return res.status(404).send("Offer not found");
    }

    const clickId = `${Date.now().toString(36)}_${crypto.randomBytes(4).toString("hex")}`;
    const event = {
      click_id: clickId,
      product_id: item.id,
      digistore_product_id: item.product_id || "",
      name: item.name || "",
      ch: channel,
      sub,
      country: String(req.headers["x-vercel-ip-country"] || ""),
      time: new Date().toISOString()
    };

    // Bots and link previews are redirected but not counted
    if (!isAutomatedRequest(req)) {
      console.log("CLICK", JSON.stringify(event));
      // Persist click (TTL 120 days so storage stays lean)
      try {
        const stored = await kvSetJson(`click:${clickId}`, event, {
          scope: "events",
          ttlSeconds: 120 * 86400
        });
        if (!stored && getStorageMode() !== "none") {
          return res.status(503).send("Click storage unavailable");
        }
      } catch (error) {
        if (error instanceof StorageError) {
          console.error("Click storage write failed", error);
          return res.status(503).send("Click storage unavailable");
        }
        throw error;
      }
    }

    const targetUrl = buildAffiliateRedirectUrl(item, { clickId, channel, sub });
    res.setHeader("Cache-Control", "no-store");
    return res.redirect(302, targetUrl);
  }

  // 6. Digistore24 S2S Postback / IPN Receiver
  if (
    (cleanPath === "/api/postback" || cleanPath === "/postback" || route === "postback") &&
    (req.method === "GET" || req.method === "POST")
  ) {
    const body = req.method === "POST" ? await readBody(req) : {};
    const params = {
      ...Object.fromEntries(url.searchParams.entries()),
      ...body
    };

    const configuredSecret = process.env.POSTBACK_SECRET || "";
    const providedSecret = String(params.secret || params.token || req.headers["x-postback-secret"] || "");
    if (!configuredSecret) {
      return res.status(503).send("POSTBACK_SECRET is not configured");
    }
    if (!safeCompare(providedSecret, configuredSecret)) {
      return res.status(401).send("Unauthorized");
    }

    const eventType = String(params.event || params.transaction_type || params.type || "payment").toLowerCase();
    if (eventType === "connection_test" || eventType === "test") {
      return res.status(200).send("OK");
    }

    const txId =
      sanitizeTrackingToken(params.tx || params.transaction_id || params.order_id || params.purchase_id || "", 80) ||
      `${Date.now().toString(36)}_${crypto.randomBytes(4).toString("hex")}`;

    const rawProductId = String(params.product_id || params.item_id || "").trim();
    const clickId = sanitizeTrackingToken(params.cid || params.click_id || "", 64);
    const channel = sanitizeTrackingToken(params.sid1 || params.cam || params.ch || "digistore24", 48);
    const amountRaw = Number(
      params.amount ?? params.earning_amount ?? params.revenue_usd ?? params.revenue ?? params.gross_amount ?? 0
    );
    const revenueUsd = Number.isFinite(amountRaw) ? amountRaw : 0;
    const isRefund = /refund|chargeback|cancel|revoke/.test(eventType);

    // Match back to catalog item ID
    const catalog = await getCatalog({ includeInactive: true });
    const matched = catalog.find(
      (x) => x.id === rawProductId || (x.product_id && x.product_id === rawProductId)
    );

    let existing = null;
    try {
      existing = await kvGetJson(`conv:${txId}`, { scope: "events" });
    } catch (error) {
      if (error instanceof StorageError) {
        console.error("Conversion storage read failed", error);
        return res.status(503).send("Conversion storage unavailable");
      }
      throw error;
    }
    if (existing && !isRefund) {
      return res.status(200).send("OK");
    }

    const record = {
      tx_id: txId,
      event: eventType,
      product_id: matched ? matched.id : rawProductId || "unknown",
      catalog_id: matched ? matched.id : "",
      digistore_product_id: matched?.product_id || rawProductId,
      click_id: clickId,
      ch: channel,
      conversions: isRefund ? 0 : 1,
      revenue_usd: isRefund ? 0 : Number(revenueUsd.toFixed(2)),
      refunded: isRefund,
      time: new Date().toISOString()
    };

    console.log("POSTBACK", JSON.stringify(record));
    try {
      const stored = await kvSetJson(`conv:${txId}`, record, {
        scope: "events",
        ttlSeconds: 365 * 86400
      });
      if (!stored) {
        return res.status(503).send("Conversion storage unavailable");
      }
      try {
        await recordAffiliateConversion(record);
      } catch (error) {
        if (error instanceof DatabaseError) {
          console.error("Affiliate conversion database write failed", error);
          return res.status(503).send("Conversion database unavailable");
        }
        throw error;
      }
    } catch (error) {
      if (error instanceof StorageError) {
        console.error("Conversion storage write failed", error);
        return res.status(503).send("Conversion storage unavailable");
      }
      throw error;
    }

    const adminChatId = process.env.TELEGRAM_CHAT_ID;
    if (adminChatId && process.env.TELEGRAM_BOT_TOKEN) {
      const emoji = isRefund ? "↩️" : "💰";
      const label = isRefund ? "استرداد / إلغاء عملية" : "عملية بيع جديدة!";
      const msg = [
        `${emoji} ${label}`,
        `المنتج: ${matched?.name || rawProductId || "غير محدد"}`,
        `العمولة/المبلغ: $${revenueUsd.toFixed(2)}`,
        `القناة: ${channel}`,
        `رقم العملية: ${txId}`
      ].join("\n");
      await sendTelegram("sendMessage", { chat_id: adminChatId, text: msg });
    }

    return res.status(200).send("OK");
  }

  // 7. Protected Admin Stats API
  if ((cleanPath === "/api/stats" || route === "stats") && req.method === "GET") {
    const adminSecret = process.env.ADMIN_SECRET || "";
    if (!adminSecret) {
      return res.status(503).json({
        ok: false,
        error: "ADMIN_SECRET is not configured in environment variables."
      });
    }
    const provided = extractAdminToken(req, url);
    if (!safeCompare(provided, adminSecret)) {
      return res.status(401).json({ ok: false, error: "Unauthorized" });
    }
    try {
      const stats = await computeStats();
      return res.status(200).json(stats);
    } catch (error) {
      if (error instanceof StorageError) {
        console.error("Stats storage unavailable", error);
        return res.status(503).json({
          ok: false,
          error: "Statistics storage is temporarily unavailable."
        });
      }
      throw error;
    }
  }

  // 8. Telegram Bot Webhook
  if (
    (cleanPath === "/api/telegram" ||
      cleanPath === "/telegram" ||
      route === "telegram" ||
      (isIndexPath && req.method === "POST")) &&
    req.method === "POST"
  ) {
    const expectedWebhookSecret = process.env.TELEGRAM_WEBHOOK_SECRET || "";
    const providedWebhookSecret = String(req.headers["x-telegram-bot-api-secret-token"] || "");
    if (!expectedWebhookSecret) {
      return res.status(503).send("TELEGRAM_WEBHOOK_SECRET is not configured");
    }
    if (!safeCompare(providedWebhookSecret, expectedWebhookSecret)) {
      return res.status(401).send("Unauthorized");
    }

    const body = await readBody(req);
    const catalog = await getCatalog();
    const adminChatId = String(process.env.TELEGRAM_CHAT_ID || "").trim();

    // Handle inline button taps
    if (body.callback_query) {
      const cb = body.callback_query;
      const chatId = cb.message?.chat?.id;
      const data = String(cb.data || "");
      await sendTelegram("answerCallbackQuery", { callback_query_id: cb.id });
      if (!chatId) return res.status(200).send("OK");

      if (data.startsWith("cat:")) {
        const cat = data.slice(4);
        const filtered =
          cat === "top"
            ? catalog.slice(0, 3)
            : catalog.filter((x) => x.category === cat);
        const text = formatFallbackReply(filtered.length ? filtered : catalog.slice(0, 3), baseUrl, "telegram");
        await sendTelegram("sendMessage", {
          chat_id: chatId,
          text,
          disable_web_page_preview: false
        });
      }
      return res.status(200).send("OK");
    }

    const msg = body.message || body.edited_message;
    const chatId = msg?.chat?.id;
    const text = String(msg?.text || "").trim();
    if (!chatId || !text) return res.status(200).send("OK");

    const isAdmin = Boolean(adminChatId && String(chatId) === adminChatId);

    // /start welcome menu
    if (text === "/start" || text.startsWith("/start ")) {
      const welcome = [
        "أهلاً بك! أنا مساعد الترشيحات الذكي.",
        "اكتب لي ما تبحث عنه (مثلاً: برنامج لياقة، كورس عمل حر، أداة تنظيم وقت) أو اختر من الأقسام بالأسفل:",
        "",
        `تصفّح الموقع مباشرة: ${baseUrl}`
      ].join("\n");
      await sendTelegram("sendMessage", {
        chat_id: chatId,
        text: welcome,
        reply_markup: buildCategoryKeyboard()
      });
      return res.status(200).send("OK");
    }

    // Admin commands
    if (isAdmin && text === "/help_admin") {
      const help = [
        "أوامر المشرف:",
        "/stats — إحصائيات النقرات والمبيعات والإيرادات",
        "/top — أعلى المنتجات أداءً حسب dynamic_score",
        "/post — توليد منشور تسويقي جديد فوراً"
      ].join("\n");
      await sendTelegram("sendMessage", { chat_id: chatId, text: help });
      return res.status(200).send("OK");
    }

    if (isAdmin && text === "/stats") {
      const stats = await computeStats();
      const topChannels = Object.entries(stats.clicks_by_channel)
        .sort((a, b) => b[1] - a[1])
        .slice(0, 5)
        .map(([k, v]) => `• ${k}: ${v}`)
        .join("\n") || "لا توجد بيانات بعد";

      const report = [
        "📊 الإحصائيات الفورية",
        `التخزين: ${stats.storage}`,
        `المنتجات النشطة: ${stats.totals.catalog_active}/${stats.totals.catalog_total}`,
        `النقرات: ${stats.totals.clicks}`,
        `المبيعات: ${stats.totals.conversions}`,
        `الإيرادات: $${stats.totals.revenue_usd.toFixed(2)}`,
        `معدل التحويل: ${stats.totals.conversion_rate_pct}% | EPC: $${stats.totals.epc_usd}`,
        "",
        "النقرات حسب القناة:",
        topChannels
      ].join("\n");
      await sendTelegram("sendMessage", { chat_id: chatId, text: report });
      return res.status(200).send("OK");
    }

    if (isAdmin && text === "/top") {
      const lines = catalog
        .slice(0, 6)
        .map((x, i) => `${i + 1}. ${x.name} — Score: ${(x.dynamic_score ?? 1).toFixed(2)} (${x.category})`)
        .join("\n");
      await sendTelegram("sendMessage", {
        chat_id: chatId,
        text: `🏆 أعلى المنتجات أداءً:\n\n${lines || "لا توجد منتجات"}`
      });
      return res.status(200).send("OK");
    }

    if (isAdmin && text === "/post") {
      const pick = catalog[0];
      if (!pick) {
        await sendTelegram("sendMessage", { chat_id: chatId, text: "لا توجد منتجات نشطة حالياً." });
        return res.status(200).send("OK");
      }
      const trackLink = `${baseUrl}/api/r?id=${encodeURIComponent(pick.id)}&ch=tg_channel`;
      const prompt = [
        "اكتب منشوراً تسويقياً قصيراً وجذاباً باللغة العربية لقناة تيليجرام حول المنتج التالي.",
        "اذكر ميزة واضحة وملاحظة صريحة واحدة بدون مبالغة.",
        `المنتج: ${pick.name} (${pick.price_display || ""})`,
        `ميزة: ${pick.pro || "-"} | ملاحظة: ${pick.con || "-"}`,
        `الرابط: ${trackLink}`,
        `اختم بجملة الإفصاح حرفياً: ${DEFAULT_DISCLOSURE_AR}`
      ].join("\n");
      const generated =
        (await generateWithGemini(prompt)) ||
        `✨ ترشيح اليوم: ${pick.name} (${pick.price_display || ""})\n\n✅ ${pick.pro || ""}\n⚠️ ${pick.con || ""}\n\n🔗 ${trackLink}\n\n${DEFAULT_DISCLOSURE_AR}`;
      await sendTelegram("sendMessage", { chat_id: chatId, text: generated });
      return res.status(200).send("OK");
    }

    // Keep an anonymised copy (no chat id) for 30 days to suggest article topics
    if (!isAdmin && !text.startsWith("/")) {
      const key = `q:${Date.now().toString(36)}_${crypto.randomBytes(4).toString("hex")}`;
      try {
        await kvSetJson(key, { text: scrubQuestion(text) }, {
          scope: "events",
          ttlSeconds: 30 * 86400
        });
      } catch (error) {
        if (error instanceof StorageError) {
          console.error("Question storage write failed", error);
        } else {
          throw error;
        }
      }
    }

    // Standard AI or keyword recommendation
    const aiReply = await askGeminiForRecommendation(catalog, text, baseUrl);
    const reply = aiReply || formatFallbackReply(matchCatalogByQuery(catalog, text), baseUrl, "telegram");
    await sendTelegram("sendMessage", {
      chat_id: chatId,
      text: reply,
      reply_markup: buildCategoryKeyboard()
    });
    return res.status(200).send("OK");
  }

  return res.status(404).json({ ok: false, error: "Not found" });
}
