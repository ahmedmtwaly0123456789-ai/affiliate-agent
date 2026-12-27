const MAX_BODY_BYTES = 16_384;
const MAX_TEXT = 240;

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff"
    }
  });
}

function clampScore(value, max) {
  const n = Number(value);
  return Number.isFinite(n) ? Math.max(0, Math.min(max, Math.round(n))) : 0;
}

function text(value, max = MAX_TEXT) {
  return typeof value === "string" ? value.trim().slice(0, max) : "";
}

async function readJson(request) {
  const length = Number(request.headers.get("content-length") || 0);
  if (length > MAX_BODY_BYTES) throw new Error("body_too_large");
  const raw = await request.text();
  if (new TextEncoder().encode(raw).byteLength > MAX_BODY_BYTES) throw new Error("body_too_large");
  return JSON.parse(raw || "{}");
}

function qualify(input, now = Date.now()) {
  const buyingClarity = clampScore(input.buyingClarityScore, 30);
  const productClarity = clampScore(input.productClarityScore, 20);
  const budgetScore = input.budgetPresent === true ? 20 : 0;
  const timingScore = clampScore(input.timingScore, 15);
  const contactScore = input.contactChannelAllowed === true ? 15 : 0;
  const score = buyingClarity + productClarity + budgetScore + timingScore + contactScore;
  const explicitIntent = input.explicitPurchaseIntent === true;
  const productIdentified = Boolean(text(input.product, 120));
  const budgetPresent = input.budgetPresent === true && Boolean(text(input.budget, 80));
  const contactAllowed = input.contactChannelAllowed === true;
  const expiresAt = Date.parse(input.expiresAt || "");
  const notExpired = Number.isFinite(expiresAt) && expiresAt > now;
  return {
    score,
    qualified: score >= 60 && explicitIntent && productIdentified && budgetPresent && contactAllowed && notExpired,
    factors: { buyingClarity, productClarity, budgetScore, timingScore, contactScore }
  };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/api/health") {
      return json({ ok: true, service: "smartbuy-intake", publishingEnabled: false });
    }
    if (request.method !== "POST" || url.pathname !== "/api/intake") {
      return json({ ok: false, error: "not_found" }, 404);
    }
    if (!env.DB) return json({ ok: false, error: "database_not_configured" }, 503);

    let input;
    try {
      input = await readJson(request);
    } catch (error) {
      return json({ ok: false, error: error.message === "body_too_large" ? "body_too_large" : "invalid_json" }, 400);
    }

    const result = qualify(input);
    const id = crypto.randomUUID();
    const createdAt = new Date().toISOString();
    const expiresAt = new Date(Date.parse(input.expiresAt)).toISOString();
    const evidence = Array.isArray(input.evidence)
      ? input.evidence.slice(0, 5).map((item) => text(item, 500))
      : [];

    await env.DB.prepare(`
      INSERT INTO buyer_intake (
        id, created_at, expires_at, market, product_category, product_identified,
        explicit_purchase_intent, budget_present, contact_channel_allowed,
        buying_clarity_score, product_clarity_score, budget_score, timing_score,
        contact_permission_score, intent_score, qualification_status, workflow_status,
        evidence_json
      ) VALUES (?, ?, ?, 'US', 'laptops', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_review', ?)
    `).bind(
      id, createdAt, expiresAt, text(input.product, 120) ? 1 : 0,
      input.explicitPurchaseIntent === true ? 1 : 0,
      input.budgetPresent === true && text(input.budget, 80) ? 1 : 0,
      input.contactChannelAllowed === true ? 1 : 0,
      result.factors.buyingClarity, result.factors.productClarity, result.factors.budgetScore,
      result.factors.timingScore, result.factors.contactScore, result.score,
      result.qualified ? "qualified" : "rejected", JSON.stringify(evidence)
    ).run();

    await env.DB.prepare(`
      INSERT INTO audit_events (id, occurred_at, actor, action, entity_type, entity_id, details_json)
      VALUES (?, ?, 'direct_intake', 'intake_received', 'buyer_intake', ?, ?)
    `).bind(crypto.randomUUID(), createdAt, id, JSON.stringify({ score: result.score, qualified: result.qualified })).run();

    return json({
      ok: true,
      id,
      score: result.score,
      qualified: result.qualified,
      status: "pending_review",
      message: "تم استلام الطلب للمراجعة؛ لا يتم إرسال رسائل أو روابط أفلييت تلقائياً."
    }, 202);
  }
};

export { qualify };
