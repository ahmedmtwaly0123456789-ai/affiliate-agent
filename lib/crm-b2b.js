import crypto from "node:crypto";
import { databaseQuery, DatabaseError } from "./database.js";

const CRM_ADMIN_SECRET = "CRM_ADMIN_SECRET";
const B2B_API_KEY_HEADER = "x-b2b-api-key";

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

const RESOURCE_CONFIG = {
  contacts: {
    table: "crm_contacts",
    required: ["name"],
    fields: ["company_id", "name", "email", "phone", "status", "source", "tags", "metadata"]
  },
  deals: {
    table: "crm_deals",
    required: ["title"],
    fields: [
      "company_id",
      "contact_id",
      "company_id",
      "title",
      "stage",
      "value",
      "currency",
      "probability",
      "owner",
      "expected_close",
      "status",
      "metadata"
    ]
  },
  tasks: {
    table: "crm_tasks",
    required: ["title"],
    fields: ["company_id", "contact_id", "deal_id", "title", "status", "priority", "due_at", "assignee", "notes"]
  },
  notes: {
    table: "crm_notes",
    required: ["content"],
    fields: ["company_id", "contact_id", "deal_id", "content", "author"]
  },
  campaigns: {
    table: "crm_campaigns",
    required: ["name"],
    fields: ["company_id", "name", "status", "channel", "subject", "content", "started_at", "ended_at", "metrics"]
  },
  companies: {
    table: "b2b_companies",
    tenantColumn: "id",
    required: ["name"],
    fields: ["name", "domain", "status", "plan", "limits", "metadata"]
  },
  team_members: {
    table: "b2b_team_members",
    required: ["company_id", "name", "email"],
    fields: ["company_id", "name", "email", "role", "status"]
  },
  subscriptions: {
    table: "b2b_subscriptions",
    required: ["company_id", "plan"],
    fields: [
      "company_id",
      "plan",
      "status",
      "amount",
      "currency",
      "billing_cycle",
      "current_period_start",
      "current_period_end"
    ]
  },
  invoices: {
    table: "b2b_invoices",
    required: ["company_id", "invoice_number", "amount"],
    fields: [
      "company_id",
      "subscription_id",
      "invoice_number",
      "status",
      "amount",
      "currency",
      "due_at",
      "paid_at"
    ]
  },
  api_keys: {
    table: "b2b_api_keys",
    required: ["company_id", "name"],
    fields: ["company_id", "name", "scopes"]
  },
  webhooks: {
    table: "b2b_webhooks",
    required: ["company_id", "name", "url"],
    fields: ["company_id", "name", "url", "events", "active"]
  },
  usage: {
    table: "b2b_usage",
    required: ["company_id", "metric", "period"],
    fields: ["company_id", "metric", "period", "used"]
  },
  audit: {
    table: "crm_audit_log",
    required: ["company_id", "actor", "action", "resource"],
    fields: ["company_id", "actor", "action", "resource", "record_id", "metadata"]
  }
};

// Billing data is managed by the platform owner, never by a tenant's own API key
const ADMIN_ONLY_RESOURCES = ["subscriptions", "invoices", "usage"];
const TENANT_COMPANY_FIELDS = ["name", "domain", "metadata"];

export function guardWrite(auth, resource, method, body) {
  if (method === "GET" || auth.actor === "admin") return;
  if (ADMIN_ONLY_RESOURCES.includes(resource)) throw new Error("Forbidden");
  const input = cleanObject(body);
  if (resource === "companies") {
    if (!["PUT", "PATCH"].includes(method)) throw new Error("Forbidden");
    if (Object.keys(input).some((key) => !TENANT_COMPANY_FIELDS.includes(key))) throw new Error("Forbidden");
  }
  // A key can never create or widen a key beyond its own scopes
  if (resource === "api_keys" && input.scopes !== undefined) {
    const scopes = input.scopes;
    const own = auth.scopes;
    if (!Array.isArray(scopes) || !scopes.every((s) => own.includes("*") || own.includes(s))) {
      throw new Error("Forbidden");
    }
  }
}

const REFERENCES = { contact_id: "crm_contacts", deal_id: "crm_deals", subscription_id: "b2b_subscriptions" };

// A record may only point at records of the same company
async function assertOwnReferences(payload, companyId) {
  for (const [field, table] of Object.entries(REFERENCES)) {
    if (!payload[field]) continue;
    const rows = await databaseQuery(`SELECT id FROM ${table} WHERE id = $1 AND company_id = $2 LIMIT 1`, [
      payload[field],
      companyId
    ]);
    if (!rows[0]) throw new Error("Forbidden");
  }
}

