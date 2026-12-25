/**
 * Unified zero-dependency cloud storage adapter.
 * Priority:
 *   1. Upstash Redis / Vercel KV (KV_REST_API_URL + KV_REST_API_TOKEN or UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN)
 *   2. Cloudflare KV (CF_ACCOUNT_ID + CF_API_TOKEN + CF_CHAT_KV_ID / CF_CATALOG_KV_ID)
 *   3. None (graceful no-op fallback so routes keep working without crashing)
 */

function getUpstashConfig() {
  const url = (
    process.env.KV_REST_API_URL ||
    process.env.UPSTASH_REDIS_REST_URL ||
    ""
  ).replace(/\/+$/, "");
  const token =
    process.env.KV_REST_API_TOKEN ||
    process.env.UPSTASH_REDIS_REST_TOKEN ||
    "";
  if (url && token) return { url, token };
  return null;
}

function getCloudflareConfig(scope = "events") {
  const accountId = process.env.CF_ACCOUNT_ID || "";
  const apiToken = process.env.CF_API_TOKEN || "";
  const eventsId = process.env.CF_CHAT_KV_ID || process.env.CF_CATALOG_KV_ID || "";
  const catalogId = process.env.CF_CATALOG_KV_ID || process.env.CF_CHAT_KV_ID || "";
  const namespaceId = scope === "catalog" ? catalogId : eventsId;
  if (accountId && apiToken && namespaceId) {
    return { accountId, apiToken, namespaceId };
  }
  return null;
}

export function getStorageMode() {
  if (getUpstashConfig()) return "upstash_redis";
  if (getCloudflareConfig("events")) return "cloudflare_kv";
  return "none";
}

async function upstashCommand(config, command) {
  const res = await fetch(config.url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${config.token}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify(command)
  });
  if (!res.ok) {
    throw new Error(`Upstash error: ${res.status}`);
  }
  const data = await res.json();
  if (data.error) throw new Error(`Upstash error: ${data.error}`);
  return data.result;
}

async function cfFetch(config, path, options = {}) {
  const url = `https://api.cloudflare.com/client/v4/accounts/${config.accountId}/storage/kv/namespaces/${config.namespaceId}${path}`;
  return fetch(url, {
    ...options,
    headers: {
      Authorization: `Bearer ${config.apiToken}`,
      ...(options.headers || {})
    }
  });
}

export async function kvGetJson(key, { scope = "events" } = {}) {
  const upstash = getUpstashConfig();
  if (upstash) {
    try {
      const raw = await upstashCommand(upstash, ["GET", key]);
      if (raw == null) return null;
      return typeof raw === "string" ? JSON.parse(raw) : raw;
    } catch {
      return null;
    }
  }

  const cf = getCloudflareConfig(scope);
  if (cf) {
    try {
      const res = await cfFetch(cf, `/values/${encodeURIComponent(key)}`);
      if (!res.ok) return null;
      return await res.json();
    } catch {
      return null;
    }
  }

  return null;
}

export async function kvSetJson(key, value, { scope = "events", ttlSeconds = null } = {}) {
  const payload = JSON.stringify(value);
  const upstash = getUpstashConfig();
  if (upstash) {
    try {
      const cmd = ttlSeconds
        ? ["SET", key, payload, "EX", String(ttlSeconds)]
        : ["SET", key, payload];
      await upstashCommand(upstash, cmd);
      return true;
    } catch {
      return false;
    }
  }

  const cf = getCloudflareConfig(scope);
  if (cf) {
    try {
      const query = ttlSeconds ? `?expiration_ttl=${encodeURIComponent(ttlSeconds)}` : "";
      const res = await cfFetch(cf, `/values/${encodeURIComponent(key)}${query}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: payload
      });
      return res.ok;
    } catch {
      return false;
    }
  }

  return false;
}

export async function kvListJson(prefix, { scope = "events", limit = 500 } = {}) {
  const upstash = getUpstashConfig();
  if (upstash) {
    try {
      const found = new Set(); // SCAN may return a key more than once
      let cursor = "0";
      do {
        const res = await upstashCommand(upstash, [
          "SCAN",
          cursor,
          "MATCH",
          `${prefix}*`,
          "COUNT",
          "200"
        ]);
        cursor = String(res?.[0] ?? "0");
        const batch = Array.isArray(res?.[1]) ? res[1] : [];
        for (const k of batch) {
          if (found.size < limit) found.add(k);
        }
      } while (cursor !== "0" && found.size < limit);
      const keys = [...found];

      if (!keys.length) return [];
      const values = [];
      for (let i = 0; i < keys.length; i += 500) {
        const chunk = await upstashCommand(upstash, ["MGET", ...keys.slice(i, i + 500)]);
        if (Array.isArray(chunk)) values.push(...chunk);
      }
      const rows = [];
      for (const raw of values) {
        if (!raw) continue;
        try {
          rows.push(typeof raw === "string" ? JSON.parse(raw) : raw);
        } catch {
          // skip malformed entries
        }
      }
      return rows;
    } catch {
      return [];
    }
  }

  const cf = getCloudflareConfig(scope);
  if (cf) {
    try {
      const keys = [];
      let cursor = "";
      const cfLimit = Math.min(limit, 1000);
      while (keys.length < cfLimit) {
        const pageLimit = Math.max(10, cfLimit - keys.length);
        const query = cursor
          ? `?prefix=${encodeURIComponent(prefix)}&limit=${pageLimit}&cursor=${encodeURIComponent(cursor)}`
          : `?prefix=${encodeURIComponent(prefix)}&limit=${pageLimit}`;
        const res = await cfFetch(cf, `/keys${query}`);
        if (!res.ok) break;
        const json = await res.json();
        const batch = Array.isArray(json?.result) ? json.result : [];
        for (const entry of batch) {
          if (entry?.name && keys.length < cfLimit) keys.push(entry.name);
        }
        cursor = json?.result_info?.cursor || "";
        if (!cursor || !batch.length) break;
      }

      const rows = [];
      // Fetch in modest parallel chunks to stay well inside serverless timeouts
      for (let i = 0; i < keys.length; i += 10) {
        const slice = keys.slice(i, i + 10);
        const settled = await Promise.all(
          slice.map(async (name) => {
            try {
              const r = await cfFetch(cf, `/values/${encodeURIComponent(name)}`);
              if (!r.ok) return null;
              return await r.json();
            } catch {
              return null;
            }
          })
        );
        for (const item of settled) {
          if (item != null) rows.push(item);
        }
      }
      return rows;
    } catch {
      return [];
    }
  }

  return [];
}
