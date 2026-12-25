import test from "node:test";
import assert from "node:assert/strict";
import handler, { isAutomatedRequest, scrubQuestion } from "../api/index.js";
import { pickArticles } from "../api/lib/articles.js";
import {
  buildAffiliateRedirectUrl,
  matchCatalogByQuery,
  normalizeCatalogPayload,
  rankActiveCatalog,
  sanitizeTrackingToken
} from "../api/lib/catalog.js";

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
    { id: "a", product_id: "123", name: "Item A", active: true, dynamic_score: 1.5 }
  ]);
  assert.equal(fromArray.length, 1);
  assert.match(fromArray[0].url, /digistore24\.com\/redir\/123\//);

  const fromObj = normalizeCatalogPayload({
    version: 2,
    items: [
      { id: "b", product_id: "456", name: "Item B", active: false, dynamic_score: 2.0 },
      { id: "c", product_id: "789", name: "Item C", active: true, dynamic_score: 1.8 }
    ]
  });
  const active = rankActiveCatalog(fromObj);
  assert.equal(active.length, 1);
  assert.equal(active[0].id, "c");
});

test("buildAffiliateRedirectUrl appends sanitized Digistore24 tracking params", () => {
  const item = {
    id: "fit-1",
    url: "https://www.digistore24.com/redir/283791/testaff/"
  };
  const out = buildAffiliateRedirectUrl(item, {
    clickId: "clk 123!",
    channel: "tg channel",
    sub: "post/1"
  });
  const parsed = new URL(out);
  assert.equal(parsed.searchParams.get("cid"), "clk_123");
  assert.equal(parsed.searchParams.get("sid1"), "tg_channel");
  assert.equal(parsed.searchParams.get("sid2"), "post_1");
  assert.equal(parsed.searchParams.get("cam"), "tg_channel");
  assert.equal(sanitizeTrackingToken("ok-1.2_3"), "ok-1.2_3");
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

test("GET /api/feed returns valid RSS 2.0 XML", async () => {
  const res = makeMockRes();
  await handler({ method: "GET", url: "/api/feed", headers: { host: "example.vercel.app" } }, res);
  assert.equal(res.statusCode, 200);
  assert.match(res.headers["content-type"], /application\/rss\+xml/);
  assert.match(res.body, /<rss version="2\.0"/);
});

test("GET /api/r redirects to Digistore24 with tracking params", async () => {
  const res = makeMockRes();
  await handler(
    { method: "GET", url: "/api/r?id=fit-1&ch=web&sub=hero", headers: { host: "example.vercel.app" } },
    res
  );
  assert.equal(res.statusCode, 302);
  assert.match(res.redirectLocation, /^https:\/\/www\.digistore24\.com\/redir\/283791\//);
  assert.match(res.redirectLocation, /cid=/);
  assert.match(res.redirectLocation, /sid1=web/);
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
