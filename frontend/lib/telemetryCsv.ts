import { DERIVED_RH_FL, DERIVED_VERT_G } from "./correlationDerivedChannels";

export const CHANNEL_META: Record<string, { name: string; unit: string }> = {
  time: { name: "Time", unit: "s" },
  distance: { name: "Distance", unit: "m" },
  speed: { name: "Speed", unit: "m/s" },
  lat_g: { name: "Lateral Acceleration", unit: "G" },
  long_g: { name: "Longitudinal Acceleration", unit: "G" },
  vert_g: { name: "Vertical Acceleration", unit: "G" },
  damper_fl: { name: "Damper FL Displacement", unit: "mm" },
  damper_fr: { name: "Damper FR Displacement", unit: "mm" },
  damper_rl: { name: "Damper RL Displacement", unit: "mm" },
  damper_rr: { name: "Damper RR Displacement", unit: "mm" },
  rh_fl: { name: "Ride Height FL", unit: "mm" },
  steer: { name: "Steering Angle", unit: "deg" },
  brake: { name: "Brake Pressure Front", unit: "bar" },
  throttle: { name: "Throttle Position", unit: "%" },
  engine_rpm: { name: "Engine RPM", unit: "rpm" },
};

/** Unit tokens a header may carry, longest first so 'km_h' wins over 'h'. */
const UNIT_TOKENS = ["km_h", "kmh", "kph", "mph", "m_s", "mps", "ms2", "m_s2", "kpa", "psi", "bar", "mm", "deg", "rad", "rpm", "pct", "percent", "g", "m"];

/** How a stated unit converts into the unit the API expects for that channel. */
const UNIT_SCALES: Record<string, Record<string, number>> = {
  speed: { "km/h": 1 / 3.6, kmh: 1 / 3.6, kph: 1 / 3.6, mph: 0.44704, "m/s": 1, mps: 1 },
  distance: { m: 1, km: 1000 },
  damper_fl: { mm: 1, m: 1000 },
  damper_fr: { mm: 1, m: 1000 },
  damper_rl: { mm: 1, m: 1000 },
  damper_rr: { mm: 1, m: 1000 },
  rh_fl: { mm: 1, m: 1000 },
  lat_g: { g: 1, "m/s2": 1 / 9.80665, "m/s^2": 1 / 9.80665 },
  long_g: { g: 1, "m/s2": 1 / 9.80665, "m/s^2": 1 / 9.80665 },
  vert_g: { g: 1, "m/s2": 1 / 9.80665, "m/s^2": 1 / 9.80665 },
  steer: { deg: 1, rad: 57.29577951308232 },
  brake: { bar: 1, kpa: 0.01, psi: 0.0689476 },
  throttle: { "%": 1, pct: 1, percent: 1 },
  engine_rpm: { rpm: 1 },
};

const CANONICAL_ALIASES: Record<string, string> = {};
function alias(key: string, names: string[]) {
  for (const n of names) CANONICAL_ALIASES[n] = key;
}
alias("time", ["t", "timestamp", "time_s", "sec", "seconds", "elapsed_time", "time"]);
alias("distance", ["dist", "distance_m", "lap_dist", "distance"]);
alias("speed", ["gps_speed", "v", "vehicle_speed", "speed_kmh", "v_kph", "ground_speed", "car_speed", "speed"]);
alias("lat_g", ["g_lat", "latacc", "lat_acc", "lataccel", "lat_accel", "ay", "lateral_acc", "lat_g", "g_force_lat"]);
alias("long_g", ["g_lon", "inlineacc", "lonacc", "lon_g", "lonaccel", "longaccel", "ax", "long_acc", "long_g", "g_force_long"]);
alias("vert_g", ["g_vert", "vertacc", "az", "vert_g", "vertaccel", "vert_acc", "heave_accel", "g_force_vert"]);
alias("damper_fl", ["susptravel_fl", "susp_fl", "damper_fl", "damper_disp_fl"]);
alias("damper_fr", ["susptravel_fr", "susp_fr", "damper_fr", "damper_disp_fr"]);
alias("damper_rl", ["susptravel_rl", "susp_rl", "damper_rl", "damper_disp_rl"]);
alias("damper_rr", ["susptravel_rr", "susp_rr", "damper_rr", "damper_disp_rr"]);
alias("steer", ["steerangle", "steer_deg", "steering", "steer", "steering_angle"]);
alias("brake", ["brakepress_f", "brake_front", "brake_press", "brake"]);
alias("throttle", ["throttlepos", "throttle_pos", "tps", "throttle"]);
alias("engine_rpm", ["enginerpm", "rpm", "engine_rpm"]);

