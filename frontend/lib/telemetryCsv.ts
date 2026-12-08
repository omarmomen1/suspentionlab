import contract from "./channelContract.json";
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
  steer_deg: { name: "Steering Angle", unit: "deg" },
  brake_bar: { name: "Brake Pressure Front", unit: "bar" },
  throttle_pct: { name: "Throttle Position", unit: "%" },
  rpm: { name: "Engine RPM", unit: "rpm" },
};

type ContractChannel = {
  unit: string;
  api_key: string;
  aliases: Record<string, number>;
  exact_aliases?: string[];
  units: Record<string, number>;
};

/**
 * The channel vocabulary comes from the Python ontology, generated into
 * channelContract.json. Nothing here is hand-maintained: add an alias in the map
 * and regenerate (python3 scripts/export_channel_contract.py).
 */
const CONTRACT_CHANNELS = (contract as { channels: Record<string, ContractChannel> }).channels;

const EXACT_ALIASES: Record<string, string> = {};
const SUBSTRING_ALIASES: Array<{ alias: string; key: string }> = [];
for (const [key, entry] of Object.entries(CONTRACT_CHANNELS)) {
  for (const alias of Object.keys(entry.aliases)) {
    EXACT_ALIASES[alias] = key;
    // Single tokens such as "t" and "v" are exact-only: as substrings they would
    // match throttle and every header with a v in it.
    if (alias.length >= 4) SUBSTRING_ALIASES.push({ alias, key });
  }
  for (const alias of entry.exact_aliases ?? []) EXACT_ALIASES[alias] = key;
}
SUBSTRING_ALIASES.sort((a, b) => b.alias.length - a.alias.length);

export interface ParsedHeader {
  /** The channel name the API and the pages use, or null when the header names nothing we know. */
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

  const norm = normalizeToken(base);
  let ontologyKey: string | null = EXACT_ALIASES[norm] ?? null;
  if (!ontologyKey) {
    const hit = SUBSTRING_ALIASES.find((candidate) => norm.includes(candidate.alias));
    if (hit) ontologyKey = hit.key;
  }

  let scale = 1;
  if (ontologyKey) {
    const entry = CONTRACT_CHANNELS[ontologyKey];
    scale = entry.aliases[norm] ?? 1;
    if (unit) {
      const token = unit.trim().toLowerCase().replace(/\s+/g, "");
      if (entry.units[token] !== undefined) scale = entry.units[token];
    }
  }

  return {
    key: ontologyKey ? CONTRACT_CHANNELS[ontologyKey].api_key : null,
    unit,
    scale,
    raw,
  };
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
  /** Rate from the time column's median positive step, or null when the column cannot give one. */
  sampleRateHz: number | null;
  /** Last timestamp minus first, or null when the time column has no span. */
  durationSec: number | null;
  /** What the time column actually does, read from its steps. */
  timestampQuality: TimestampQuality;
  duplicateTimestamps: number;
  backwardsSteps: number;
  /** True when the rate had to fall back to the resampling default instead of the data. */
  sampleRateAssumed: boolean;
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
  /**
   * Peak |lateral|, |longitudinal| and resultant acceleration in G, computed from the
   * samples. Null when the file carries no such channel: a file with no G data has no
   * peak, and a seeded default would read on the page as a measurement.
   */
  maxG: number | null;
  latG: number | null;
  longG: number | null;
}

export type TimestampQuality = "monotonic" | "non_monotonic" | "duplicates" | "not_available";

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

  // The time axis, read from the data. Nothing here is defaulted silently: a file whose
  // time column cannot give a rate or a span reports null for both, and the page says so
  // instead of printing a seed as if it had been measured.
  const timeIdx = mappedKeys.indexOf("time");
  let sampleRateHz: number | null = null;
  let durationSec: number | null = null;
  let timestampQuality: TimestampQuality = "not_available";
  let duplicateTimestamps = 0;
  let backwardsSteps = 0;
  if (timeIdx >= 0) {
    const tArr = buckets[timeIdx].filter(Number.isFinite);
    if (tArr.length >= 2) {
      const positiveSteps: number[] = [];
      for (let i = 1; i < tArr.length; i += 1) {
        const step = tArr[i] - tArr[i - 1];
        if (step === 0) duplicateTimestamps += 1;
        else if (step < 0) backwardsSteps += 1;
        else positiveSteps.push(step);
      }
      timestampQuality =
        backwardsSteps > 0 ? "non_monotonic" : duplicateTimestamps > 0 ? "duplicates" : "monotonic";
      if (positiveSteps.length > 0) {
        // The median positive step, so one glitch cannot define the rate.
        positiveSteps.sort((a, b) => a - b);
        const dt = positiveSteps[Math.floor(positiveSteps.length / 2)];
        if (dt > 1e-6) sampleRateHz = Math.round((1.0 / dt) * 10) / 10;
      }
      const span = tArr[tArr.length - 1] - tArr[0];
      if (span > 0) durationSec = span;
    }
  }
  // Only the maths that needs a rate (the synthetic channel, the health rows) falls back to
  // the resampling default, and sampleRateAssumed makes the page label that fallback.
  const rateForMath = sampleRateHz ?? 100;
  const sampleRateAssumed = sampleRateHz === null;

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
      rate: Math.round(rateForMath),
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
    const dt = 1 / rateForMath;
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
      rate: Number(rateForMath.toFixed(1)),
      coverage: 100,
      min: Math.min(...vertG),
      max: Math.max(...vertG),
      mean: Number((vertG.reduce((a, b) => a + b, 0) / vertG.length).toFixed(3)),
      std: 0,
      missing_pct: 0,
      synthetic: true,
    });
  }

  // Compute the G-G peaks from the samples themselves. Each starts as null, never as a
  // plausible number: this block used to start maxG at 1.5 and only raise it, so a file
  // whose resultant never exceeded 1.5 g displayed "1.50 G" and left both component peaks
  // at 0.00, which is a default wearing the clothes of a measurement.
  const latArr = channels["lat_g"];
  const longArr = channels["long_g"];
  let maxG: number | null = null;
  let peakLat: number | null = null;
  let peakLong: number | null = null;
  const nG = Math.max(latArr?.length ?? 0, longArr?.length ?? 0);
  for (let i = 0; i < nG; i++) {
    const gx = latArr?.[i] ?? 0;
    const gy = longArr?.[i] ?? 0;
    if (!Number.isFinite(gx) || !Number.isFinite(gy)) continue;
    const mag = Math.hypot(gx, gy);
    if (maxG === null || mag > maxG) maxG = mag;
  }
  // Each component peak is the largest magnitude of its own channel, and stays null when
  // that channel is absent rather than borrowing the other channel's zero.
  if (latArr) {
    peakLat = 0;
    for (const v of latArr) if (Number.isFinite(v) && Math.abs(v) > peakLat) peakLat = Math.abs(v);
  }
  if (longArr) {
    peakLong = 0;
    for (const v of longArr) if (Number.isFinite(v) && Math.abs(v) > peakLong) peakLong = Math.abs(v);
  }
  const round2 = (v: number | null) => (v === null ? null : Number(v.toFixed(2)));

  return {
    rawColumns,
    mappedKeys: Object.keys(channels),
    rejectedColumns,
    sampleCount,
    sampleRateHz,
    durationSec,
    timestampQuality,
    duplicateTimestamps,
    backwardsSteps,
    sampleRateAssumed,
    channels,
    healthRows,
    synthesizedChannels,
    derivedChannels,
    maxG: round2(maxG),
    latG: round2(peakLat),
    longG: round2(peakLong),
  };
}
