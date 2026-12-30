import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function send(res, status, payload) {
  res.statusCode = status;
  res.setHeader?.("Content-Type", "application/json; charset=utf-8");
  res.setHeader?.("Cache-Control", "no-store");
  res.end ? res.end(JSON.stringify(payload)) : res.json?.(payload);
}

export default async function handler(req, res) {
  const url = new URL(req.url || "/", "https://claimfinder.invalid");
  const routed = url.searchParams.get("__claimfinder_route");
  const route = (routed || url.pathname.replace(/^\/api\/?/, "")).replace(/^\/+|\/+$/g, "");

  if (req.method === "GET" && (route === "" || route === "health")) {
    return send(res, 200, {
      ok: true,
      service: "claimfinder",
      status: "research-foundation",
      countries: ["US", "AU", "CA", "GB"]
    });
  }

  if (req.method === "GET" && route === "claimfinder/sources") {
    try {
      const file = path.join(ROOT, "data", "claimfinder", "sources.json");
      const catalog = JSON.parse(fs.readFileSync(file, "utf8"));
      res.setHeader?.("Cache-Control", "public, max-age=3600, stale-while-revalidate=86400");
      return send(res, 200, { ok: true, catalog });
    } catch {
      return send(res, 503, { ok: false, error: "Official source directory is temporarily unavailable." });
    }
  }

  return send(res, 404, { ok: false, error: "Route not found." });
}
