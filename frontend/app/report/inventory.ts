import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** report (app/report/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const REPORT_PANELS: StudioItem[] = [
  item("report.panel.executive", "1. Executive decision", "panel", 2),
  item("report.panel.lap", "2. Lap and G-G", "panel", 2),
  item("report.panel.kinematics", "3. Kinematics", "panel", 2),
  item("report.panel.nvh", "4. Ride and NVH", "panel", 2),
  item("report.panel.twin", "5. Digital twin lineage", "panel", 2),
];

export const REPORT_INVENTORY: StudioItem[] = [
  item("report.number.lap", "Simulated lap delta", "number", 1),
  item("report.number.grip", "Front turn-in grip", "number", 1),
  item("report.number.stability", "Rear platform stability", "number", 1),
  item("report.number.correlation", "Telemetry correlation", "number", 1),
  item("report.number.nvh", "Ride comfort numbers", "number", 2),
  item("report.control.run", "Select simulation run", "control", 1),
  item("report.control.baseline", "Compare against baseline run", "control", 1),
  item("report.action.sign", "Sign and approve", "action", 1),
  item("report.action.reject", "Reject", "action", 1),
  item("report.action.pdf", "Export PDF", "action", 1),
  item("report.action.share", "Share token", "action", 1),
  ...REPORT_PANELS,
];
