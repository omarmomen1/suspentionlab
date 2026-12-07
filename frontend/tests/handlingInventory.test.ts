import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";
import {
  HANDLING_DETAILS,
  HANDLING_INVENTORY,
  HANDLING_NUMBERS,
  HANDLING_PANELS,
} from "../app/handling/inventory";
import {
  buildInventory,
  cockpitNumberIds,
  panelClassName,
  panelVisibility,
  validateInventory,
} from "../components/studio/viewMode";

const ROOT = path.join(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(ROOT, rel), "utf8");

const PAGE = "app/handling/page.tsx";

describe("handling page inventory checklist", () => {
  it("passes validateInventory", () => {
    expect(validateInventory(HANDLING_INVENTORY)).toEqual([]);
  });

  it("declares every item in exactly one layer and no layer is empty", () => {
    const grouped = buildInventory(HANDLING_INVENTORY);
    expect(grouped.flatMap((g) => g.items)).toHaveLength(HANDLING_INVENTORY.length);
    expect(grouped.length).toBe(3);
    for (const group of grouped) expect(group.items.length).toBeGreaterThan(0);
  });

  it("covers the panels, numbers and details as separate groups", () => {
    expect(HANDLING_PANELS).toHaveLength(6);
    expect(HANDLING_NUMBERS).toHaveLength(5);
    expect(HANDLING_DETAILS.length).toBeGreaterThan(10);
    const ids = HANDLING_INVENTORY.map((i) => i.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("gives every panel a mounted section on the page, in inventory order", () => {
    const src = read(PAGE);
    let cursor = -1;
    for (const panel of HANDLING_PANELS) {
      const at = src.indexOf(`panelClassName(visibility, "${panel.id}")`);
      expect(at, `${PAGE} is missing a mounted section for ${panel.id}`).toBeGreaterThan(-1);
      expect(at, `${panel.id} is mounted out of order`).toBeGreaterThan(cursor);
      cursor = at;
    }
  });

  it("gives every cockpit number its inventory id on the page", () => {
    const src = read(PAGE);
    for (const number of HANDLING_NUMBERS) {
      expect(src, `${PAGE} has no cockpit entry for ${number.id}`).toContain(`id: "${number.id}"`);
    }
  });

  it("shows a dash, not a zero, for a number with no run behind it", () => {
    const src = read(PAGE);
    // The cockpit must agree with the verdict rail before the first solve: "BALANCED" or
    // "0.00 deg/g" with no run is a fabricated answer, so each number dashes on its source.
    const block = src.slice(src.indexOf("numbers={["), src.indexOf("]}", src.indexOf("numbers={[")));
    expect(block).toContain("handling.number.understeer_gradient");
    expect(block).not.toMatch(/value: isRunning \?/);
    for (const line of block.split("\n").filter((l) => l.includes("handling.number."))) {
      expect(line).toMatch(/value: no(Diagram|Scenario) \?/);
    }
    expect(src).toContain("const noDiagram = isRunning || !diagramData;");
    expect(src).toContain("const noScenario = isRunning || !scenarioData;");
  });

  it("keeps every panel mounted instead of unmounting the ones off screen", () => {
    const src = read(PAGE);
    expect(src).not.toMatch(/\{activeTab === \d+ &&/);
    expect(src).toContain("panelVisibility(layers.mode, HANDLING_PANELS");
  });

  it("hands the drawer the whole page, not only the panels", () => {
    const src = read(PAGE);
    expect(src).toContain("inventory={HANDLING_INVENTORY}");
    expect(src).toContain('useStudioLayers("handling")');
  });

  it("keeps the five headline numbers in the cockpit with nothing pinned", () => {
    expect(cockpitNumberIds(HANDLING_NUMBERS, [])).toEqual([
      "handling.number.understeer_gradient",
      "handling.number.understeer_1g",
      "handling.number.peak_lat_g",
      "handling.number.yaw_time_constant",
      "handling.number.limiting_axle",
    ]);
  });

  it("shows the panel being looked at plus the pinned ones in compact", () => {
    const visibility = panelVisibility(
      "compact",
      HANDLING_PANELS,
      ["handling.panel.sensitivity"],
      "handling.panel.load_transfer",
    );
    expect(visibility.shown).toEqual(["handling.panel.load_transfer", "handling.panel.sensitivity"]);
    expect(visibility.shown.length + visibility.hidden.length).toBe(HANDLING_PANELS.length);
    expect(panelClassName(visibility, "handling.panel.diagram")).toBe("hidden");
    expect(panelClassName(visibility, "handling.panel.load_transfer")).toBe("");
  });
});