export interface ParsedHeader {
  /** Canonical channel the API understands, or null when the header names nothing we know. */
  key: string | null;
  /** The unit the header stated, if any. */
  unit: string | null;
  /** Factor that converts the column's numbers into the channel's canonical unit. */
  scale: number;
  raw: string;
}

function normalizeToken(raw: string): string {
  return raw.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
}

/**
 * Read a CSV header the way an export writes it: a name, often with its unit.
 * 'Speed (km/h)' and 'Speed [km/h]' are the same channel as 'Speed', and the unit
 * decides the conversion. A header we cannot place returns key null so the caller
 * rejects it out loud instead of inventing a channel the API will ignore.
 */
export function parseHeaderName(rawHeader: string): ParsedHeader {
  const raw = rawHeader.trim();
  let base = raw;
  let unit: string | null = null;

  const bracket = raw.match(/[\[(]\s*([^\])]+?)\s*[\])]\s*$/);
  if (bracket && bracket.index !== undefined) {
    base = raw.slice(0, bracket.index).trim();
    unit = bracket[1].trim();
  }

  let norm = normalizeToken(base);
  if (!CANONICAL_ALIASES[norm] && !unit) {
    for (const token of UNIT_TOKENS) {
      const suffix = "_" + token;
      if (norm.endsWith(suffix) && norm.length > suffix.length) {
        const candidate = norm.slice(0, -suffix.length);
        if (CANONICAL_ALIASES[candidate]) {
          norm = candidate;
          unit = token.replace(/_/g, "/");
          break;
        }
      }
    }
  }

  const key = CANONICAL_ALIASES[norm] ?? null;
  let scale = 1;
  if (key && unit) {
    const table = UNIT_SCALES[key];
    const token = unit.trim().toLowerCase().replace(/\s+/g, "");
    if (table && table[token] !== undefined) scale = table[token];
  }
  return { key, unit, scale, raw };
}

/** Canonical channel name for a raw header, or null when it names nothing we know. */
function mapHeaderKey(rawHeader: string): string | null {
  return parseHeaderName(rawHeader).key;
}

const RECOGNIZED_TELEMETRY_CHANNELS = new Set(Object.keys(CHANNEL_META));

export interface ParsedCsvTelemetry {
  rawColumns: string[];
  mappedKeys: string[];
  rejectedColumns: string[];
  sampleCount: number;
  sampleRateHz: number;
  durationSec: number;
  channels: Record<string, number[]>;
  healthRows: Array<{
    key: string;
    name: string;
    unit: string;
    state: "VALID" | "WARNING" | "INVALID" | "MISSING";
    rate: number;
    coverage: number;
    min: number;
    max: number;
    mean: number;
    std: number;
    missing_pct: number;
    synthetic?: boolean;
  }>;
  synthesizedChannels?: string[];
  derivedChannels: Record<string, string>;
  maxG: number;
  latG: number;
  longG: number;
}

