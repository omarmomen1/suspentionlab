import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";
import { FCAR_DETAILS, FCAR_INVENTORY, FCAR_NUMBERS, FCAR_PANELS } from "../app/full-car/inventory";
import {
  buildInventory,
  cockpitNumberIds,
  panelClassName,
  panelVisibility,
  validateInventory,
} from "../components/studio/viewMode";

const ROOT = path.join(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(ROOT, rel), "utf8");

const PAGE = "app/full-car/page.tsx";

describe("full-car page inventory checklist", () => {
  it("passes validateInventory", () => {
    expect(validateInventory(FCAR_INVENTORY)).toEqual([]);
  });

  it("declares every item in exactly one layer and no layer is empty", () => {
    const grouped = buildInventory(FCAR_INVENTORY);
    expect(grouped.flatMap((g) => g.items)).toHaveLength(FCAR_INVENTORY.length);
    expect(grouped.length).toBe(3);
    for (const group of grouped) expect(group.items.length).toBeGreaterThan(0);
  });

  it("covers the panels, numbers and details as separate groups", () => {
    expect(FCAR_PANELS).toHaveLength(5);
    expect(FCAR_NUMBERS).toHaveLength(4);
    expect(FCAR_DETAILS.length).toBeGreaterThan(10);
    const ids = FCAR_INVENTORY.map((i) => i.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("gives every panel a mounted section on the page, in inventory order", () => {
    const src = read(PAGE);
    let cursor = -1;
    for (const panel of FCAR_PANELS) {
      const at = src.indexOf(`panelClassName(visibility, "${panel.id}")`);
      expect(at, `${PAGE} is missing a mounted section for ${panel.id}`).toBeGreaterThan(-1);
      expect(at, `${panel.id} is mounted out of order`).toBeGreaterThan(cursor);
      cursor = at;
    }
  });

  it("gives every cockpit number its inventory id on the page", () => {
    const src = read(PAGE);
    for (const number of FCAR_NUMBERS) {
      expect(src, `${PAGE} has no cockpit entry for ${number.id}`).toContain(`id: "${number.id}"`);
    }
  });

  it("keeps every panel mounted instead of unmounting the ones off screen", () => {
    const src = read(PAGE);
    expect(src).not.toMatch(/\{activeTab === \d+ &&/);
    expect(src).toContain("panelVisibility(layers.mode, FCAR_PANELS");
  });

  it("hands the drawer the whole page, not only the panels", () => {
    const src = read(PAGE);
    expect(src).toContain("inventory={FCAR_INVENTORY}");
    expect(src).toContain('useStudioLayers("full-car")');
  });

  it("keeps the four headline numbers in the cockpit with nothing pinned", () => {
    expect(cockpitNumberIds(FCAR_NUMBERS, [])).toEqual([
      "fcar.number.heave_fn",
      "fcar.number.roll_fn",
      "fcar.number.pitch_fn",
      "fcar.number.rms_heave_accel",
    ]);
  });

  it("shows the panel being looked at plus the pinned ones in compact", () => {
    const visibility = panelVisibility("compact", FCAR_PANELS, ["fcar.panel.pitch_roll"], "fcar.panel.load_transfer");
    expect(visibility.shown).toEqual(["fcar.panel.pitch_roll", "fcar.panel.load_transfer"]);
    expect(visibility.shown.length + visibility.hidden.length).toBe(FCAR_PANELS.length);
    expect(panelClassName(visibility, "fcar.panel.footprints")).toBe("hidden");
    expect(panelClassName(visibility, "fcar.panel.load_transfer")).toBe("");
  });
});
