/**
 * lib/report/legacy.ts
 *
 * The export document for the screens that hand PDFExport a bag of props
 * instead of a run model: the quarter-car, full-car and half-car studios, the
 * stored-run report pages and the dyno report.
 *
 * Those screens can only supply what they hold, so this builder prints exactly
 * that and names what is missing. It carries no template sections, no default
 * vehicle and no chart the caller did not provide.
 */

import {
  ReportChart,
  ReportDocument,
  ReportField,
  ReportSection,
  ReportTable,
  absent,
  chart,
  field,
  num,
  str,
  uniqueLines,
} from "./model";
import { generatedDocId } from "../reportHonesty";

export interface LegacyReportInput {
  title: string;
  docId?: string;
  vehicleRef?: string;
  setupRef?: string;
  trackRef?: string;
  tireRef?: string;
  telemetryRef?: string;
  solverVersion?: string;
  physicsVersion?: string;
  softwareBuild?: string;
  inputHash?: string;
  resultHash?: string;
  artifactHash?: string;
  validationStatus?: string;
  correlationPct?: number;
  comfortCategory?: string;
  metrics?: Record<string, unknown>;
  /** Chart series the caller already holds for this run, in the units the pages plot. */
  plotData?: {
    time?: number[];
    z_s?: number[];
    z_u?: number[];
    kinematics?: { heave_travel_mm?: number[]; camber_deg?: number[]; toe_deg?: number[] };
    aerodynamics?: { speed_kmh?: number[]; downforce_n?: number[]; drag_n?: number[] };
    gg_envelope?: {
      boundary_lat_g?: number[];
      boundary_long_g?: number[];
      sim_lat_g?: number[];
      sim_long_g?: number[];
    };
  };
  paramChanges?: Array<{ parameter: string; baseline: string; simulated: string; delta: string }>;
  approval?: {
    status?: string;
    name?: string;
    role?: string;
    timestamp?: string;
    comment?: string;
    signature?: string;
  };
  pinnedRows?: Array<{ parameter: string; value: string; unit: string; source: string }>;
  now?: Date;
}

const EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";

function hashOrAbsent(label: string, value?: string): ReportField {
  const s = str(value);
  if (!s || s === "—" || s === EMPTY_SHA256) {
    return absent(label, "This export was not given a hash for it, so none is printed.");
  }
  return field(label, s);
}

/**
 * Charts the caller supplied for its own run. Each one is drawn only when its
 * arrays are present, so a chart never appears without data behind it.
 */
function legacyCharts(plot?: LegacyReportInput["plotData"]): ReportChart[] {
  if (!plot) return [];
  const out: Array<ReportChart | null> = [];

  if (Array.isArray(plot.time) && Array.isArray(plot.z_s)) {
    out.push(
      chart({
        title: "Body and wheel displacement vs time",
        xLabel: "Time (s)",
        yLabel: "Displacement (mm)",
        series: [
          { name: "Body z_s", x: plot.time, y: plot.z_s.map((v) => (num(v) ?? NaN) * 1000) },
          {
            name: "Wheel z_u",
            x: plot.time,
            y: (plot.z_u ?? []).map((v) => (num(v) ?? NaN) * 1000),
            style: "dash",
          },
        ],
      })
    );
  }

  const kin = plot.kinematics;
  if (kin && Array.isArray(kin.heave_travel_mm) && Array.isArray(kin.camber_deg)) {
    out.push(
      chart({
        title: "Camber and toe vs wheel travel",
        xLabel: "Heave travel (mm)",
        yLabel: "Angle (deg)",
        series: [
          { name: "Camber", x: kin.heave_travel_mm, y: kin.camber_deg },
          {
            name: "Toe",
            x: kin.heave_travel_mm,
            y: (kin.toe_deg ?? []).map((v) => (num(v) ?? NaN) * 10),
            style: "dash",
          },
        ],
        note: "Toe is drawn at 10x so both curves fit one axis; the numbers behind it are unchanged.",
      })
    );
  }

  const aero = plot.aerodynamics;
  if (aero && Array.isArray(aero.speed_kmh) && Array.isArray(aero.downforce_n)) {
    out.push(
      chart({
        title: "Downforce and drag vs speed",
        xLabel: "Speed (km/h)",
        yLabel: "Force (N)",
        series: [
          { name: "Downforce", x: aero.speed_kmh, y: aero.downforce_n },
          { name: "Drag", x: aero.speed_kmh, y: (aero.drag_n ?? []).map((v) => num(v) ?? NaN), style: "ink" },
        ],
      })
    );
  }

  const gg = plot.gg_envelope;
  if (gg && Array.isArray(gg.boundary_lat_g) && Array.isArray(gg.boundary_long_g)) {
    out.push(
      chart({
        title: "G-G envelope and operating points",
        xLabel: "Lateral acceleration (g)",
        yLabel: "Longitudinal acceleration (g)",
        series: [
          { name: "Friction boundary", x: gg.boundary_lat_g, y: gg.boundary_long_g },
          {
            name: "Operating points",
            x: (gg.sim_lat_g ?? []).map((v) => num(v) ?? NaN),
            y: (gg.sim_long_g ?? []).map((v) => num(v) ?? NaN),
            style: "points",
          },
        ],
        zeroLine: true,
      })
    );
  }

  return out.filter((c): c is ReportChart => c !== null);
}

