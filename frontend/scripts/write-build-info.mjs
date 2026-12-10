#!/usr/bin/env node
/**
 * Bakes the studio's build identity into the artefact.
 *
 * The deployed bundle has no .git, so the served commit cannot be discovered at
 * runtime. This script runs before `next build` (npm prebuild) and writes the
 * facts once, at build time, into lib/build-info.generated.json. The /health and
 * /ready route handlers read that file; nothing at runtime shells out to git.
 *
 * Resolution order:
 *   1. the host's build environment (Render sets RENDER_GIT_COMMIT; GitHub and
 *      Vercel set their own),
 *   2. `git rev-parse HEAD` in the build checkout, when .git is present,
 *   3. "unknown" - written honestly, and /health answers 503 for it.
 *
 * The generated file is gitignored on purpose: a committed sha would be a stale
 * claim in the repository. It is produced by `npm run build`, `npm run type-check`
 * and `npm test` through their pre-scripts.
 */
import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const frontendRoot = join(here, "..");
const outFile = join(frontendRoot, "lib", "build-info.generated.json");
// The same facts as a static asset. A static site has no /health route to ask,
// so the deploy proof has to be a file a curl can read: <origin>/build-info.json.
const publicFile = join(frontendRoot, "public", "build-info.json");

// Order matters: the host that is actually building us first.
const COMMIT_ENV_CHAIN = [
  "RENDER_GIT_COMMIT",
  "GITHUB_SHA",
  "VERCEL_GIT_COMMIT_SHA",
  "SOURCE_COMMIT",
  "COMMIT_SHA",
  "GIT_COMMIT",
];
const SHA_RE = /^[0-9a-f]{7,64}$/i;

function commitFromEnv() {
  for (const name of COMMIT_ENV_CHAIN) {
    const value = (process.env[name] || "").trim();
    if (SHA_RE.test(value)) return { commit: value.toLowerCase(), source: name };
  }
  return null;
}

function commitFromGit() {
  try {
    const out = execFileSync("git", ["rev-parse", "HEAD"], {
      cwd: frontendRoot,
      stdio: ["ignore", "pipe", "ignore"],
      timeout: 5000,
    })
      .toString()
      .trim();
    if (SHA_RE.test(out)) return { commit: out.toLowerCase(), source: "git rev-parse HEAD (build checkout)" };
  } catch {
    // No .git in the build context: fall through to unknown.
  }
  return null;
}

function backendOrigin() {
  const raw = (process.env.BACKEND_URL || "").trim().replace(/\/+$/, "");
  if (!raw) return "";
  // Same rule next.config.mjs uses for the /api rewrite destination.
  return raw.replace(/\/api(?:\/v\d+)?$/, "");
}

const resolved = commitFromEnv() || commitFromGit() || { commit: "unknown", source: "unavailable" };
const record = {
  service: "suspensionlab-studio",
  commit: resolved.commit,
  commit_source: resolved.source,
  built_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
  backend_origin: backendOrigin(),
};

writeFileSync(outFile, JSON.stringify(record, null, 2) + "\n");
mkdirSync(join(frontendRoot, "public"), { recursive: true });
writeFileSync(publicFile, JSON.stringify(record, null, 2) + "\n");
console.log(
  `[build-info] commit=${record.commit} source=${record.commit_source} built_at=${record.built_at} backend=${record.backend_origin || "(unset)"}`,
);
