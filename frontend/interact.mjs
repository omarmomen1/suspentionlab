import { chromium } from "playwright";
import fs from "node:fs";

const BASE = "http://localhost:3000";
const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1440, height: 950 } });
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));

const state = async () =>
  page.evaluate(() => ({
    shown: Array.from(document.querySelectorAll('[data-panel-state="shown"]')).map((e) => e.getAttribute("data-testid")),
    chips: Array.from(document.querySelectorAll('[data-testid^="panel-chip-"]')).map((e) => e.textContent),
    numbers: Array.from(document.querySelectorAll('[data-testid="studio-numbers"] dt')).map((e) => e.textContent),
  }));

await page.goto(BASE + "/apexsim", { waitUntil: "domcontentloaded" });
await page.waitForTimeout(2500);
const s0 = await state();

// 1. Pin a hidden panel from its chip, then look at another panel.
await page.click('[aria-label="Pin GGV & Balance"]');
await page.waitForTimeout(400);
const s1 = await state();
await page.click('[data-testid="panel-chip-apexsim.panel.damperscope"]');
await page.waitForTimeout(400);
const s2 = await state();

// 3. Pin survives a reload.
await page.reload({ waitUntil: "domcontentloaded" });
await page.waitForTimeout(2500);
const s3 = await state();

// 4. Pinning a number in the drawer adds it to the cockpit.
await page.click('[data-testid="open-everything-drawer"]');
await page.waitForTimeout(400);
await page.click('[aria-label="Pin Conservation check"]');
await page.waitForTimeout(300);
await page.click('[data-testid="everything-drawer"] button[aria-label="Close"]');
await page.waitForTimeout(400);
const s4 = await state();

// 5. Unpin everything and switch to full data, then back to compact.
await page.click('[data-testid="view-mode-full"]');
await page.waitForTimeout(400);
const s5 = await state();
await page.click('[data-testid="view-mode-compact"]');
await page.waitForTimeout(400);
const s6 = await state();
await page.screenshot({ path: "/downloads/apexsim-pinned-compact.png" });

// 6. Kinematics: a chip, then full data.
await page.goto(BASE + "/kinematics", { waitUntil: "domcontentloaded" });
await page.waitForTimeout(2500);
const k0 = await state();
await page.click('[data-testid="panel-chip-kinematics.panel.mr"]');
await page.waitForTimeout(400);
const k1 = await state();

await browser.close();
const out = { s0, s1, s2, s3, s4, s5, s6, k0, k1, errors };
fs.writeFileSync("/tmp/interact.json", JSON.stringify(out, null, 2));
console.log(JSON.stringify(out, null, 2));