function withoutHashes(row) {
  if (!row) return row;
  const { key_hash, secret_hash, ...safe } = row;
  return safe;
}

function assertWebhookUrl(value) {
  if (!/^https?:\/\/[^\s]+$/i.test(String(value || ""))) throw new Error("Invalid webhook url");
}

function cleanObject(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  return value;
}

function normalizePayload(resource, body, { partial = false } = {}) {
  const config = RESOURCE_CONFIG[resource];
  if (!config) throw new Error(`Unknown resource: ${resource}`);
  const input = cleanObject(body);
  const output = {};
  for (const field of config.fields) {
    if (Object.prototype.hasOwnProperty.call(input, field)) output[field] = input[field];
  }
  if (!partial) {
    for (const field of config.required) {
      if (output[field] === undefined || output[field] === null || output[field] === "") {
        throw new Error(`Missing required field: ${field}`);
      }
    }
  }
  if (!Object.keys(output).length) throw new Error("No supported fields provided");
  return output;
}

function quoteIdentifier(value) {
  return `"${String(value).replace(/"/g, '""')}"`;
}

function normalizeLimit(value) {
  const parsed = Number(value || 50);
  return Number.isFinite(parsed) ? Math.min(100, Math.max(1, Math.trunc(parsed))) : 50;
}

function normalizeOffset(value) {
  const parsed = Number(value || 0);
  return Number.isFinite(parsed) ? Math.max(0, Math.trunc(parsed)) : 0;
}

function extractAdminSecret(req) {
  const authorization = String(req.headers.authorization || "");
  if (authorization.startsWith("Bearer ")) return authorization.slice(7).trim();
  return String(req.headers["x-crm-admin-secret"] || "").trim();
}

function extractApiKey(req) {
  const authorization = String(req.headers.authorization || "");
  if (authorization.startsWith("Bearer b2b_")) return authorization.slice(7).trim();
  return String(req.headers[B2B_API_KEY_HEADER] || "").trim();
}

async function authenticate(req, namespace, companyId) {
  const configuredAdmin = String(process.env[CRM_ADMIN_SECRET] || "").trim();
  const providedAdmin = extractAdminSecret(req);
  if (configuredAdmin && safeCompare(providedAdmin, configuredAdmin)) {
    return { actor: "admin", companyId, scopes: ["*"] };
  }

  if (namespace !== "b2b") {
    if (!configuredAdmin) throw new ConfigurationError("CRM_ADMIN_SECRET is not configured");
    throw new Error("Unauthorized");
  }

  const apiKey = extractApiKey(req);
  if (!apiKey) throw new Error("Unauthorized");
  const keyHash = crypto.createHash("sha256").update(apiKey).digest("hex");
  const rows = await databaseQuery(
    `SELECT company_id, scopes FROM b2b_api_keys
     WHERE key_hash = $1 AND revoked_at IS NULL LIMIT 1`,
    [keyHash]
  );
  if (!rows[0]) throw new Error("Unauthorized");
  if (companyId && String(rows[0].company_id) !== String(companyId)) {
    throw new Error("Forbidden");
  }
  return {
    actor: `api-key:${rows[0].company_id}`,
    companyId: rows[0].company_id,
    scopes: Array.isArray(rows[0].scopes) ? rows[0].scopes : []
  };
}

function tenantColumn(resource) {
  return RESOURCE_CONFIG[resource]?.tenantColumn || "company_id";
}

function requireScope(auth, resource, method) {
  if (auth.scopes.includes("*")) return;
  const action = ["GET"].includes(method) ? "read" : "write";
  const scope = `${resource}:${action}`;
  if (!auth.scopes.includes(scope)) throw new Error("Forbidden");
}

async function listResource(resource, url, companyId) {
  const config = RESOURCE_CONFIG[resource];
  const limit = normalizeLimit(url.searchParams.get("limit"));
  const offset = normalizeOffset(url.searchParams.get("offset"));
  const column = tenantColumn(resource);
  const rows = await databaseQuery(
    `SELECT * FROM ${quoteIdentifier(config.table)}
     WHERE ${quoteIdentifier(column)} = $1
     ORDER BY created_at DESC LIMIT $2 OFFSET $3`,
    [companyId, limit, offset]
  );
  return { ok: true, count: rows.length, items: rows.map(withoutHashes) };
}

