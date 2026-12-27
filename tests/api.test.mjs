import test from "node:test";
import assert from "node:assert/strict";
import handler, { isAutomatedRequest, scrubQuestion } from "../api/[...path].js";
import { pickArticles } from "../lib/articles.js";
import { guardWrite } from "../lib/crm-b2b.js";
import fs from "node:fs";
import {
  buildAffiliateRedirectUrl,
  matchCatalogByQuery,
  normalizeCatalogPayload,
  rankActiveCatalog,
  sanitizeTrackingToken
} from "../lib/catalog.js";
import { kvSetJson, StorageError } from "../lib/storage.js";

function makeMockRes() {
  const res = {
    statusCode: 200,
    headers: {},
    body: null,
    redirectLocation: null,
    setHeader(k, v) {
      this.headers[k.toLowerCase()] = v;
    },
    status(code) {
      this.statusCode = code;
      return this;
    },
    json(obj) {
      this.body = obj;
      return this;
    },
    send(val) {
      this.body = val;
      return this;
    },
    redirect(code, loc) {
      this.statusCode = code;
      this.redirectLocation = loc;
      return this;
    }
  };
  return res;
}

test("normalizeCatalogPayload supports both v2 object and legacy array", () => {
  const fromArray = normalizeCatalogPayload([
    { id: "a", product_id: "123", name: "Item A", url: "https://t.example/123", active: true, dynamic_score: 1.5 }
  ]);
  assert.equal(fromArray.length, 1);
  assert.equal(fromArray[0].url, "https://t.example/123");

  const fromObj = normalizeCatalogPayload({
    version: 2,
    items: [
      { id: "b", product_id: "456", name: "Item B", url: "https://t.example/456", active: false, dynamic_score: 2.0 },
      { id: "c", product_id: "789", name: "Item C", url: "https://t.example/789", active: true, dynamic_score: 1.8 }
    ]
  });
  const active = rankActiveCatalog(fromObj);
  assert.equal(active.length, 1);
  assert.equal(active[0].id, "c");
});

test("buildAffiliateRedirectUrl appends sanitized network sub-ids", () => {
  const item = {
    id: "fit-1",
    network: "impact",
    url: "https://track.example.test/c/283791"
  };
  const out = buildAffiliateRedirectUrl(item, {
    clickId: "clk 123!",
    channel: "tg channel",
    sub: "post/1"
  });
  const parsed = new URL(out);
  assert.equal(parsed.searchParams.get("subId1"), "clk_123");
  assert.equal(parsed.searchParams.get("subId2"), "tg_channel");
  assert.equal(parsed.searchParams.get("subId3"), "post_1");
  const cj = new URL(buildAffiliateRedirectUrl({ ...item, network: "cj" }, { clickId: "abc" }));
  assert.equal(cj.searchParams.get("sid"), "abc");
});

test("matchCatalogByQuery favors matching category", () => {
  const catalog = [
    { id: "biz-1", name: "دورة عمل حر", category: "business", tags: ["ربح"], dynamic_score: 1.2 },
    { id: "fit-1", name: "برنامج لياقة", category: "health", tags: ["صحة"], dynamic_score: 1.0 }
  ];
  const matches = matchCatalogByQuery(catalog, "عايز برنامج صحة ولياقة");
  assert.equal(matches[0].id, "fit-1");
});

test("GET /api/health returns structured status", async () => {
  const res = makeMockRes();
  await handler({ method: "GET", url: "/api/health", headers: { host: "example.vercel.app" } }, res);
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.ok, true);
  assert.ok(res.body.catalog_count >= 1);
  assert.equal(res.body.endpoints.feed, "https://example.vercel.app/api/feed");
});

test("GET /api/catalog returns active ranked offers with track_url", async () => {
  const res = makeMockRes();
  await handler({ method: "GET", url: "/api/catalog", headers: { host: "example.vercel.app" } }, res);
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.ok, true);
  assert.ok(res.body.items.length >= 1);
  assert.match(res.body.items[0].track_url, /^\/api\/r\?id=/);
});

