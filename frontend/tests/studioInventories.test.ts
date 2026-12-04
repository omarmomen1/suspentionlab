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
  LAPSIM_INVENTORY,
  CORRELATION_INVENTORY,
} from "../components/studio/inventories";
import { STUDIO_INVENTORIES } from "../components/studio/inventoryRegistry";
import {
  StudioItem,
  buildInventory,
  cockpitNumberIds,
  isPinnable,
  panelClassName,
  panelVisibility,
  validateInventory,
} from "../components/studio/viewMode";

const ROOT = path.join(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(ROOT, rel), "utf8");

/**
 * Pages that mount the studio shell but are not in the registry, because their panel
 * inventory is generated from a `TABS` array inside the page file and cannot be imported
 * without moving that array out. They declare panels only, no numbers, controls or actions.
 */
const UNREGISTERED = ["handling", "quarter-car", "full-car"];

/**
 * Documented gaps. The checklist is not allowed to go green by ignoring these, so each check
 * below asserts its result against this list exactly: a page that is still here passes, a page
 * that has been fixed fails the test until its entry is deleted. Shrink only.
 */
const KNOWN_MISSING_PANELS: Record<string, string[]> = {
  // Follow-up: the setups card has to become a panel the deck can hide. That changes what
  // Compact shows on /garage, so it is a deliberate change and not a test fix.
  garage: ["garage.panel.setups"],
};

const KNOWN_MISSING_NUMBERS: Record<string, string[]> = {
  // Follow-up: whether tolerance and hash belong in the cockpit is a decision about what the
  // runs page is for, not a bug. Both values exist on the page; neither is a cockpit number yet.
  runs: ["runs.number.tolerance", "runs.number.hash"],
};

const KNOWN_UNHIDDEN_PAGES: string[] = [
  // Same follow-up as garage.panel.setups above: one change fixes both entries.
  "garage",
];

const PAGES = Object.entries(STUDIO_INVENTORIES).map(([page, inventory]) => ({
  page,
  file: `app/${page}/page.tsx`,
  inventory,
  panels: inventory.filter((i) => i.kind === "panel"),
  numbers: inventory.filter((i) => i.kind === "number"),
}));

/** Every studio page in the app, registered or not. */
const SHELL_PAGES = fs
  .readdirSync(path.join(ROOT, "app"), { withFileTypes: true })
  .filter((d) => d.isDirectory())
  .map((d) => d.name)
  .filter((name) => {
    const file = path.join(ROOT, "app", name, "page.tsx");
    return fs.existsSync(file) && fs.readFileSync(file, "utf8").includes("useStudioLayers(");
  })
  .sort();

/**
 * Where a declared item is mounted on its page.
 *
 * Three styles are in use, and the check accepts all three:
 * 1. the page writes the id at the mount (apexsim, kinematics);
 * 2. the page takes the item from its imported array by index (`PANELS[2]`, `PANELS[idx]`,
 *    or a deck that renders the whole array), so no id appears in the page source;
 * 3. the page builds the id from a template (`settings.panel.${activeTab}`,
 *    `weekend.number.${key}`), so the prefix appears followed by `${`.
 *
 * Styles 2 and 3 are weaker than 1: they prove the page has a mount for the array or for
 * that id family, not that this particular id is the one rendered there. Every page that
 * relies on them is named in the test output so the weaker coverage stays visible.
 */