async function getResource(resource, id, companyId) {
  const config = RESOURCE_CONFIG[resource];
  const column = tenantColumn(resource);
  const rows = await databaseQuery(
    `SELECT * FROM ${quoteIdentifier(config.table)}
     WHERE id = $1 AND ${quoteIdentifier(column)} = $2 LIMIT 1`,
    [id, companyId]
  );
  return withoutHashes(rows[0] || null);
}

async function createResource(resource, body, companyId) {
  const config = RESOURCE_CONFIG[resource];
  const payload = normalizePayload(resource, body);
  if (companyId && resource !== "companies") payload.company_id = companyId;
  await assertOwnReferences(payload, companyId);
  if (["team_members", "invoices"].includes(resource)) {
    await enforceUsageLimit(companyId, resource);
  }
  const fields = Object.keys(payload);
  const values = fields.map((field) => payload[field]);
  const placeholders = fields.map((_, index) => `$${index + 1}`).join(", ");
  const rows = await databaseQuery(
    `INSERT INTO ${quoteIdentifier(config.table)} (${fields.map(quoteIdentifier).join(", ")})
     VALUES (${placeholders}) RETURNING *`,
    values
  );
  const item = rows[0];
  if (["team_members", "invoices"].includes(resource)) {
    await recordUsage(companyId, resource);
  }
  return item;
}

async function enforceUsageLimit(companyId, metric) {
  const companyRows = await databaseQuery(
    `SELECT limits FROM b2b_companies WHERE id = $1 LIMIT 1`,
    [companyId]
  );
  const limits = companyRows[0]?.limits || {};
  const limit = Number(limits[metric]);
  if (!Number.isFinite(limit) || limit <= 0) return;
  const tables = {
    team_members: "b2b_team_members",
    invoices: "b2b_invoices",
    api_keys: "b2b_api_keys",
    webhooks: "b2b_webhooks"
  };
  const table = tables[metric];
  if (!table) throw new Error(`Unknown usage metric: ${metric}`);
  const countRows = await databaseQuery(
    `SELECT COUNT(*)::int AS count FROM ${table} WHERE company_id = $1`,
    [companyId]
  );
  if (Number(countRows[0]?.count || 0) >= limit) {
    throw new Error(`Usage limit reached: ${metric}`);
  }
}

async function recordUsage(companyId, metric) {
  const period = new Date().toISOString().slice(0, 7);
  await databaseQuery(
    `INSERT INTO b2b_usage (company_id, metric, period, used)
     VALUES ($1, $2, $3, 1)
     ON CONFLICT (company_id, metric, period)
     DO UPDATE SET used = b2b_usage.used + 1, updated_at = NOW()`,
    [companyId, metric, period]
  );
}

async function updateResource(resource, id, body, companyId) {
  const config = RESOURCE_CONFIG[resource];
  const payload = normalizePayload(resource, body, { partial: true });
  // Records never move between companies
  delete payload.company_id;
  if (!Object.keys(payload).length) throw new Error("No supported fields provided");
  if (resource === "webhooks" && payload.url !== undefined) assertWebhookUrl(payload.url);
  await assertOwnReferences(payload, companyId);
  const fields = Object.keys(payload);
  const values = fields.map((field) => payload[field]);
  const assignments = fields.map((field, index) => `${quoteIdentifier(field)} = $${index + 1}`);
  values.push(id);
  const column = tenantColumn(resource);
  const rows = await databaseQuery(
    `UPDATE ${quoteIdentifier(config.table)}
     SET ${assignments.join(", ")}, updated_at = NOW()
     WHERE id = $${values.length} AND ${quoteIdentifier(column)} = $${values.length + 1} RETURNING *`,
    [...values, companyId]
  );
  return withoutHashes(rows[0] || null);
}

async function deleteResource(resource, id, companyId) {
  const config = RESOURCE_CONFIG[resource];
  const column = tenantColumn(resource);
  const rows = await databaseQuery(
    `DELETE FROM ${quoteIdentifier(config.table)}
     WHERE id = $1 AND ${quoteIdentifier(column)} = $2 RETURNING id`,
    [id, companyId]
  );
  return rows[0] || null;
}

async function getCrmAnalytics(companyId) {
  const rows = await databaseQuery(`
    SELECT
      (SELECT COUNT(*) FROM crm_contacts WHERE company_id = $1) AS contacts,
      (SELECT COUNT(*) FROM crm_deals WHERE company_id = $1) AS deals,
      (SELECT COUNT(*) FROM crm_deals WHERE company_id = $1 AND status = 'open') AS open_deals,
      (SELECT COALESCE(SUM(value), 0) FROM crm_deals WHERE company_id = $1 AND status = 'open') AS open_value,
      (SELECT COUNT(*) FROM crm_tasks WHERE company_id = $1 AND status != 'done') AS open_tasks,
      (SELECT COUNT(*) FROM crm_campaigns WHERE company_id = $1) AS campaigns
  `, [companyId]);
  return rows[0];
}

