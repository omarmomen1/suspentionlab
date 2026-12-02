import type { StudioItem } from "../../components/studio/viewMode";

/**
 * Digital Twin (app/digital-twin/page.tsx): every number, panel, control and detail the
 * page has, so the "Everything on this page" drawer lists all of it and nothing is hidden.
 */
const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({
  id,
  label,
  kind,
  layer,
});

export const DIGITAL_TWIN_NUMBERS: StudioItem[] = [
  item("digital-twin.number.model_confidence", "Model confidence", "number", 1),
  item("digital-twin.number.calibration_revision", "Calibration revision", "number", 1),
  item("digital-twin.number.operating_envelope", "Operating envelope", "number", 1),
  item("digital-twin.number.divergence", "Model divergence", "number", 1),
];

export const DIGITAL_TWIN_PANELS: StudioItem[] = [
  item("digital-twin.panel.operational", "Operational Belief & Health", "panel", 2),
  item("digital-twin.panel.sync", "Synchronized Inspection", "panel", 2),
  item("digital-twin.panel.analysis", "Session Analysis", "panel", 2),
  item("digital-twin.panel.live", "Live Monitor", "panel", 2),
];

export const DIGITAL_TWIN_DETAILS: StudioItem[] = [
  item("digital-twin.action.close_loop", "Execute closed track loop", "action", 3),
  item("digital-twin.action.refresh_state", "Refresh operational state", "action", 3),
  item("digital-twin.control.upload_csv", "Telemetry CSV upload", "control", 3),
  item("digital-twin.control.sample_datasets", "Load sample telemetry sessions", "control", 3),
  item("digital-twin.action.analyse", "Analyse session", "action", 3),
  item("digital-twin.detail.belief_table", "Belief state table (measured, estimated, simulated, residual)", "detail", 3),
  item("digital-twin.detail.divergence_alert", "Divergence alert and correlation link", "detail", 3),
  item("digital-twin.detail.health_tiles", "Model health tiles and parameter lineage", "detail", 3),
  item("digital-twin.detail.workflow", "Five-stage telemetry to calibration workflow", "detail", 3),
  item("digital-twin.detail.dyno_report", "Dyno Day in a Box report", "detail", 3),
  item("digital-twin.detail.channel_map", "Channel map and session summary", "detail", 3),
  item("digital-twin.detail.gg_bowl", "G-G friction bowl", "detail", 3),
  item("digital-twin.control.stream_start_stop", "Start and stop the live stream", "control", 3),
  item("digital-twin.control.sample_replay", "Sample telemetry replay", "control", 3),
  item("digital-twin.detail.stream_metrics", "Stream rate, loss and latency", "detail", 3),
];

export const DIGITAL_TWIN_INVENTORY: StudioItem[] = [
  ...DIGITAL_TWIN_NUMBERS,
  ...DIGITAL_TWIN_PANELS,
  ...DIGITAL_TWIN_DETAILS,
];