export function legacyReport(input: LegacyReportInput): ReportDocument {
  const now = input.now ?? new Date();
  const provenance: ReportField[] = [
    str(input.vehicleRef) ? field("Vehicle", str(input.vehicleRef)!) : absent("Vehicle", "No vehicle was selected for this export."),
    str(input.setupRef) ? field("Setup", str(input.setupRef)!) : absent("Setup", "No setup revision was recorded for this export."),
    str(input.tireRef) ? field("Tire model", str(input.tireRef)!) : absent("Tire model", "No tyre model or spec was recorded for this export."),
    str(input.trackRef) ? field("Track / event", str(input.trackRef)!) : absent("Track / event", "No track or event was recorded for this export."),
    str(input.telemetryRef) ? field("Telemetry reference", str(input.telemetryRef)!) : absent("Telemetry reference", "No telemetry was attached to this export."),
    str(input.solverVersion) ? field("Solver", str(input.solverVersion)!) : absent("Solver", "The run did not report a solver version."),
    str(input.physicsVersion) ? field("Physics core", str(input.physicsVersion)!) : absent("Physics core", "The run did not report a physics core version."),
    str(input.validationStatus)
      ? field("Validation status", str(input.validationStatus)!)
      : absent("Validation status", "No validation status was recorded for this export."),
  ];

  const sections: ReportSection[] = [];

  const plotCharts = legacyCharts(input.plotData);
  if (plotCharts.length > 0) {
    sections.push({ title: `Charts this export was given`, charts: plotCharts });
  }

  const metricEntries = Object.entries(input.metrics ?? {}).filter(
    ([, v]) => v !== undefined && v !== null && String(v).trim() !== ""
  );
  if (metricEntries.length > 0) {
    const table: ReportTable = {
      columns: ["Metric", "Value"],
      rows: metricEntries.map(([k, v]) => [k, String(v)]),
    };
    sections.push({ title: "Simulated metrics", table });
  }

  if (input.paramChanges && input.paramChanges.length > 0) {
    sections.push({
      title: `Parameter changes`,
      table: {
        columns: ["Parameter", "Baseline", "Simulated", "Delta"],
        rows: input.paramChanges.map((p) => [p.parameter, p.baseline, p.simulated, p.delta]),
      },
    });
  }

  const approval = input.approval;
  const signed = Boolean(str(approval?.signature)) && (approval?.status ?? "").toUpperCase() === "APPROVED";
  sections.push({
    title: `Sign-off`,
    fields: signed
      ? [
          field("Decision", "APPROVED"),
          field("Approver", `${str(approval?.name) ?? "name not recorded"} (${str(approval?.role) ?? "role not recorded"})`),
          field("Signed at", str(approval?.timestamp) ?? "time not recorded"),
          field("Signature", str(approval?.signature)!),
        ]
      : [
          absent("Decision", "No sign-off is on record for this run."),
          absent("Signature", "The artifact is unsigned."),
        ],
  });

  if (input.pinnedRows && input.pinnedRows.length > 0) {
    sections.push({
      title: `Pinned ledger rows`,
      table: {
        columns: ["Parameter", "Value", "Unit", "Source"],
        rows: input.pinnedRows.map((r) => [r.parameter, r.value, r.unit, r.source]),
      },
    });
  }

  const hashes = [input.inputHash, input.resultHash, input.artifactHash].filter(
    (h) => str(h) && h !== "—" && h !== EMPTY_SHA256
  );
  if (hashes.length > 0) {
    sections.push({
      title: `Audit hashes`,
      fields: [
        hashOrAbsent("Input SHA-256", input.inputHash),
        hashOrAbsent("Result SHA-256", input.resultHash),
        hashOrAbsent("Artifact SHA-256", input.artifactHash),
      ],
    });
  }

  const caveats = uniqueLines([
    str(input.comfortCategory) && (input.comfortCategory as string).toUpperCase() === "UNEVALUATED"
      ? "Comfort is UNEVALUATED: this export carries no ISO 2631 weighting for the run."
      : null,
    typeof input.correlationPct === "number"
      ? `Telemetry correlation: ${input.correlationPct.toFixed(2)}% (${str(input.validationStatus) ?? "status not recorded"}).`
      : null,
    str(input.softwareBuild) ? `Software build: ${str(input.softwareBuild)}.` : null,
  ]);

  // A caller may pass "NOT SET" for a document id it does not have. A document
  // id is generated for every export, so that placeholder never reaches paper.
  const rawId = str(input.docId);
  const docId = rawId && !/^(not set|undefined|null|n\/a|—)$/i.test(rawId) ? rawId : generatedDocId(now);

  return {
    title: str(input.title) ?? "Engineering report",
    subject: str(input.vehicleRef) ?? "No vehicle selected for this export",
    docId,
    generatedAt: now.toISOString(),
    hasRun: metricEntries.length > 0,
    emptyReason:
      metricEntries.length > 0
        ? undefined
        : "This export carries no simulation output: the screen had no completed run when the button was pressed.",
    provenance,
    sections,
    caveats,
    badge: signed ? "SIGNED PROVENANCE" : "SIMULATION PROVENANCE (UNVALIDATED)",
  };
}
