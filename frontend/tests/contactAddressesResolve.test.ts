import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

/**
 * The site used to publish addresses at a domain that does not exist.
 *
 * `suspensionlab.pro` returns NXDOMAIN on A, MX and NS (dns.google, 15 Dec 2026,
 * with gumroad.com as the control), so every mailto at that domain was a dead
 * link: support, security, legal, privacy and the enterprise/invoice path. The
 * Pro card was the one that cost a sale, because its purchase path was that
 * mailto, but the footer carried a dead support address on every page.
 *
 * These tests fail if a dead address comes back, or if a mailto is added that
 * does not go to the address the site actually reads.
 */

const root = path.resolve(import.meta.dirname, "..");
const WORKING_ADDRESS = "omarmomen685@gmail.com";
const DEAD_DOMAIN = "suspensionlab.pro";

function walk(dir: string): string[] {
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walk(full));
    else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) out.push(full);
  }
  return out;
}

const sources = [
  ...walk(path.join(root, "app")),
  ...walk(path.join(root, "components")),
  ...walk(path.join(root, "lib")),
];

describe("contact addresses", () => {
  it("no source file publishes an address at the domain that does not resolve", () => {
    expect(sources.length).toBeGreaterThan(100);
    for (const file of sources) {
      const content = fs.readFileSync(file, "utf8");
      const rel = path.relative(root, file);
      expect(content, `${rel} still carries an @${DEAD_DOMAIN} address`).not.toContain(`@${DEAD_DOMAIN}`);
    }
  });

  it("every literal mailto in the app goes to the address the site reads", () => {
    let seen = 0;
    for (const file of sources) {
      const content = fs.readFileSync(file, "utf8");
      const rel = path.relative(root, file);
      for (const match of content.matchAll(/mailto:([^"'`?\s)]+)/g)) {
        const address = match[1];
        if (address.startsWith("$")) continue;
        seen += 1;
        expect(address, `${rel} mails ${address}`).toBe(WORKING_ADDRESS);
      }
    }
    expect(seen).toBeGreaterThanOrEqual(10);
  });

  it("the footer contact link is the working address", () => {
    const layout = fs.readFileSync(path.join(root, "app", "layout.tsx"), "utf8");
    expect(layout).toContain(`mailto:${WORKING_ADDRESS}`);
  });

  it("the legal and setup-report constants are the working address", () => {
    for (const rel of ["app/legal/terms/page.tsx", "app/legal/privacy/page.tsx", "app/setup-reports/page.tsx"]) {
      const content = fs.readFileSync(path.join(root, rel), "utf8");
      expect(content, `${rel} constant`).toMatch(new RegExp(`(EMAIL|CONTACT_EMAIL)\\s*=\\s*"${WORKING_ADDRESS}"`));
    }
  });
});
