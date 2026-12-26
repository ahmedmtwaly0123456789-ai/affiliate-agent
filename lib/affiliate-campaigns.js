import crypto from "node:crypto";
import { databaseQuery, DatabaseError, getDatabaseUrl } from "./database.js";

const CAMPAIGN_FIELDS = [
  "name",
  "objective",
  "budget",
  "channel",
  "status",
  "product_ids",
  "starts_at",
  "ends_at",
  "metadata"
];

export class ConfigurationError extends Error {
  constructor(message) {
    super(message);
    this.name = "ConfigurationError";
  }
}

function safeCompare(a, b) {
  if (!a || !b) return false;
  const aBuffer = Buffer.from(String(a));
  const bBuffer = Buffer.from(String(b));
  return aBuffer.length === bBuffer.length && crypto.timingSafeEqual(aBuffer, bBuffer);
}

function adminSecret(req) {
  const authorization = String(req.headers.authorization || "");
  if (authorization.startsWith("Bearer ")) return authorization.slice(7).trim();
  return String(req.headers["x-crm-admin-secret"] || "").trim();
}

function requireAdmin(req) {
  const configured = String(process.env.CRM_ADMIN_SECRET || "").trim();
  if (!configured) throw new ConfigurationError("CRM_ADMIN_SECRET is not configured");
  if (!safeCompare(adminSecret(req), configured)) throw new Error("Unauthorized");
}

function cleanBody(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) return {};
  return body;
}

function normalizePayload(body, { partial = false } = {}) {
  const input = cleanBody(body);
  const output = {};
  for (const field of CAMPAIGN_FIELDS) {
    if (Object.prototype.hasOwnProperty.call(input, field)) output[field] = input[field];
  }
  if (!partial && (!output.name || String(output.name).trim() === "")) {
    throw new Error("Missing required field: name");
  }
  if (!Object.keys(output).length) throw new Error("No supported fields provided");
  return output;
}

async function readBody(req) {
  if (req.body && typeof req.body === "object") return req.body;
  if (typeof req.body === "string") {
    try {
      return JSON.parse(req.body);
    } catch {
      return Object.fromEntries(new URLSearchParams(req.body));
    }
  }
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const raw = Buffer.concat(chunks).toString("utf8").trim();
  if (!raw) return {};
  try {
    return JSON.parse(raw);
  } catch {
    return Object.fromEntries(new URLSearchParams(raw));
  }
}

function parseUrl(req, url) {
  const base = `https://${String(req.headers["x-forwarded-host"] || req.headers.host || "localhost")}`;
  return new URL(url || "/", base);
}

async function listCampaigns(url) {
  const limit = Math.min(100, Math.max(1, Number(url.searchParams.get("limit") || 50)));
  const offset = Math.max(0, Number(url.searchParams.get("offset") || 0));
  const rows = await databaseQuery(
    `SELECT * FROM affiliate_campaigns ORDER BY created_at DESC LIMIT $1 OFFSET $2`,
    [limit, offset]
  );
  return { ok: true, count: rows.length, items: rows };
}

async function getCampaign(id) {
  const rows = await databaseQuery(
    `SELECT * FROM affiliate_campaigns WHERE id = $1 LIMIT 1`,
    [id]
  );
  return rows[0] || null;
}

async function createCampaign(body) {
  const payload = normalizePayload(body);
  const fields = Object.keys(payload);
  const values = fields.map((field) => payload[field]);
  const rows = await databaseQuery(
    `INSERT INTO affiliate_campaigns (${fields.join(", ")})
     VALUES (${fields.map((_, index) => `$${index + 1}`).join(", ")}) RETURNING *`,
    values
  );
  return rows[0];
}

async function updateCampaign(id, body) {
  const payload = normalizePayload(body, { partial: true });
  const fields = Object.keys(payload);
  const values = fields.map((field) => payload[field]);
  values.push(id);
  const rows = await databaseQuery(
    `UPDATE affiliate_campaigns
     SET ${fields.map((field, index) => `${field} = $${index + 1}`).join(", ")}, updated_at = NOW()
     WHERE id = $${values.length} RETURNING *`,
    values
  );
  return rows[0] || null;
}

