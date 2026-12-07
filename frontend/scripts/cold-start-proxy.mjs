#!/usr/bin/env node
/**
 * cold-start-proxy.mjs — hold requests the way Render's free plan does, so the
 * waking state can be tested without waiting fifteen minutes for a real spin-down.
 *
 * Both Render services sleep after 15 minutes without traffic. The first request
 * after that does not fail: Render's proxy holds it while the instance boots, and
 * Render's own documentation puts that at 50 seconds or more. This proxy does the
 * same thing in front of any origin, so a local studio and API can be put through
 * the exact shape of a cold start in under a minute.
 *
 *   node scripts/cold-start-proxy.mjs --target http://127.0.0.1:8000 --port 8010 --hold-seconds 45
 *   BACKEND_URL=http://127.0.0.1:8010 npx next dev -p 3000
 *
 * Nothing is proxied until the hold expires: every request that arrives inside the
 * window is queued and released together. That is what makes the studio's
 * /api/wake probe answer "not answering yet" instead of a fast 502, and what a
 * visitor's own /api calls would sit behind.
 *
 * The clock starts at the FIRST request, not at process start, because that first
 * request is what wakes a sleeping instance.
 */

import http from "node:http";

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}

const PORT = Number(arg("port", "8010"));
const TARGET = arg("target", "http://127.0.0.1:8000").replace(/\/+$/, "");
const HOLD_SECONDS = Number(arg("hold-seconds", "45"));

let wokeAt = null;
let released = false;
const queue = [];

function releaseAll() {
  released = true;
  const waited = ((Date.now() - wokeAt) / 1000).toFixed(1);
  console.log(`[cold-start-proxy] released ${queue.length} held request(s) after ${waited}s`);
  for (const job of queue.splice(0)) void forward(job);
}

async function forward({ req, res, body }) {
  try {
    const headers = { ...req.headers };
    delete headers.host;
    delete headers["content-length"];

    const upstream = await fetch(`${TARGET}${req.url}`, {
      method: req.method,
      headers,
      body: req.method === "GET" || req.method === "HEAD" ? undefined : body,
      redirect: "manual",
    });

    const out = {};
    upstream.headers.forEach((value, key) => {
      out[key] = value;
    });
    res.writeHead(upstream.status, out);
    res.end(Buffer.from(await upstream.arrayBuffer()));
  } catch (error) {
    res.writeHead(502, { "content-type": "text/plain" });
    res.end(`cold-start-proxy: upstream did not answer (${error?.message ?? error})`);
  }
}

const server = http.createServer((req, res) => {
  const chunks = [];
  req.on("data", (c) => chunks.push(c));
  req.on("end", () => {
    const job = { req, res, body: Buffer.concat(chunks) };

    if (released) {
      void forward(job);
      return;
    }

    if (wokeAt === null) {
      wokeAt = Date.now();
      console.log(
        `[cold-start-proxy] first request ${req.method} ${req.url} — holding everything for ${HOLD_SECONDS}s, as a sleeping instance would`,
      );
      setTimeout(releaseAll, HOLD_SECONDS * 1000);
    }

    queue.push(job);
  });
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`[cold-start-proxy] listening on http://127.0.0.1:${PORT} -> ${TARGET} (hold ${HOLD_SECONDS}s from the first request)`);
});
