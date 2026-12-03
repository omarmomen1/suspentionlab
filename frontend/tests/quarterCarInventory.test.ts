import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";
import { QCAR_DETAILS, QCAR_INVENTORY, QCAR_NUMBERS, QCAR_PANELS } from "../app/quarter-car/inventory";
import {
  buildInventory,
  cockpitNumberIds,
  panelClassName,
  panelVisibility,
  validateInventory,
} from "../components/studio/viewMode";

const ROOT = path.join(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(ROOT, rel), "utf8");

const PAGE = "app/quarter-car/page.tsx";

describe("quarter-car page inventory checklist", () => {
  it("passes validateInventory", () => {
    expect(validateInventory(QCAR_INVENTORY)).toEqual([]);
  });

  it("declares every item in exactly one layer and no layer is empty", () => {
    const grouped = buildInventory(QCAR_INVENTORY);
    expect(grouped.flatMap((g) => g.items)).toHaveLength(QCAR_INVENTORY.length);
    expect(grouped.length).toBe(3);
    for (const group of grouped) expect(group.items.length).toBeGreaterThan(0);
  });

  it("covers the panels, numbers and details as separate groups", () => {
    expect(QCAR_PANELS).toHaveLength(7);
    expect(QCAR_NUMBERS).toHaveLength(4);
    expect(QCAR_DETAILS.length).toBeGreaterThan(10);
    const ids = QCAR_INVENTORY.map((i) => i.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("gives every panel a mounted section on the page, in inventory order", () => {
    const src = read(PAGE);
    let cursor = -1;
    for (const panel of QCAR_PANELS) {
      const at = src.indexOf(`panelClassName(visibility, "${panel.id}")`);
      expect(at, `${PAGE} is missing a mounted section for ${panel.id}`).toBeGreaterThan(-1);
      expect(at, `${panel.id} is mounted out of order`).toBeGreaterThan(cursor);
      cursor = at;
    }
  });

  it("gives every cockpit number its inventory id on the page", () => {
    const src = read(PAGE);
    for (const number of QCAR_NUMBERS) {
      expect(src, `${PAGE} has no cockpit entry for ${number.id}`).toContain(`id: "${number.id}"`);
    }
  });

  it("keeps every panel mounted instead of unmounting the ones off screen", () => {
    const src = read(PAGE);
    expect(src).not.toMatch(/\{activeTab === \d+ &&/);
    expect(src).toContain("panelVisibility(layers.mode, QCAR_PANELS");
  });

  it("hands the drawer the whole page, not only the panels", () => {
    const src = read(PAGE);
    expect(src).toContain("inventory={QCAR_INVENTORY}");
    expect(src).toContain('useStudioLayers("quarter-car")');
  });

  it("keeps the four headline numbers in the cockpit with nothing pinned", () => {
    expect(cockpitNumberIds(QCAR_NUMBERS, [])).toEqual([
      "qcar.number.sprung_fn",
      "qcar.number.sprung_zeta",
      "qcar.number.rms_body_accel_wk",
      "qcar.number.peak_susp_travel",
    ]);
  });

  it("shows the panel being looked at plus the pinned ones in compact", () => {
    const visibility = panelVisibility("compact", QCAR_PANELS, ["qcar.panel.psd_analysis"], "qcar.panel.bode_frf");
    expect(visibility.shown).toEqual(["qcar.panel.bode_frf", "qcar.panel.psd_analysis"]);
    expect(visibility.shown.length + visibility.hidden.length).toBe(QCAR_PANELS.length);
    expect(panelClassName(visibility, "qcar.panel.time_domain")).toBe("hidden");
    expect(panelClassName(visibility, "qcar.panel.bode_frf")).toBe("");
  });
});