async function deleteCampaign(id) {
  const rows = await databaseQuery(
    `DELETE FROM affiliate_campaigns WHERE id = $1 RETURNING id`,
    [id]
  );
  return rows[0] || null;
}

async function campaignAnalytics(campaignId) {
  if (!campaignId) throw new Error("Missing required field: campaign_id");
  const rows = await databaseQuery(`
    SELECT
      c.*,
      (SELECT COUNT(*) FROM affiliate_click_events WHERE campaign_id = c.id) AS clicks,
      (SELECT COUNT(*) FROM affiliate_conversions WHERE campaign_id = c.id AND refunded = FALSE) AS conversions,
      (SELECT COALESCE(SUM(amount), 0) FROM affiliate_conversions WHERE campaign_id = c.id AND refunded = FALSE) AS revenue,
      (SELECT COUNT(*) FROM affiliate_short_links WHERE campaign_id = c.id AND active = TRUE) AS active_links
    FROM affiliate_campaigns c
    WHERE c.id = $1
    LIMIT 1
  `, [campaignId]);
  return rows[0] || null;
}

export async function handleCampaigns(req, res) {
  try {
    requireAdmin(req);
    const url = parseUrl(req, req.url);
    const id = url.searchParams.get("id");
    const action = String(url.searchParams.get("resource") || "").trim().toLowerCase();
    if (action === "analytics") {
      const analytics = await campaignAnalytics(url.searchParams.get("campaign_id"));
      if (!analytics) return res.status(404).json({ ok: false, error: "Campaign not found" });
      return res.status(200).json({ ok: true, analytics });
    }
    if (req.method === "GET") {
      if (id) {
        const item = await getCampaign(id);
        if (!item) return res.status(404).json({ ok: false, error: "Campaign not found" });
        return res.status(200).json({ ok: true, item });
      }
      return res.status(200).json(await listCampaigns(url));
    }
    const body = await readBody(req);
    if (req.method === "POST") {
      return res.status(201).json({ ok: true, item: await createCampaign(body) });
    }
    if (req.method === "PUT" || req.method === "PATCH") {
      if (!id) return res.status(400).json({ ok: false, error: "Missing id" });
      const item = await updateCampaign(id, body);
      if (!item) return res.status(404).json({ ok: false, error: "Campaign not found" });
      return res.status(200).json({ ok: true, item });
    }
    if (req.method === "DELETE") {
      if (!id) return res.status(400).json({ ok: false, error: "Missing id" });
      const item = await deleteCampaign(id);
      if (!item) return res.status(404).json({ ok: false, error: "Campaign not found" });
      return res.status(200).json({ ok: true, deleted: item.id });
    }
    return res.status(405).json({ ok: false, error: "Method not allowed" });
  } catch (error) {
    if (error instanceof ConfigurationError) {
      return res.status(503).json({ ok: false, error: error.message });
    }
    if (error instanceof DatabaseError) {
      return res.status(503).json({ ok: false, error: "Database temporarily unavailable" });
    }
    if (error instanceof Error) {
      return res.status(error.message === "Unauthorized" ? 401 : 400).json({
        ok: false,
        error: error.message
      });
    }
    throw error;
  }
}

function generateCode() {
  return crypto.randomBytes(6).toString("base64url").slice(0, 8);
}