async function getPipeline(companyId) {
  return databaseQuery(`
    SELECT stage, COUNT(*) AS deals, COALESCE(SUM(value), 0) AS value
    FROM crm_deals
    WHERE company_id = $1
    GROUP BY stage
    ORDER BY stage
  `, [companyId]);
}

async function getPartnerDashboard(companyId) {
  if (!companyId) throw new Error("Missing required field: company_id");
  const rows = await databaseQuery(`
    SELECT
      c.*,
      (SELECT COUNT(*) FROM b2b_team_members WHERE company_id = c.id) AS team_members,
      (SELECT COUNT(*) FROM b2b_subscriptions WHERE company_id = c.id AND status = 'active') AS active_subscriptions,
      (SELECT COUNT(*) FROM b2b_invoices WHERE company_id = c.id AND status = 'open') AS open_invoices,
      (SELECT COALESCE(SUM(amount), 0) FROM b2b_invoices WHERE company_id = c.id AND status = 'open') AS open_invoice_amount,
      (SELECT COUNT(*) FROM b2b_api_keys WHERE company_id = c.id AND revoked_at IS NULL) AS active_api_keys
    FROM b2b_companies c
    WHERE c.id = $1
    LIMIT 1
  `, [companyId]);
  return rows[0] || null;
}

async function createApiKey(body, companyId) {
  const payload = normalizePayload("api_keys", body);
  await enforceUsageLimit(companyId, "api_keys");
  const rawKey = `b2b_${crypto.randomBytes(24).toString("hex")}`;
  const keyHash = crypto.createHash("sha256").update(rawKey).digest("hex");
  const prefix = rawKey.slice(0, 12);
  const rows = await databaseQuery(
    `INSERT INTO b2b_api_keys (company_id, name, key_hash, prefix, scopes)
     VALUES ($1, $2, $3, $4, $5) RETURNING id, company_id, name, prefix, scopes, created_at`,
    [companyId || payload.company_id, payload.name, keyHash, prefix, payload.scopes || []]
  );
  await recordUsage(companyId, "api_keys");
  return { ...rows[0], key: rawKey };
}

async function revokeApiKey(id, companyId) {
  const rows = await databaseQuery(
    `UPDATE b2b_api_keys SET revoked_at = NOW(), updated_at = NOW()
     WHERE id = $1 AND company_id = $2 AND revoked_at IS NULL
     RETURNING id`,
    [id, companyId]
  );
  return rows[0] || null;
}

async function createWebhook(body, companyId) {
  const input = cleanObject(body);
  const name = String(input.name || "").trim();
  const url = String(input.url || "").trim();
  if (!name || !url) throw new Error("Missing required field: name or url");
  try {
    const parsed = new URL(url);
    if (!["http:", "https:"].includes(parsed.protocol)) throw new Error();
  } catch {
    throw new Error("Invalid webhook url");
  }
  const rawSecret = `wh_${crypto.randomBytes(24).toString("hex")}`;
  await enforceUsageLimit(companyId, "webhooks");
  const secretHash = crypto.createHash("sha256").update(rawSecret).digest("hex");
  const rows = await databaseQuery(
    `INSERT INTO b2b_webhooks (company_id, name, url, events, secret_hash, active)
     VALUES ($1, $2, $3, $4, $5, $6)
     RETURNING id, company_id, name, url, events, active, created_at`,
    [
      companyId,
      name,
      url,
      Array.isArray(input.events) ? input.events : [],
      secretHash,
      input.active !== false
    ]
  );
  await recordUsage(companyId, "webhooks");
  return { ...rows[0], secret: rawSecret };
}

async function recordAudit(companyId, actor, action, resource, recordId, metadata = {}) {
  await databaseQuery(
    `INSERT INTO crm_audit_log (company_id, actor, action, resource, record_id, metadata)
     VALUES ($1, $2, $3, $4, $5, $6)`,
    [companyId, actor, action, resource, recordId, metadata]
  );
}