export function parseTelemetryCsv(csvText: string): ParsedCsvTelemetry {
  // Strip UTF-8 BOM if present
  const cleanCsvText = csvText.replace(/^\uFEFF/, "");
  const lines = cleanCsvText.split(/\r?\n/).filter((l) => l.trim().length > 0 && !l.trim().startsWith("#"));
  if (lines.length < 2) {
    throw new Error("Telemetry CSV must contain a header line and at least one data row.");
  }

  // Detect delimiter (comma, semicolon, tab)
  const firstLine = lines[0];
  const delim = firstLine.includes("\t") ? "\t" : (firstLine.includes(";") && !firstLine.includes(",") ? ";" : ",");

  const rawColumns = firstLine
    .split(delim)
    .map((c) => c.trim().replace(/^["']|["']$/g, ""))
    .filter(Boolean);
  if (rawColumns.length < 2) {
    throw new Error("Telemetry CSV schema rejected: expected at least a time column and one telemetry channel.");
  }
  const parsedHeaders = rawColumns.map(parseHeaderName);
  const mappedKeys = parsedHeaders.map((h) => h.key);
  const derivedChannels: Record<string, string> = {};
  const recognizedNonTime = mappedKeys.filter((k) => k !== null && k !== "time" && RECOGNIZED_TELEMETRY_CHANNELS.has(k));
  if (!mappedKeys.includes("time") || recognizedNonTime.length === 0) {
    throw new Error(
      `Telemetry CSV schema rejected: columns [${rawColumns.join(", ")}] do not include a valid time column and recognized vehicle/suspension channels (e.g. time, speed, lat_g, long_g, vert_g, susp_fl/damper_fl).`
    );
  }

  const buckets: number[][] = mappedKeys.map(() => []);
  const validCounts: number[] = mappedKeys.map(() => 0);
  const dataLines = lines.slice(1);

  for (const line of dataLines) {
    const parts = line.split(delim);
    let rowHasData = false;
    for (let c = 0; c < mappedKeys.length; c++) {
      const cell = (parts[c] ?? "").trim();
      if (cell === "" || cell.toLowerCase() === "nan" || cell.toLowerCase() === "null") {
        buckets[c].push(NaN);
        continue;
      }
      const v = parseFloat(cell);
      if (Number.isFinite(v)) {
        buckets[c].push(v * parsedHeaders[c].scale);
        validCounts[c] += 1;
        rowHasData = true;
      } else {
        buckets[c].push(NaN);
      }
    }
    if (!rowHasData && parts.length === 1 && parts[0] === "") {
      // trailing empty row, pop
      mappedKeys.forEach((_, c) => buckets[c].pop());
    }
  }

  const channels: Record<string, number[]> = {};
  const rejectedColumns: string[] = [];
  const healthRows: ParsedCsvTelemetry["healthRows"] = [];
  const sampleCount = dataLines.length;

  // Estimate sample rate from time axis if available
  const timeIdx = mappedKeys.indexOf("time");
  let sampleRateHz = 100.0;
  let durationSec = sampleCount > 0 ? sampleCount / sampleRateHz : 0;
  if (timeIdx >= 0) {
    const tArr = buckets[timeIdx].filter(Number.isFinite);
    if (tArr.length >= 2) {
      const span = tArr[tArr.length - 1] - tArr[0];
      const dt = (tArr[1] - tArr[0]) || (span > 0 ? span / (tArr.length - 1) : 0.01);
      if (dt > 1e-5) {
        sampleRateHz = Math.round((1.0 / dt) * 10) / 10;
      }
      durationSec = span > 0 ? span : sampleCount / sampleRateHz;
    }
  }

  for (let c = 0; c < mappedKeys.length; c++) {
    const key = mappedKeys[c];
    if (!key) {
      // Never invent a channel name: an unknown header is rejected out loud, because a
      // column the API will not recognise is worse than a column the page refuses.
      rejectedColumns.push(
        `${rawColumns[c]} (unrecognised channel name) - expected a name from the channel list, optionally followed by its unit, e.g. 'Speed (km/h)'`
      );
      continue;
    }
    const finiteVals = buckets[c].filter(Number.isFinite);
    if (finiteVals.length === 0) {
      rejectedColumns.push(`${rawColumns[c]} (non-numeric/empty) - expected schema: time, speed, lat_g, long_g, damper_fl/vert_g channels as numeric columns`);
      continue;
    }
    // Deduplicate only non-NaN cleaned vector
    channels[key] = buckets[c].map((v, i) => (Number.isFinite(v) ? v : i > 0 && Number.isFinite(buckets[c][i - 1]) ? buckets[c][i - 1] : 0));
    if (key === "damper_fl" && !channels["rh_fl"]) {
      channels["rh_fl"] = channels[key];
      derivedChannels["rh_fl"] = DERIVED_RH_FL;
    }
    if (key === "time") continue;

    let min = finiteVals[0];
    let max = finiteVals[0];
    let sum = 0;
    for (const v of finiteVals) {
      if (v < min) min = v;
      if (v > max) max = v;
      sum += v;
    }
    const mean = sum / finiteVals.length;
    let varSum = 0;
    for (const v of finiteVals) {
      varSum += (v - mean) ** 2;
    }
    const std = Math.sqrt(varSum / finiteVals.length);
    const coverage = sampleCount > 0 ? (finiteVals.length / sampleCount) * 100 : 100;
    const missingPct = Math.max(0, 100 - coverage);
    const meta = CHANNEL_META[key] || { name: rawColumns[c], unit: "raw" };

    healthRows.push({
      key,
      name: meta.name,
      unit: meta.unit,
      state: missingPct > 5 ? "WARNING" : "VALID",
      rate: Math.round(sampleRateHz),
      coverage: Number(coverage.toFixed(1)),
      min: Number(min.toFixed(3)),
      max: Number(max.toFixed(3)),
      mean: Number(mean.toFixed(3)),
      std: Number(std.toFixed(3)),
      missing_pct: Number(missingPct.toFixed(1)),
    });
  }

  // Require >= 2 valid numeric samples on time and at least one recognized non-time channel
  const validRecognizedDataChannels = Object.keys(channels).filter(
    (k) => k !== "time" && RECOGNIZED_TELEMETRY_CHANNELS.has(k) && channels[k].length >= 2
  );
  if (!channels["time"] || channels["time"].length < 2 || validRecognizedDataChannels.length === 0) {
    throw new Error(
      "Telemetry CSV schema rejected: requires at least 2 valid numeric rows for time and a recognized telemetry channel."
    );
  }

  // Synthesize vertical acceleration proxy if CSV lacks vert_g so quarter-car/full-car correlation works cleanly
  const synthesizedChannels: string[] = [];
  if (!channels["vert_g"] && channels["damper_fl"] && channels["damper_fl"].length > 2) {
    const d = channels["damper_fl"];
    const dt = sampleRateHz > 0 ? 1 / sampleRateHz : 0.01;
    const vertG: number[] = new Array(d.length).fill(0);
    for (let i = 1; i < d.length - 1; i++) {
      const accelMps2 = ((d[i + 1] - 2 * d[i] + d[i - 1]) / 1000.0) / (dt * dt);
      vertG[i] = Math.max(-4, Math.min(4, Number((accelMps2 / 9.81).toFixed(4))));
    }
    channels["vert_g"] = vertG;
    // Double-differentiated from damper travel - must be labelled synthetic everywhere it shows.
    synthesizedChannels.push("vert_g");
    derivedChannels["vert_g"] = DERIVED_VERT_G;
    healthRows.push({
      key: "vert_g",
      name: "Vertical Acceleration (SYNTHETIC CHANNEL - derived from damper_fl)",
      unit: "G",
      state: "WARNING",
      rate: sampleRateHz > 0 ? Number(sampleRateHz.toFixed(1)) : 100,
      coverage: 100,
      min: Math.min(...vertG),
      max: Math.max(...vertG),
      mean: Number((vertG.reduce((a, b) => a + b, 0) / vertG.length).toFixed(3)),
      std: 0,
      missing_pct: 0,
      synthetic: true,
    });
  }

  // Compute G-G circle point & peak envelope
  const latArr = channels["lat_g"] || [];
  const longArr = channels["long_g"] || [];
  let maxG = 1.5;
  let peakLat = 0;
  let peakLong = 0;
  const nG = Math.max(latArr.length, longArr.length);
  for (let i = 0; i < nG; i++) {
    const gx = latArr[i] ?? 0;
    const gy = longArr[i] ?? 0;
    const mag = Math.hypot(gx, gy);
    if (mag > maxG) {
      maxG = mag;
      peakLat = gx;
      peakLong = gy;
    }
  }

  return {
    rawColumns,
    mappedKeys: Object.keys(channels),
    rejectedColumns,
    sampleCount,
    sampleRateHz,
    durationSec,
    channels,
    healthRows,
    synthesizedChannels,
    derivedChannels,
    maxG: Number(maxG.toFixed(2)),
    latG: Number(peakLat.toFixed(2)),
    longG: Number(peakLong.toFixed(2)),
  };
}
