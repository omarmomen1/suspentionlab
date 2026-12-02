import { describe, it, expect } from "vitest";
import {
  buildInventory,
  cockpitNumberIds,
  hiddenPanelIds,
  loadPinned,
  loadViewMode,
  parsePinned,
  parseViewMode,
  savePinned,
  saveViewMode,
  togglePin,
  validateInventory,
  visiblePanelIds,
  StudioItem,
} from "../components/studio/viewMode";

function memoryStore() {
  const map = new Map<string, string>();
  return {
    getItem: (k: string) => (map.has(k) ? (map.get(k) as string) : null),
    setItem: (k: string, v: string) => void map.set(k, v),
    _map: map,
  };
}

const numbers: StudioItem[] = [
  { id: "n_lap", label: "Lap time", kind: "number", layer: 1 },
  { id: "n_vmax", label: "Max speed", kind: "number", layer: 1 },
  { id: "n_vmin", label: "Min speed", kind: "number", layer: 1 },
  { id: "n_energy", label: "Energy", kind: "number", layer: 1 },
  { id: "n_sector1", label: "Sector 1", kind: "number", layer: 3 },
];
const panels: StudioItem[] = [
  { id: "p_trace", label: "Speed trace", kind: "panel", layer: 2 },
  { id: "p_ggv", label: "GGV envelope", kind: "panel", layer: 2 },
  { id: "p_delta", label: "Lap delta", kind: "panel", layer: 2 },
];

describe("studio view mode", () => {
  it("defaults to compact and rejects anything else", () => {
    expect(parseViewMode(null)).toBe("compact");
    expect(parseViewMode("")).toBe("compact");
    expect(parseViewMode("wide")).toBe("compact");
    expect(parseViewMode("full")).toBe("full");
  });

  it("round-trips through storage and survives a broken store", () => {
    const store = memoryStore();
    expect(loadViewMode(store)).toBe("compact");
    saveViewMode(store, "full");
    expect(loadViewMode(store)).toBe("full");
    expect(loadViewMode(null)).toBe("compact");
    const broken = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
    };
    expect(loadViewMode(broken)).toBe("compact");
    expect(() => saveViewMode(broken, "full")).not.toThrow();
  });
});

describe("pinning", () => {
  it("toggles without losing order", () => {
    expect(togglePin([], "a")).toEqual(["a"]);
    expect(togglePin(["a"], "b")).toEqual(["a", "b"]);
    expect(togglePin(["a", "b"], "a")).toEqual(["b"]);
  });

  it("persists per page and ignores junk", () => {
    const store = memoryStore();
    savePinned(store, "lap-sim", ["p_trace"]);
    expect(loadPinned(store, "lap-sim")).toEqual(["p_trace"]);
    expect(loadPinned(store, "kinematics")).toEqual([]);
    expect(parsePinned("not json")).toEqual([]);
    expect(parsePinned('{"a":1}')).toEqual([]);
    expect(parsePinned('["a",2,null]')).toEqual(["a"]);
  });
});

describe("what is on screen", () => {
  it("compact shows the first panel when nothing is pinned, so the page is never blank", () => {
    expect(visiblePanelIds("compact", panels, [])).toEqual(["p_trace"]);
  });

  it("compact shows pinned panels only", () => {
    expect(visiblePanelIds("compact", panels, ["p_ggv"])).toEqual(["p_ggv"]);
  });

  it("full data shows every panel", () => {
    expect(visiblePanelIds("full", panels, ["p_ggv"])).toEqual(["p_trace", "p_ggv", "p_delta"]);
  });

  it("names every panel that is not on screen, so nothing looks deleted", () => {
    expect(hiddenPanelIds("compact", panels, [])).toEqual(["p_ggv", "p_delta"]);
    expect(hiddenPanelIds("full", panels, [])).toEqual([]);
  });

  it("puts pinned numbers in the cockpit ahead of the default four", () => {
    expect(cockpitNumberIds(numbers, [])).toEqual(["n_lap", "n_vmax", "n_vmin", "n_energy"]);
    expect(cockpitNumberIds(numbers, ["n_sector1"])).toEqual(["n_sector1", "n_lap", "n_vmax", "n_vmin", "n_energy"]);
  });
});

describe("inventory drawer", () => {
  const all = [...numbers, ...panels];

  it("groups every item into the layer it lives in", () => {
    const groups = buildInventory(all);
    expect(groups.map((g) => g.layer)).toEqual([1, 2, 3]);
    expect(groups[0].items).toHaveLength(4);
    expect(groups[1].items).toHaveLength(3);
    expect(groups[2].items).toHaveLength(1);
    expect(groups.reduce((n, g) => n + g.items.length, 0)).toBe(all.length);
  });

  it("flags duplicate ids and empty labels, which is what the checklist catches", () => {
    expect(validateInventory(all)).toEqual([]);
    const bad: StudioItem[] = [
      { id: "x", label: "One", kind: "panel", layer: 2 },
      { id: "x", label: "", kind: "panel", layer: 2 },
    ];
    expect(validateInventory(bad)).toEqual(["duplicate id: x", "empty label for x"]);
  });
});
