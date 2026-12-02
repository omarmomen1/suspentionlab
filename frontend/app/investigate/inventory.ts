import type { StudioItem } from "../../components/studio/viewMode";

/**
 * Every number, panel, control and detail on /investigate, by the layer it lives in.
 * Declared here (not in the shared inventories file) because the lane that owns this page
 * does not edit shared studio components.
 */
const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({
  id,
  label,
  kind,
  layer,
});

export const INVESTIGATE_NUMBERS: StudioItem[] = [
  item("investigate.number.zeta", "Sprung damping ratio", "number", 1),
  item("investigate.number.heave_freq", "Heave natural frequency", "number", 1),
  item("investigate.number.peak_travel", "Peak suspension travel", "number", 1),
  item("investigate.number.evidence_channels", "Linked evidence channels", "number", 1),
  item("investigate.number.rms_accel", "Body RMS acceleration", "number", 3),
];

export const INVESTIGATE_PANELS: StudioItem[] = [
  item("investigate.panel.what", "What is happening", "panel", 2),
  item("investigate.panel.why", "Why", "panel", 2),
  item("investigate.panel.evidence", "Evidence", "panel", 2),
  item("investigate.panel.test", "What to test", "panel", 2),
];

export const INVESTIGATE_DETAILS: StudioItem[] = [
  item("investigate.action.run", "Run experiment", "action", 1),
  item("investigate.action.reset", "Reset candidate to baseline", "action", 3),
  item("investigate.control.rear_damping", "Rear low-speed damping", "control", 3),
  item("investigate.control.rear_spring", "Rear spring stiffness", "control", 3),
  item("investigate.control.front_ride_height", "Front static ride height", "control", 3),
  item("investigate.control.stage_nav", "Previous and next stage", "control", 3),
  item("investigate.control.create_twin", "Create digital twin", "control", 3),
  item("investigate.control.generate_proposal", "Generate setup proposal", "control", 3),
  item("investigate.control.approval", "Proposal approval and sign-off", "control", 3),
  item("investigate.detail.workspace_context", "Vehicle, setup, track and session", "detail", 3),
  item("investigate.detail.question", "Question text, source and author", "detail", 3),
  item("investigate.detail.operating_bands", "Operating conditions and subsystem", "detail", 3),
  item("investigate.detail.mechanism", "Physical mechanism", "detail", 3),
  item("investigate.detail.correlation", "Channel correlation table", "detail", 3),
  item("investigate.detail.envelope", "Travel envelope check", "detail", 3),
  item("investigate.detail.next_step", "Next step link", "detail", 3),
];

export const INVESTIGATE_INVENTORY: StudioItem[] = [
  ...INVESTIGATE_NUMBERS,
  ...INVESTIGATE_PANELS,
  ...INVESTIGATE_DETAILS,
];
