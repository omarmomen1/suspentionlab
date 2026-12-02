import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";
import {
  APEXSIM_INVENTORY,
  APEXSIM_NUMBERS,
  APEXSIM_PANELS,
  KINEMATICS_INVENTORY,
  KINEMATICS_NUMBERS,
  KINEMATICS_PANELS,
  EVALUATION_INVENTORY,
  EVALUATION_NUMBERS,
  EVALUATION_PANELS,
  LAPSIM_INVENTORY,
  LAPSIM_NUMBERS,
  LAPSIM_PANELS,
  CORRELATION_INVENTORY,
  CORRELATION_NUMBERS,
  CORRELATION_PANELS,
  STUDIO_INVENTORIES,
} from "../components/studio/inventories";
import {
  buildInventory,
  cockpitNumberIds,
  isPinnable,
  panelClassName,
  panelVisibility,
  validateInventory,
} from "../components/studio/viewMode";

const ROOT = path.join(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(ROOT, rel), "utf8");

const PAGES: { page: string; file: string; inventory: typeof APEXSIM_INVENTORY; panels: typeof APEXSIM_PANELS; numbers: typeof APEXSIM_NUMBERS }[] = [
  { page: "apexsim", file: "app/apexsim/page.tsx", inventory: APEXSIM_INVENTORY, panels: APEXSIM_PANELS, numbers: APEXSIM_NUMBERS },
  { page: "kinematics", file: "app/kinematics/page.tsx", inventory: KINEMATICS_INVENTORY, panels: KINEMATICS_PANELS, numbers: KINEMATICS_NUMBERS },
  { page: "lap-sim", file: "app/lap-sim/page.tsx", inventory: LAPSIM_INVENTORY, panels: LAPSIM_PANELS, numbers: LAPSIM_NUMBERS },
  { page: "evaluation", file: "app/evaluation/page.tsx", inventory: EVALUATION_INVENTORY, panels: EVALUATION_PANELS, numbers: EVALUATION_NUMBERS },
  { page: "correlation", file: "app/correlation/page.tsx", inventory: CORRELATION_INVENTORY, panels: CORRELATION_PANELS, numbers: CORRELATION_NUMBERS },
];