function normalizeTargetUrl(value) {
  const url = String(value || "").trim();
  if (!/^https?:\/\//i.test(url)) throw new Error("target_url must be an HTTP(S) URL");
  try {
    return new URL(url).toString();
  } catch {
    throw new Error("Invalid target_url");
  }
}

async function createShortLink(body) {
  const input = cleanBody(body);
  const targetUrl = normalizeTargetUrl(input.target_url);
  const productId = String(input.product_id || "").trim();
  if (!productId) throw new Error("Missing required field: product_id");
  const code = generateCode();
  const rows = await databaseQuery(
    `INSERT INTO affiliate_short_links (code, campaign_id, product_id, target_url, expires_at)
     VALUES ($1, $2, $3, $4, $5) RETURNING *`,
    [
      code,
      input.campaign_id || null,
      productId,
      targetUrl,
      input.expires_at || null
    ]
  );
  return rows[0];
}

async function listShortLinks(url) {
  const limit = Math.min(100, Math.max(1, Number(url.searchParams.get("limit") || 50)));
  const offset = Math.max(0, Number(url.searchParams.get("offset") || 0));
  const rows = await databaseQuery(
    `SELECT * FROM affiliate_short_links ORDER BY created_at DESC LIMIT $1 OFFSET $2`,
    [limit, offset]
  );
  return { ok: true, count: rows.length, items: rows };
}

async function deactivateLink(id) {
  const rows = await databaseQuery(
    `UPDATE affiliate_short_links SET active = FALSE, updated_at = NOW()
     WHERE id = $1 RETURNING id`,
    [id]
  );
  return rows[0] || null;
}

export async function handleLinks(req, res) {
  try {
    requireAdmin(req);
    const url = parseUrl(req, req.url);
    if (req.method === "POST") {
      const body = await readBody(req);
      return res.status(201).json({ ok: true, item: await createShortLink(body) });
    }
    if (req.method === "GET") {
      return res.status(200).json(await listShortLinks(url));
    }
    if (req.method === "DELETE") {
      const id = url.searchParams.get("id");
      if (!id) return res.status(400).json({ ok: false, error: "Missing id" });
      const item = await deactivateLink(id);
      if (!item) return res.status(404).json({ ok: false, error: "Link not found" });
      return res.status(200).json({ ok: true, deactivated: item.id });
    }
    return res.status(405).json({ ok: false, error: "Method not allowed" });
  } catch (error) {
    if (error instanceof ConfigurationError) {
      return res.status(503).json({ ok: false, error: error.message });
    }
    if (error instanceof DatabaseError) {
      return res.status(503).json({ ok: false, error: "Database temporarily unavailable" });
    }
    if (error instanceof Error) {
      return res.status(error.message === "Unauthorized" ? 401 : 400).json({
        ok: false,
        error: error.message
      });
    }
    throw error;
  }
}

function ipHash(req) {
  const ip = String(
    req.headers["x-vercel-forwarded-for"] ||
      req.headers["x-forwarded-for"] ||
      req.socket?.remoteAddress ||
      ""
  ).split(",")[0].trim();
  return ip ? crypto.createHash("sha256").update(ip).digest("hex") : "";
}

export async function handleGo(req, res) {
  try {
    if (!getDatabaseUrl()) {
      return res.status(503).send("Database not configured");
    }
    const url = parseUrl(req, req.url);
    const code = String(url.searchParams.get("code") || url.pathname.match(/^\/go\/([\w-]+)/)?.[1] || "").trim();
    if (!code) return res.status(400).send("Missing code");
    const links = await databaseQuery(
      `SELECT * FROM affiliate_short_links WHERE code = $1 AND active = TRUE LIMIT 1`,
      [code]
    );
    const link = links[0];
    if (!link) return res.status(404).send("Link not found");
    if (link.expires_at && new Date(link.expires_at).getTime() <= Date.now()) {
      return res.status(410).send("Link expired");
    }
    const clickId = `${Date.now().toString(36)}_${crypto.randomBytes(6).toString("hex")}`;
    await databaseQuery(
      `INSERT INTO affiliate_click_events
       (click_id, short_link_id, campaign_id, product_id, ip_hash, country, user_agent, referrer)
       VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
       ON CONFLICT (click_id) DO NOTHING`,
      [
        clickId,
        link.id,
        link.campaign_id,
        link.product_id,
        ipHash(req),
        String(req.headers["x-vercel-ip-country"] || ""),
        String(req.headers["user-agent"] || "").slice(0, 500),
        String(req.headers.referer || "").slice(0, 500)
      ]
    );
    const target = new URL(link.target_url);
    target.searchParams.set("cid", clickId);
    target.searchParams.set("sid1", link.campaign_id || "campaign");
    target.searchParams.set("sid2", code);
    res.setHeader("Cache-Control", "no-store");
    return res.redirect(302, target.toString());
  } catch (error) {
    if (error instanceof DatabaseError) {
      return res.status(503).send("Database temporarily unavailable");
    }
    throw error;
  }
}