test("direct /api/catalog wrapper uses the main handler", async () => {
  const res = makeMockRes();
  await handler(
    { method: "GET", url: "/api/catalog", headers: { host: "example.vercel.app" } },
    res
  );
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.ok, true);
  assert.ok(res.body.items.length >= 1);
});

test("GET /api/feed returns valid RSS 2.0 XML", async () => {
  const res = makeMockRes();
  await handler({ method: "GET", url: "/api/feed", headers: { host: "example.vercel.app" } }, res);
  assert.equal(res.statusCode, 200);
  assert.match(res.headers["content-type"], /application\/rss\+xml/);
  assert.match(res.body, /<rss version="2\.0"/);
});

test("GET /api/r redirects to the network link with tracking params", async () => {
  const res = makeMockRes();
  await handler(
    { method: "GET", url: "/api/r?id=fit-1&ch=web&sub=hero", headers: { host: "example.vercel.app" } },
    res
  );
  assert.equal(res.statusCode, 302);
  assert.match(res.redirectLocation, /^https:\/\/track\.example\.test\/click\/283791/);
  assert.match(res.redirectLocation, /subId1=/);
  assert.match(res.redirectLocation, /subId2=web/);
});

test("GET /api/stats enforces ADMIN_SECRET", async () => {
  const prev = process.env.ADMIN_SECRET;
  process.env.ADMIN_SECRET = "super-secret-123";
  try {
    const unauthorized = makeMockRes();
    await handler({ method: "GET", url: "/api/stats", headers: { host: "example.vercel.app" } }, unauthorized);
    assert.equal(unauthorized.statusCode, 401);

    const authorized = makeMockRes();
    await handler(
      {
        method: "GET",
        url: "/api/stats",
        headers: { host: "example.vercel.app", authorization: "Bearer super-secret-123" }
      },
      authorized
    );
    assert.equal(authorized.statusCode, 200);
    assert.equal(authorized.body.ok, true);
  } finally {
    if (prev === undefined) delete process.env.ADMIN_SECRET;
    else process.env.ADMIN_SECRET = prev;
  }
});

test("GET /api/postback validates POSTBACK_SECRET and handles test ping", async () => {
  const prev = process.env.POSTBACK_SECRET;
  process.env.POSTBACK_SECRET = "pb-secret-999";
  try {
    const bad = makeMockRes();
    await handler(
      { method: "GET", url: "/api/postback?event=connection_test&secret=wrong", headers: { host: "example.vercel.app" } },
      bad
    );
    assert.equal(bad.statusCode, 401);

    const ok = makeMockRes();
    await handler(
      {
        method: "GET",
        url: "/api/postback?event=connection_test&secret=pb-secret-999",
        headers: { host: "example.vercel.app" }
      },
      ok
    );
    assert.equal(ok.statusCode, 200);
    assert.equal(ok.body, "OK");
  } finally {
    if (prev === undefined) delete process.env.POSTBACK_SECRET;
    else process.env.POSTBACK_SECRET = prev;
  }
});

test("postback and telegram webhook are refused when their secrets are unset", async () => {
  const prev = [process.env.POSTBACK_SECRET, process.env.TELEGRAM_WEBHOOK_SECRET];
  delete process.env.POSTBACK_SECRET;
  delete process.env.TELEGRAM_WEBHOOK_SECRET;
  try {
    for (const [method, url] of [["GET", "/api/postback?event=payment"], ["POST", "/api/telegram"]]) {
      const res = makeMockRes();
      await handler({ method, url, headers: { host: "example.vercel.app" }, body: {} }, res);
      assert.equal(res.statusCode, 503);
    }
  } finally {
    if (prev[0] !== undefined) process.env.POSTBACK_SECRET = prev[0];
    if (prev[1] !== undefined) process.env.TELEGRAM_WEBHOOK_SECRET = prev[1];
  }
});

