#!/usr/bin/env node
/**
 * fake-api.mjs — a stand-in for the FastAPI service, so a cold start can be
 * exercised locally without the Python stack.
 *
 * It answers the three things the studio's shell touches on load and nothing
 * else: the API's own /health (what the waking probe reads), a 401 from
 * /auth/me (an anonymous visitor), and empty collections for any other GET. It
 * is a stub, not a simulator: it never solves anything, and a page that needs a
 * real solve will say so.
 *
 *   node scripts/fake-api.mjs --port 8000
 *   node scripts/cold-start-proxy.mjs --target http://127.0.0.1:8000 --port 8010 --hold-seconds 45
 */

import http from "node:http";

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}

const PORT = Number(arg("port", "8000"));
const STARTED_AT = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");

function send(res, status, body) {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    "content-type": "application/json",
    "content-length": Buffer.byteLength(payload),
    "access-control-allow-origin": "*",
  });
  res.end(payload);
}

const server = http.createServer((req, res) => {
  const url = (req.url || "/").split("?")[0];

  if (req.method === "OPTIONS") {
    res.writeHead(204, {
      "access-control-allow-origin": "*",
      "access-control-allow-headers": "*",
      "access-control-allow-methods": "*",
    });
    res.end();
    return;
  }

  if (url === "/health" || url === "/api/v1/health") {
    send(res, 200, {
      status: "ok",
      build: { commit: "fake-api", build_time: STARTED_AT, native_core_loaded: false },
    });
    return;
  }

  if (url === "/api/v1/auth/me" || url === "/api/v1/auth/refresh" || url === "/api/v1/auth/clear-cookie") {
    send(res, 401, { detail: "Not authenticated", code: "auth_required" });
    return;
  }

  // Everything else: an empty collection for a GET, an empty object otherwise. A page
  // that needs a real result will say it got none, which is true of this stub.
  if (req.method === "GET") {
    send(res, 200, []);
    return;
  }
  send(res, 200, {});
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`[fake-api] listening on http://127.0.0.1:${PORT} (stub: /health, 401 from /auth/me, empty collections)`);
});
