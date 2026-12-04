import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** vnv (app/vnv/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const VNV_PANELS: StudioItem[] = [
  item("vnv.panel.log", "Benchmark case log", "panel", 2),
  item("vnv.panel.models", "Cases by model", "panel", 2),
];

export const VNV_INVENTORY: StudioItem[] = [
  item("vnv.number.total", "Total test cases", "number", 1),
  item("vnv.number.passed", "Passing cases", "number", 1),
  item("vnv.number.failed", "Failed cases", "number", 1),
  item("vnv.number.compliance", "Suite compliance", "number", 1),
  item("vnv.control.model", "Physics model filter", "control", 1),
  item("vnv.action.run", "Run V&V Suite", "action", 1),
  item("vnv.action.report", "Evidence Report", "action", 1),
  item("vnv.action.download", "Download Markdown (.md)", "action", 2),
  item("vnv.detail.empirical", "Empirical validation statement", "detail", 1),
  ...VNV_PANELS,
  item("vnv.detail.case", "Per-case explanation and provenance", "detail", 3),
];