function mountStyle(src: string, id: string, kind: "panel" | "number"): "id" | "array" | "template" | null {
  if (src.includes(id)) return "id";
  const cut = id.lastIndexOf(".");
  if (cut > 0 && src.includes(id.slice(0, cut) + ".${")) return "template";
  // Only a panel can be mounted by pulling the array apart; a number needs its own id or
  // its own id family, or a pin on it would point at nothing.
  if (kind === "panel" && (/\bPANELS\[/.test(src) || src.includes("usePanelDeck") || src.includes("<PanelDeck")))
    return "array";
  return null;
}

describe("page inventory checklist", () => {
  it("passes validateInventory for every registered page", () => {
    for (const { page, inventory } of PAGES) {
      expect(validateInventory(inventory), `${page} inventory is invalid`).toEqual([]);
    }
  });

  it("registers every studio page that is not a known TABS-generated one", () => {
    const registered = new Set(PAGES.map((p) => p.page));
    const missing = SHELL_PAGES.filter((page) => !registered.has(page) && !UNREGISTERED.includes(page));
    expect(missing, `studio pages with no declared inventory: ${missing.join(", ")}`).toEqual([]);
    // The exception list is a promise about the code: each one must still be a shell page.
    for (const page of UNREGISTERED) expect(SHELL_PAGES).toContain(page);
  });

  it("uses ids that are unique across every page", () => {
    const ids = PAGES.flatMap(({ inventory }) => inventory.map((i) => i.id));
    const seen = new Set<string>();
    const dupes = ids.filter((id) => (seen.has(id) ? true : (seen.add(id), false)));
    expect(dupes, `ids declared on more than one page: ${dupes.join(", ")}`).toEqual([]);
  });

  it("declares each page under the id the page passes to useStudioLayers", () => {
    for (const { page, file } of PAGES) {
      expect(fs.existsSync(path.join(ROOT, file)), `${file} does not exist`).toBe(true);
      const src = read(file);
      expect(src, `${file} does not call useStudioLayers("${page}")`).toContain(`useStudioLayers("${page}")`);
      expect(src, `${file} passes no inventory to the shell`).toMatch(/inventory=\{/);
    }
  });

  it("puts every declared item in exactly one layer, and no layer is empty", () => {
    for (const { page, inventory } of PAGES) {
      const grouped = buildInventory(inventory);
      const regrouped = grouped.flatMap((g) => g.items);
      expect(regrouped, `${page} loses items when grouped`).toHaveLength(inventory.length);
      expect(grouped.length, `${page} has no layers`).toBeGreaterThan(0);
      for (const group of grouped) expect(group.items.length, `${page} has an empty layer`).toBeGreaterThan(0);
    }
  });

  it("gives every declared panel a rendered home on its page", () => {
    const failures: Record<string, string[]> = {};
    const weak: string[] = [];
    for (const { page, file, panels, inventory } of PAGES) {
      const src = read(file);
      const missing = panels.filter((p) => mountStyle(src, p.id, "panel") === null).map((p) => p.id);
      if (missing.length) failures[page] = missing;
      if (panels.length && panels.every((p) => mountStyle(src, p.id, "panel") !== "id")) weak.push(page);
      expect(inventory.length, `${page} declares nothing`).toBeGreaterThan(0);
    }
    expect(
      failures,
      `panels with no mounted section changed. If a page below is fixed, delete its entry from KNOWN_MISSING_PANELS.`,
    ).toEqual(KNOWN_MISSING_PANELS);
    // Not a failure: printed so the weaker array/template coverage stays visible.
    if (weak.length) console.log(`[inventory] panels mounted by array or template, not by id: ${weak.join(", ")}`);
  });

  it("gives every declared number a value function on its page", () => {
    const failures: Record<string, string[]> = {};
    for (const { page, file, numbers } of PAGES) {
      const src = read(file);
      const missing = numbers.filter((n) => mountStyle(src, n.id, "number") === null).map((n) => n.id);
      if (missing.length) failures[page] = missing;
    }
    expect(
      failures,
      `numbers with no value on the page changed. If a page below is fixed, delete its entry from KNOWN_MISSING_NUMBERS.`,
    ).toEqual(KNOWN_MISSING_NUMBERS);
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

  it("keeps the five original page constants reachable from the registry", () => {
    expect(STUDIO_INVENTORIES.apexsim).toBe(APEXSIM_INVENTORY);
    expect(STUDIO_INVENTORIES.kinematics).toBe(KINEMATICS_INVENTORY);
    expect(STUDIO_INVENTORIES["lap-sim"]).toBe(LAPSIM_INVENTORY);
    expect(STUDIO_INVENTORIES.evaluation).toBe(EVALUATION_INVENTORY);
    expect(STUDIO_INVENTORIES.correlation).toBe(CORRELATION_INVENTORY);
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

  it("hides panels with a class on every page that declares one", () => {
    const failures: string[] = [];
    for (const { page, file, panels } of PAGES) {
      if (!panels.length) continue;
      const src = read(file);
      // Either the page applies the visibility itself, or it renders through PanelDeck,
      // which applies panelClassName to every panel it is given.
      const hidesByClass =
        src.includes("panelClassName(") || src.includes("panelVisibility(") || src.includes("isShown(");
      const usesDeck = src.includes("usePanelDeck") || src.includes("<PanelDeck");
      if (!hidesByClass && !usesDeck) failures.push(page);
      expect(src, `${file} should not unmount panels with a tab condition`).not.toMatch(
        /\{activeTab === "[a-z]+" && \(/,
      );
    }
    expect(
      failures,
      `pages that never hide a declared panel changed. If a page below is fixed, delete it from KNOWN_UNHIDDEN_PAGES.`,
    ).toEqual(KNOWN_UNHIDDEN_PAGES);
  });
});