test("configured storage failures throw an explicit StorageError", async () => {
  const prevUrl = process.env.KV_REST_API_URL;
  const prevToken = process.env.KV_REST_API_TOKEN;
  const prevFetch = globalThis.fetch;
  process.env.KV_REST_API_URL = "https://kv.example.invalid";
  process.env.KV_REST_API_TOKEN = "test-token";
  globalThis.fetch = async () => ({ ok: false, status: 503 });
  try {
    await assert.rejects(
      kvSetJson("test:key", { ok: true }),
      (error) => error instanceof StorageError && error.backend === "upstash_redis"
    );
  } finally {
    globalThis.fetch = prevFetch;
    if (prevUrl === undefined) delete process.env.KV_REST_API_URL;
    else process.env.KV_REST_API_URL = prevUrl;
    if (prevToken === undefined) delete process.env.KV_REST_API_TOKEN;
    else process.env.KV_REST_API_TOKEN = prevToken;
  }
});

test("CRM and B2B APIs report an unavailable database explicitly", async () => {
  const prevDatabaseUrl = process.env.DATABASE_URL;
  const prevAdminSecret = process.env.CRM_ADMIN_SECRET;
  delete process.env.DATABASE_URL;
  process.env.CRM_ADMIN_SECRET = "test-crm-admin";
  try {
    const crmRes = makeMockRes();
    await handler(
      {
        method: "GET",
        url: "/api/crm?resource=contacts&company_id=11111111-1111-1111-1111-111111111111",
        headers: { host: "example.vercel.app", "x-crm-admin-secret": "test-crm-admin" }
      },
      crmRes
    );
    assert.equal(crmRes.statusCode, 503);
    assert.equal(crmRes.body.error, "Database temporarily unavailable");

    const b2bRes = makeMockRes();
    await handler(
      {
        method: "GET",
        url: "/api/b2b?resource=companies&company_id=11111111-1111-1111-1111-111111111111",
        headers: { host: "example.vercel.app", "x-crm-admin-secret": "test-crm-admin" }
      },
      b2bRes
    );
    assert.equal(b2bRes.statusCode, 503);
  } finally {
    if (prevDatabaseUrl === undefined) delete process.env.DATABASE_URL;
    else process.env.DATABASE_URL = prevDatabaseUrl;
    if (prevAdminSecret === undefined) delete process.env.CRM_ADMIN_SECRET;
    else process.env.CRM_ADMIN_SECRET = prevAdminSecret;
  }
});

test("campaign and short-link APIs enforce admin authentication", async () => {
  const prevSecret = process.env.CRM_ADMIN_SECRET;
  delete process.env.CRM_ADMIN_SECRET;
  try {
    const campaignsRes = makeMockRes();
    await handler(
      { method: "GET", url: "/api/campaigns", headers: { host: "example.vercel.app" } },
      campaignsRes
    );
    assert.equal(campaignsRes.statusCode, 503);

    const linksRes = makeMockRes();
    await handler(
      { method: "GET", url: "/api/links", headers: { host: "example.vercel.app" } },
      linksRes
    );
    assert.equal(linksRes.statusCode, 503);
  } finally {
    if (prevSecret === undefined) delete process.env.CRM_ADMIN_SECRET;
    else process.env.CRM_ADMIN_SECRET = prevSecret;
  }
});

test("campaign API reports unavailable database with valid admin secret", async () => {
  const prevSecret = process.env.CRM_ADMIN_SECRET;
  const prevDatabaseUrl = process.env.DATABASE_URL;
  process.env.CRM_ADMIN_SECRET = "campaign-admin";
  delete process.env.DATABASE_URL;
  try {
    const res = makeMockRes();
    await handler(
      {
        method: "GET",
        url: "/api/campaigns",
        headers: { host: "example.vercel.app", "x-crm-admin-secret": "campaign-admin" }
      },
      res
    );
    assert.equal(res.statusCode, 503);

    const goRes = makeMockRes();
    await handler(
      { method: "GET", url: "/api/go?code=demo", headers: { host: "example.vercel.app" } },
      goRes
    );
    assert.equal(goRes.statusCode, 503);
  } finally {
    if (prevSecret === undefined) delete process.env.CRM_ADMIN_SECRET;
    else process.env.CRM_ADMIN_SECRET = prevSecret;
    if (prevDatabaseUrl === undefined) delete process.env.DATABASE_URL;
    else process.env.DATABASE_URL = prevDatabaseUrl;
  }
});