describe("page inventory checklist", () => {
  it("passes validateInventory for every wired page", () => {
    expect(validateInventory(APEXSIM_INVENTORY)).toEqual([]);
    expect(validateInventory(KINEMATICS_INVENTORY)).toEqual([]);
    expect(validateInventory(LAPSIM_INVENTORY)).toEqual([]);
    expect(validateInventory(EVALUATION_INVENTORY)).toEqual([]);
    expect(validateInventory(CORRELATION_INVENTORY)).toEqual([]);
  });

  it("uses ids that are unique across every page", () => {
    const ids = [...APEXSIM_INVENTORY, ...KINEMATICS_INVENTORY, ...LAPSIM_INVENTORY, ...EVALUATION_INVENTORY, ...CORRELATION_INVENTORY].map((i) => i.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("declares both pages under the id the page passes to useStudioLayers", () => {
    for (const { page, inventory } of PAGES) {
      expect(STUDIO_INVENTORIES[page]).toBe(inventory);
    }
  });

  it("puts every declared item in exactly one layer, and no layer is empty", () => {
    for (const { inventory } of PAGES) {
      const grouped = buildInventory(inventory);
      const regrouped = grouped.flatMap((g) => g.items);
      expect(regrouped).toHaveLength(inventory.length);
      expect(grouped.length).toBeGreaterThan(0);
      for (const group of grouped) expect(group.items.length).toBeGreaterThan(0);
    }
  });

  it("gives every panel a rendered home on its page", () => {
    for (const { file, panels } of PAGES) {
      const src = read(file);
      // ApexSim maps tab -> panel id through PANEL_FOR_TAB, Kinematics writes the id on
      // the section itself. Either way the id must be in the page that renders it.
      expect(src, `${file} renders no panel sections`).toContain("panel-");
      for (const panel of panels) {
        expect(src, `${file} is missing a mounted section for ${panel.id}`).toContain(panel.id);
      }
    }
  });

  it("gives every cockpit number a value function on its page", () => {
    for (const { file, numbers } of PAGES) {
      const src = read(file);
      for (const number of numbers) {
        expect(src, `${file} has no value for ${number.id}`).toContain(number.id);
      }
    }
  });

  it("keeps the four headline numbers in the cockpit with nothing pinned", () => {
    expect(cockpitNumberIds(APEXSIM_NUMBERS, [])).toEqual([
      "apexsim.number.lap_time",
      "apexsim.number.peak_lat_g",
      "apexsim.number.min_plank_clearance",
      "apexsim.number.min_bumpstop_margin",
    ]);
    expect(cockpitNumberIds(KINEMATICS_NUMBERS, [])).toEqual([
      "kinematics.number.camber",
      "kinematics.number.roll_centre_height",
      "kinematics.number.motion_ratio",
      "kinematics.number.scrub_radius",
    ]);
  });

  it("adds a pinned number without dropping a headline number", () => {
    const withPin = cockpitNumberIds(APEXSIM_NUMBERS, ["apexsim.number.conservation_check"]);
    expect(withPin[0]).toBe("apexsim.number.conservation_check");
    expect(withPin).toHaveLength(5);
    expect(withPin).toContain("apexsim.number.min_bumpstop_margin");
  });

  it("only offers a pin where a pin can do something", () => {
    for (const { inventory } of PAGES) {
      for (const item of inventory) {
        const pinnable = isPinnable(item.kind);
        expect(pinnable).toBe(item.kind === "panel" || item.kind === "number");
      }
    }
  });
});

describe("what compact and full data put on screen", () => {
  it("shows every panel in full data", () => {
    const visibility = panelVisibility("full", APEXSIM_PANELS, [], "apexsim.panel.ggv");
    expect(visibility.shown).toEqual(APEXSIM_PANELS.map((p) => p.id));
    expect(visibility.hidden).toEqual([]);
  });

  it("shows the panel being looked at plus the pinned ones in compact", () => {
    const visibility = panelVisibility("compact", APEXSIM_PANELS, ["apexsim.panel.damperscope"], "apexsim.panel.ggv");
    expect(visibility.shown).toEqual(["apexsim.panel.ggv", "apexsim.panel.damperscope"]);
    expect(visibility.hidden).not.toContain("apexsim.panel.ggv");
    expect(visibility.hidden).toContain("apexsim.panel.compare");
    expect(visibility.shown.length + visibility.hidden.length).toBe(APEXSIM_PANELS.length);
  });

  it("never leaves compact blank when nothing is pinned and no panel is selected", () => {
    const visibility = panelVisibility("compact", APEXSIM_PANELS, [], null);
    expect(visibility.shown).toEqual([APEXSIM_PANELS[0].id]);
  });

  it("marks hidden panels with a class instead of dropping them from the page", () => {
    const visibility = panelVisibility("compact", KINEMATICS_PANELS, [], "kinematics.panel.rc");
    expect(panelClassName(visibility, "kinematics.panel.rc")).toBe("");
    expect(panelClassName(visibility, "kinematics.panel.optimizer")).toBe("hidden");
  });
});

describe("studio cockpit wiring", () => {
  it("does not reuse the v2 studio-shell test id, so both shells can coexist", () => {
    const cockpit = read("components/studio/StudioShell.tsx");
    const v2 = read("components/v2/StudioShell.tsx");
    expect(v2).toContain('data-testid="studio-shell"');
    expect(cockpit).toContain('data-testid="studio-cockpit"');
    expect(cockpit).not.toContain('data-testid="studio-shell"');
  });

  it("keeps every panel mounted and hides with a class on both wired pages", () => {
    for (const { file } of PAGES) {
      const src = read(file);
      expect(src, `${file} should hide panels with panelClassName`).toContain("panelClassName(visibility");
      expect(src, `${file} should not unmount panels with a tab condition`).not.toMatch(
        /\{activeTab === "[a-z]+" && \(/,
      );
    }
  });
});