function parseResource(req, url, namespace) {
  const searchResource = String(url.searchParams.get("resource") || "").trim().toLowerCase();
  if (searchResource) return searchResource;
  const path = String(req.url || "").split("?")[0].replace(/\/+$/, "");
  const prefix = `/api/${namespace}/`;
  if (path.startsWith(prefix)) {
    return path.slice(prefix.length).split("/")[0].toLowerCase();
  }
  return "";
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

export async function handleCrmB2b(req, res, namespace) {
  const baseUrl = `https://${String(req.headers["x-forwarded-host"] || req.headers.host || "localhost")}`;
  const url = new URL(req.url || "/", baseUrl);
  const resource = parseResource(req, url, namespace);

  try {
    const requestedCompanyId = String(
      url.searchParams.get("company_id") || req.headers["x-company-id"] || ""
    ).trim();
    const auth = await authenticate(req, namespace, requestedCompanyId);
    const companyId = auth.companyId || requestedCompanyId;
    const creatingCompany = namespace === "b2b" && resource === "companies" && req.method === "POST";
    if (!companyId && !creatingCompany) throw new Error("Missing required field: company_id");
    requireScope(auth, resource, req.method);

    if (namespace === "crm" && resource === "analytics") {
      const analytics = await getCrmAnalytics(companyId);
      return res.status(200).json({ ok: true, analytics });
    }
    if (namespace === "crm" && resource === "pipeline") {
      const pipeline = await getPipeline(companyId);
      return res.status(200).json({ ok: true, pipeline });
    }
    if (namespace === "b2b" && resource === "partner_dashboard") {
      const dashboard = await getPartnerDashboard(companyId);
      if (!dashboard) return res.status(404).json({ ok: false, error: "Company not found" });
      return res.status(200).json({ ok: true, dashboard });
    }

    if (!RESOURCE_CONFIG[resource]) {
      return res.status(404).json({ ok: false, error: "Unknown resource" });
    }
    if (namespace === "crm" && !["contacts", "deals", "tasks", "notes", "campaigns", "audit"].includes(resource)) {
      return res.status(404).json({ ok: false, error: "Unknown CRM resource" });
    }
    if (namespace === "b2b" && !["companies", "team_members", "subscriptions", "invoices", "api_keys", "webhooks", "usage"].includes(resource)) {
      return res.status(404).json({ ok: false, error: "Unknown B2B resource" });
    }

    const id = url.searchParams.get("id");
    if (req.method === "GET") {
      if (id) {
        const item = await getResource(resource, id, companyId);
        if (!item) return res.status(404).json({ ok: false, error: "Record not found" });
        return res.status(200).json({ ok: true, item });
      }
      return res.status(200).json(await listResource(resource, url, companyId));
    }
    if (resource === "audit") {
      return res.status(405).json({ ok: false, error: "Audit log is read-only" });
    }

    const body = await readBody(req);
    guardWrite(auth, resource, req.method, body);
    if (req.method === "POST") {
      const item = resource === "api_keys"
        ? await createApiKey(body, companyId)
        : resource === "webhooks"
          ? await createWebhook(body, companyId)
          : await createResource(resource, body, companyId);
      const auditCompanyId = resource === "companies" ? item.id : companyId;
      await recordAudit(auditCompanyId, auth.actor, "create", resource, item.id, {});
      return res.status(201).json({ ok: true, item });
    }
    if (req.method === "PUT" || req.method === "PATCH") {
      if (!id) return res.status(400).json({ ok: false, error: "Missing id" });
      const item = await updateResource(resource, id, body, companyId);
      if (!item) return res.status(404).json({ ok: false, error: "Record not found" });
      await recordAudit(companyId, auth.actor, "update", resource, item.id, {});
      return res.status(200).json({ ok: true, item });
    }
    if (req.method === "DELETE") {
      if (!id) return res.status(400).json({ ok: false, error: "Missing id" });
      const item = resource === "api_keys"
        ? await revokeApiKey(id, companyId)
        : await deleteResource(resource, id, companyId);
      if (!item) return res.status(404).json({ ok: false, error: "Record not found" });
      await recordAudit(companyId, auth.actor, "delete", resource, item.id, {});
      return res.status(200).json({ ok: true, deleted: item.id });
    }
    return res.status(405).json({ ok: false, error: "Method not allowed" });
  } catch (error) {
    if (error instanceof ConfigurationError) {
      return res.status(503).json({ ok: false, error: error.message });
    }
    if (error instanceof DatabaseError) {
      console.error(`${namespace.toUpperCase()} database error`, error);
      return res.status(503).json({ ok: false, error: "Database temporarily unavailable" });
    }
    if (error instanceof Error) {
      const status = { Unauthorized: 401, Forbidden: 403 }[error.message] || 400;
      return res.status(status).json({ ok: false, error: error.message });
    }
    throw error;
  }
}
