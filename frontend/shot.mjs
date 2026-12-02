import { chromium } from "playwright";
import fs from "node:fs";

const OUT = "/downloads";
const BASE = "http://localhost:3000";

const shots = [];
const problems = [];

async function capture(browser, { name, url, width, height, before }) {
  const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  const errors = [];
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text().slice(0, 300));
  });
  page.on("pageerror", (e) => errors.push("pageerror: " + String(e).slice(0, 300)));
  await page.goto(BASE + url, { waitUntil: "domcontentloaded", timeout: 45000 });
  await page.waitForTimeout(2500);
  if (before) await before(page);
  await page.waitForTimeout(800);
  const file = `${OUT}/${name}.png`;
  await page.screenshot({ path: file, fullPage: false });
  const info = await page.evaluate(() => {
    const shown = Array.from(document.querySelectorAll('[data-panel-state="shown"]')).map((e) => e.getAttribute("data-testid"));
    const hidden = Array.from(document.querySelectorAll('[data-panel-state="hidden"]')).map((e) => e.getAttribute("data-testid"));
    const chips = document.querySelector('[data-testid="panel-chips"]');
    const nums = document.querySelector('[data-testid="studio-numbers"]');
    const cockpit = document.querySelector('[data-testid="studio-cockpit"]');
    return {
      cockpit: Boolean(cockpit),
      shown,
      hidden,
      chipText: chips ? chips.innerText.replace(/\n+/g, " | ").slice(0, 400) : null,
      numbers: nums ? nums.innerText.replace(/\n+/g, " ").slice(0, 300) : null,
      drawerItems: document.querySelector('[data-testid="everything-drawer"]')
        ? document.querySelector('[data-testid="everything-drawer"]').innerText.replace(/\n+/g, " | ").slice(0, 200)
        : null,
      bodyScrollWidth: document.body.scrollWidth,
      innerWidth: window.innerWidth,
    };
  });
  shots.push({ name, url, width, info, errors: errors.slice(0, 6) });
  if (errors.length) problems.push({ name, errors: errors.slice(0, 6) });
  await ctx.close();
}

const browser = await chromium.launch();

await capture(browser, { name: "apexsim-1440-compact", url: "/apexsim", width: 1440, height: 950 });
await capture(browser, {
  name: "apexsim-1440-full",
  url: "/apexsim",
  width: 1440,
  height: 950,
  before: async (p) => {
    await p.click('[data-testid="view-mode-full"]');
    await p.waitForTimeout(600);
  },
});
await capture(browser, {
  name: "apexsim-1440-drawer",
  url: "/apexsim",
  width: 1440,
  height: 950,
  before: async (p) => {
    await p.click('[data-testid="open-everything-drawer"]');
    await p.waitForTimeout(600);
  },
});
await capture(browser, { name: "apexsim-390-compact", url: "/apexsim", width: 390, height: 844 });
await capture(browser, { name: "kinematics-1440-compact", url: "/kinematics", width: 1440, height: 950 });
await capture(browser, {
  name: "kinematics-1440-full",
  url: "/kinematics",
  width: 1440,
  height: 950,
  before: async (p) => {
    await p.click('[data-testid="view-mode-full"]');
    await p.waitForTimeout(600);
  },
});
await capture(browser, {
  name: "kinematics-1440-drawer",
  url: "/kinematics",
  width: 1440,
  height: 950,
  before: async (p) => {
    await p.click('[data-testid="open-everything-drawer"]');
    await p.waitForTimeout(600);
  },
});
await capture(browser, { name: "kinematics-390-compact", url: "/kinematics", width: 390, height: 844 });

await browser.close();
fs.writeFileSync("/tmp/shots.json", JSON.stringify({ shots, problems }, null, 2));
console.log(JSON.stringify({ shots, problems }, null, 2));