test("postback returns 503 when configured storage cannot be read", async () => {
  const prevSecret = process.env.POSTBACK_SECRET;
  const prevUrl = process.env.KV_REST_API_URL;
  const prevToken = process.env.KV_REST_API_TOKEN;
  const prevFetch = globalThis.fetch;
  process.env.POSTBACK_SECRET = "pb-secret-503";
  process.env.KV_REST_API_URL = "https://kv.example.invalid";
  process.env.KV_REST_API_TOKEN = "test-token";
  globalThis.fetch = async () => ({ ok: false, status: 503 });
  try {
    const res = makeMockRes();
    await handler(
      {
        method: "GET",
        url: "/api/postback?event=payment&secret=pb-secret-503&tx=tx-503",
        headers: { host: "example.vercel.app" }
      },
      res
    );
    assert.equal(res.statusCode, 503);
    assert.equal(res.body, "Conversion storage unavailable");
  } finally {
    globalThis.fetch = prevFetch;
    if (prevSecret === undefined) delete process.env.POSTBACK_SECRET;
    else process.env.POSTBACK_SECRET = prevSecret;
    if (prevUrl === undefined) delete process.env.KV_REST_API_URL;
    else process.env.KV_REST_API_URL = prevUrl;
    if (prevToken === undefined) delete process.env.KV_REST_API_TOKEN;
    else process.env.KV_REST_API_TOKEN = prevToken;
  }
});

test("bots and HEAD requests are not counted as clicks", () => {
  const req = (ua, method = "GET") => ({ method, headers: { "user-agent": ua } });
  assert.equal(isAutomatedRequest(req("Mozilla/5.0 (compatible; Googlebot/2.1)")), true);
  assert.equal(isAutomatedRequest(req("TelegramBot (like TwitterBot)")), true);
  assert.equal(isAutomatedRequest(req("Mozilla/5.0", "HEAD")), true);
  assert.equal(isAutomatedRequest(req("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) Safari/604.1")), false);
});

test("visitor questions are scrubbed of contact details", () => {
  const out = scrubQuestion("راسلني a@b.com أو +20 100 123 4567 أو @user https://x.io/a");
  assert.doesNotMatch(out, /a@b|4567|@user|x\.io/);
});

test("pickArticles returns only related articles", () => {
  const articles = [{ slug: "a", title: "العمل الحر", body: "نصائح" }, { slug: "b", title: "اللياقة", body: "تمارين" }];
  assert.deepEqual(pickArticles(articles, "أريد تمارين؟").map((a) => a.slug), ["b"]);
});

test("tenant keys cannot change billing, plans or widen their own scopes", () => {
  const tenant = { actor: "api-key:A", scopes: ["api_keys:write", "companies:write"] };
  for (const args of [
    ["invoices", "PATCH", { status: "paid" }],
    ["companies", "PATCH", { plan: "enterprise" }],
    ["companies", "PATCH", { limits: {} }],
    ["companies", "POST", { name: "x" }],
    ["api_keys", "POST", { scopes: ["*"] }],
    ["api_keys", "PATCH", { scopes: ["invoices:write"] }]
  ]) {
    assert.throws(() => guardWrite(tenant, ...args), /Forbidden/, JSON.stringify(args));
  }
  guardWrite(tenant, "companies", "PATCH", { name: "new" });
  guardWrite(tenant, "api_keys", "POST", { scopes: ["companies:write"] });
  guardWrite({ actor: "admin", scopes: ["*"] }, "invoices", "PATCH", { status: "paid" });
});

test("api is one catch-all function and the short public paths are rewritten to it", () => {
  assert.deepEqual(fs.readdirSync("api"), ["[...path].js"]);
  const { rewrites, functions } = JSON.parse(fs.readFileSync("vercel.json", "utf8"));
  assert.ok(functions["api/[...path].js"]);
  for (const name of ["r", "health", "telegram", "postback"]) {
    assert.ok(rewrites.some((r) => r.source === `/${name}` && r.destination === `/api/${name}`), name);
  }
  assert.ok(rewrites.some((r) => r.source === "/go/:code"));
});
