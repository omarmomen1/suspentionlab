import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  LAP14_DETAILS,
  LAP14_EXPORT_ITEM,
  LAP14_INVENTORY,
  LAP14_NUMBERS,
  LAP14_PANELS,
  lap14Inventory,
} from "../app/14dof/inventory";
import { buildInventory, validateInventory } from "../components/studio/viewMode";

const page = readFileSync(join(__dirname, "../app/14dof/page.tsx"), "utf8");

describe("14-DOF page inventory", () => {
  it("is a clean checklist: unique ids, every item in one layer, every label set", () => {
    expect(validateInventory(LAP14_INVENTORY)).toEqual([]);
    expect(LAP14_INVENTORY.length).toBe(LAP14_NUMBERS.length + LAP14_PANELS.length + LAP14_DETAILS.length);
  });

  it("groups into the cockpit, the panels and the details", () => {
    const groups = buildInventory(LAP14_INVENTORY);
    expect(groups.map((g) => g.layer)).toEqual([1, 2, 3]);
    expect(groups[0].items.map((i) => i.id)).toEqual(LAP14_NUMBERS.map((i) => i.id));
    expect(groups[1].items.map((i) => i.id)).toEqual(LAP14_PANELS.map((i) => i.id));
  });

  it("declares the three charts this page has", () => {
    expect(LAP14_PANELS.map((p) => p.id)).toEqual([
      "lap14.panel.travel",
      "lap14.panel.load",
      "lap14.panel.attitude",
    ]);
  });

  it("mounts every declared panel on the page, so the layer model can hide it without losing it", () => {
    for (const panel of LAP14_PANELS) {
      expect(page, panel.id).toContain(`panelClassName(visibility, "${panel.id}")`);
    }
  });

  it("wires the shell to the inventory, the view mode and the chips", () => {
    expect(page).toContain('useStudioLayers("14dof")');
    expect(page).toContain("inventory={lap14Inventory(LAP14_HAS_EXPORT)}");
    expect(page).toContain("<PanelChips");
    expect(page).toContain("panels={LAP14_PANELS}");
    expect(page).toContain("mode={layers.mode}");
  });

  it("declares the PDF export, and lists it only when the page renders one", () => {
    // The export is #116's work and has landed: the checklist carries it, and the drawer
    // must never claim a control the page does not render.
    expect(LAP14_EXPORT_ITEM).toMatchObject({ id: "lap14.action.export_pdf", kind: "action", layer: 3 });
    expect(lap14Inventory(false).map((i) => i.id)).not.toContain("lap14.action.export_pdf");
    expect(lap14Inventory(true).map((i) => i.id)).toContain("lap14.action.export_pdf");
    expect(lap14Inventory(true).length).toBe(LAP14_INVENTORY.length + 1);
    expect(validateInventory(lap14Inventory(true))).toEqual([]);

    // And the flag tells the truth about the page: the export control is really rendered.
    const hasExport = /const LAP14_HAS_EXPORT = (true|false);/.exec(page)?.[1] === "true";
    expect(hasExport).toBe(true);
    expect(page).toContain("<PDFExport");
  });

  it("keeps the honest states the page is built on", () => {
    // A dash, not a zero, before a run has produced a number.
    expect(page).toContain('"\\u2014"');
    // The simulation-only notice, the four known limits and the bounded-run ceiling survive the reorganisation.
    expect(page).toContain("Simulation only.");
    expect(page).toContain("known-limits");
    expect(page).toContain("SYNC_RUN_LIMIT_S");
    expect(page).toContain('feature="14-DOF lap simulation"');
  });
});
