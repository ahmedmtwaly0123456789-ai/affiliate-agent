#!/usr/bin/env node
/**
 * Local dev server for Smart Tutor Cloud (mirrors Vercel routing):
 *   /api/*      → api/[...path].js handler
 *   /app.js etc → static files from public/
 *   /dashboard  → dashboard.html, /factory → factory.html
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import handler from "../api/[...path].js";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const PUBLIC = path.join(ROOT, "public");
const PORT = Number(process.env.PORT || 3456);

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".txt": "text/plain; charset=utf-8"
};

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://localhost:${PORT}`);
  const p = url.pathname;

  if (p.startsWith("/api/")) {
    // wrap the native response with the Vercel-style helpers the API uses
    const wrapped = {
      statusCode: 200,
      headers: {},
      setHeader(k, v) {
        this.headers[k.toLowerCase()] = v;
        res.setHeader(k, v);
      },
      status(code) {
        this.statusCode = code;
        return this;
      },
      json(obj) {
        const body = JSON.stringify(obj);
        res.writeHead(this.statusCode, {
          "Content-Type": "application/json; charset=utf-8",
          ...this.headers
        });
        res.end(body);
        return this;
      },
      send(val) {
        res.writeHead(this.statusCode, this.headers);
        res.end(val);
        return this;
      },
      redirect(code, loc) {
        res.writeHead(code, { Location: loc });
        res.end();
        return this;
      },
      end: (...a) => res.end(...a),
      write: (...a) => res.write(...a),
      writeHead: (...a) => res.writeHead(...a),
      on: (...a) => res.on(...a),
      once: (...a) => res.once(...a),
      emit: (...a) => res.emit(...a),
      headersSent: false
    };
    Object.defineProperty(wrapped, "headersSent", { get: () => res.headersSent });
    return handler(req, wrapped);
  }

  // static files with clean routes
  let file = null;
  if (p === "/" || p === "/index.html") file = "index.html";
  else if (p === "/dashboard" || p === "/dashboard.html") file = "dashboard.html";
  else if (p === "/factory" || p === "/factory.html") file = "factory.html";
  else if (p === "/pipeline" || p === "/pipeline.html") file = "pipeline.html";
  else file = path.normalize(p).replace(/^([/\\.])+/, "");

  const full = path.join(PUBLIC, file);
  if (!full.startsWith(PUBLIC) || !fs.existsSync(full) || fs.statSync(full).isDirectory()) {
    res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
    return res.end("404");
  }
  const ext = path.extname(full);
  res.writeHead(200, { "Content-Type": MIME[ext] || "application/octet-stream" });
  fs.createReadStream(full).pipe(res);
});

server.listen(PORT, () => {
  console.log(`Smart Tutor dev server → http://localhost:${PORT}`);
});
