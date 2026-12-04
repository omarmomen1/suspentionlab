/**
 * The page id -> declared inventory map, for every studio page that declares one.
 *
 * Kept out of `inventories.ts` on purpose: the per-page constants there are imported by the
 * pages themselves, and a page must not pull the other thirty inventories into its bundle.
 * Only the inventory checklist reads this file.
 *
 * The key is the id the page hands to `useStudioLayers`, which is the page's directory name.
 *
 * Not registered yet, and why: `handling`, `quarter-car` and `full-car` build their panel
 * inventory from a `TABS` array that lives inside the page file itself, so their inventory
 * cannot be imported without moving that array out of the page. They declare panels only,
 * no numbers, controls or actions. Registering them is a page change, not a registry change.
 */

import type { StudioItem } from "./viewMode";
import {
  APEXSIM_INVENTORY,
  KINEMATICS_INVENTORY,
  LAPSIM_INVENTORY,
  CORRELATION_INVENTORY,
  EVALUATION_INVENTORY,
} from "./inventories";
import {
  NVH_INVENTORY,
  TIRE_LOAD_INVENTORY,
  AERO_INVENTORY,
  SENSITIVITY_INVENTORY,
  YAW_INVENTORY,
  HALF_CAR_INVENTORY,
  DURABILITY_INVENTORY,
  SETUP_SENS_INVENTORY,
  SETUP_ENG_INVENTORY,
} from "./inventories-setup-analysis";
import { AI_ENGINEER_INVENTORY } from "../../app/ai-engineer/inventory";
import { CAE_INVENTORY } from "../../app/cae/inventory";
import { COMPARE_INVENTORY } from "../../app/compare/inventory";
import { DIGITAL_TWIN_INVENTORY } from "../../app/digital-twin/inventory";
import { EXPERIMENT_INVENTORY } from "../../app/experiment/inventory";
import { INVESTIGATE_INVENTORY } from "../../app/investigate/inventory";
import { OPTIMIZE_INVENTORY } from "../../app/optimize/inventory";
import { SETTINGS_INVENTORY } from "../../app/settings/inventory";
import { ACTIVE_INVENTORY } from "../../app/active/inventory";
import { AUDIT_INVENTORY } from "../../app/audit/inventory";
import { GARAGE_INVENTORY } from "../../app/garage/inventory";
import { PRERACE_INVENTORY } from "../../app/prerace/inventory";
import { REPORT_INVENTORY } from "../../app/report/inventory";
import { RUNS_INVENTORY } from "../../app/runs/inventory";
import { STINT_INVENTORY } from "../../app/stint/inventory";
import { TELEMETRY_INVENTORY } from "../../app/telemetry/inventory";
import { TIMELINE_INVENTORY } from "../../app/timeline/inventory";
import { VNV_INVENTORY } from "../../app/vnv/inventory";
import { WEEKEND_INVENTORY } from "../../app/weekend/inventory";
import { lap14Inventory } from "../../app/14dof/inventory";

export const STUDIO_INVENTORIES: Record<string, StudioItem[]> = {
  // The page mounts lap14Inventory(true); LAP14_HAS_EXPORT is true at app/14dof/page.tsx:71.
  "14dof": lap14Inventory(true),
  active: ACTIVE_INVENTORY,
  aero: AERO_INVENTORY,
  "ai-engineer": AI_ENGINEER_INVENTORY,
  apexsim: APEXSIM_INVENTORY,
  audit: AUDIT_INVENTORY,
  cae: CAE_INVENTORY,
  compare: COMPARE_INVENTORY,
  correlation: CORRELATION_INVENTORY,
  "digital-twin": DIGITAL_TWIN_INVENTORY,
  durability: DURABILITY_INVENTORY,
  evaluation: EVALUATION_INVENTORY,
  experiment: EXPERIMENT_INVENTORY,
  garage: GARAGE_INVENTORY,
  "half-car": HALF_CAR_INVENTORY,
  investigate: INVESTIGATE_INVENTORY,
  kinematics: KINEMATICS_INVENTORY,
  "lap-sim": LAPSIM_INVENTORY,
  nvh: NVH_INVENTORY,
  optimize: OPTIMIZE_INVENTORY,
  prerace: PRERACE_INVENTORY,
  report: REPORT_INVENTORY,
  runs: RUNS_INVENTORY,
  sensitivity: SENSITIVITY_INVENTORY,
  settings: SETTINGS_INVENTORY,
  "setup-engineering": SETUP_ENG_INVENTORY,
  "setup-sensitivity": SETUP_SENS_INVENTORY,
  stint: STINT_INVENTORY,
  telemetry: TELEMETRY_INVENTORY,
  timeline: TIMELINE_INVENTORY,
  "tire-load": TIRE_LOAD_INVENTORY,
  vnv: VNV_INVENTORY,
  weekend: WEEKEND_INVENTORY,
  "yaw-dynamics": YAW_INVENTORY,
};
