/**
 * From parsed columns to what the page shows.
 *
 * Every number here is computed from the samples in the file. When a channel the
 * page needs is absent, the result is null and the page says why, rather than
 * falling back to a plausible default. Nothing is derived: no vertical g from
 * damper travel, no ride height from a damper position, no lap time, no score.
 */

const G_ACCEL = 9.80665;

function quantile(sorted, q) {
  if (sorted.length === 0) return NaN;
  const pos = (sorted.length - 1) * q;
  const base = Math.floor(pos);
  const rest = pos - base;
  if (sorted[base + 1] !== undefined) return sorted[base] + rest * (sorted[base + 1] - sorted[base]);
  return sorted[base];
}

function statsOf(values) {
  let n = 0;
  let min = Infinity;
  let max = -Infinity;
  let sum = 0;
  for (let i = 0; i < values.length; i += 1) {
    const v = values[i];
    if (!Number.isFinite(v)) continue;
    n += 1;
    sum += v;
    if (v < min) min = v;
    if (v > max) max = v;
  }
  if (n === 0) return { n: 0, min: null, max: null, mean: null, std: null };
  const mean = sum / n;
  let varSum = 0;
  for (let i = 0; i < values.length; i += 1) {
    const v = values[i];
    if (!Number.isFinite(v)) continue;
    varSum += (v - mean) * (v - mean);
  }
  return { n, min, max, mean, std: Math.sqrt(varSum / n) };
}

/** Time axis facts: duration, rate from the median positive step, and how clean it is. */
function timeFacts(values, rowCount) {
  const steps = [];
  let prev = NaN;
  let duplicates = 0;
  let backwards = 0;
  let first = NaN;
  let last = NaN;
  for (let i = 0; i < values.length; i += 1) {
    const v = values[i];
    if (!Number.isFinite(v)) continue;
    if (!Number.isFinite(first)) first = v;
    last = v;
    if (Number.isFinite(prev)) {
      const d = v - prev;
      if (d === 0) duplicates += 1;
      else if (d < 0) backwards += 1;
      else steps.push(d);
    }
    prev = v;
  }
  steps.sort((a, b) => a - b);
  const median = steps.length ? quantile(steps, 0.5) : NaN;
  const rateHz = Number.isFinite(median) && median > 1e-6 ? 1 / median : null;
  const durationSec = Number.isFinite(first) && Number.isFinite(last) && last > first ? last - first : null;
  const quality = backwards > 0 ? 'non_monotonic' : duplicates > 0 ? 'duplicates' : steps.length ? 'monotonic' : 'flat';
  return { first, last, durationSec, rateHz, duplicates, backwards, quality, rowCount };
}

function channelState(col, rowCount) {
  const s = statsOf(col.values);
  if (s.n === 0) return { state: 'EMPTY', stats: s, coverage: 0 };
  const coverage = rowCount > 0 ? (s.n / rowCount) * 100 : 0;
  if (s.max - s.min === 0) return { state: 'DEAD', stats: s, coverage };
  if (coverage < 95) return { state: 'GAPPY', stats: s, coverage };
  return { state: 'VALID', stats: s, coverage };
}

function round(v, digits = 3) {
  if (v === null || v === undefined || !Number.isFinite(v)) return null;
  const f = 10 ** digits;
  return Math.round(v * f) / f;
}

/**
 * The measured friction envelope: every sample that carries both a lateral and a
 * longitudinal acceleration, plus the maximum measured resultant in each 5 degree
 * direction (the envelope line), plus the three peak numbers.
 */
function envelopeOf(lat, lon, rowCount, maxPoints = 24000) {
  if (!lat || !lon) {
    return {
      available: false,
      reason: !lat && !lon
        ? 'This file has neither a lateral nor a longitudinal acceleration channel.'
        : !lat
          ? 'This file has a longitudinal acceleration channel but no lateral one.'
          : 'This file has a lateral acceleration channel but no longitudinal one.',
    };
  }
  const n = Math.min(lat.length, lon.length);
  const xs = [];
  const ys = [];
  let finitePairs = 0;
  let peakLat = 0;
  let peakLon = 0;
  let peakResultant = 0;
  let peakLatAt = null;
  let peakLonAt = null;
  const bins = new Array(72).fill(0); // 5 degrees per bin
  for (let i = 0; i < n; i += 1) {
    const a = lat[i];
    const b = lon[i];
    if (!Number.isFinite(a) || !Number.isFinite(b)) continue;
    finitePairs += 1;
    if (Math.abs(a) > Math.abs(peakLat)) peakLat = a;
    if (Math.abs(b) > Math.abs(peakLon)) peakLon = b;
    const r = Math.hypot(a, b);
    if (r > peakResultant) {
      peakResultant = r;
      peakLatAt = a;
      peakLonAt = b;
    }
    let angle = (Math.atan2(b, a) * 180) / Math.PI;
    if (angle < 0) angle += 360;
    const bin = Math.min(71, Math.floor(angle / 5));
    if (r > bins[bin]) bins[bin] = r;
  }
  if (finitePairs === 0) {
    return { available: false, reason: 'Neither acceleration channel carries a number where the other one does, so there is no point to plot.' };
  }
  const stride = Math.max(1, Math.ceil(finitePairs / maxPoints));
  let k = 0;
  for (let i = 0; i < n; i += 1) {
    const a = lat[i];
    const b = lon[i];
    if (!Number.isFinite(a) || !Number.isFinite(b)) continue;
    if (k % stride === 0) {
      xs.push(round(a, 4));
      ys.push(round(b, 4));
    }
    k += 1;
  }
  const envelope = [];
  for (let bin = 0; bin < 72; bin += 1) {
    if (bins[bin] > 0) envelope.push({ angle: bin * 5, r: round(bins[bin], 4) });
  }
  return {
    available: true,
    points: { lat: xs, lon: ys },
    drawnSamples: xs.length,
    plottedFrom: finitePairs,
    stride,
    peaks: { lat: round(Math.abs(peakLat), 3), lon: round(Math.abs(peakLon), 3), resultant: round(peakResultant, 3), atLat: round(peakLatAt, 3), atLon: round(peakLonAt, 3) },
    coverage: round((finitePairs / rowCount) * 100, 1),
    envelope,
    rings: [0.5, 1, 1.5, 2].filter((r) => r <= Math.ceil(peakResultant) + 0.5),
  };
}

/** Speed over time, decimated per pixel column as a min/max band, plus braking zones. */
function traceOf(speed, longG, time, rowCount, targetBins = 900) {
  if (!speed) {
    return { available: false, reason: 'This file has no speed channel this page can name.' };
  }
  if (!time) {
    return { available: false, reason: 'This file has no usable time column, so the trace has no x axis.' };
  }
  const n = Math.min(speed.length, time.length);
  let firstT = NaN;
  let lastT = NaN;
  let minV = Infinity;
  let maxV = -Infinity;
  for (let i = 0; i < n; i += 1) {
    const t = time[i];
    const v = speed[i];
    if (!Number.isFinite(t)) continue;
    if (!Number.isFinite(firstT)) firstT = t;
    lastT = t;
    if (Number.isFinite(v)) {
      if (v < minV) minV = v;
      if (v > maxV) maxV = v;
    }
  }
  if (!Number.isFinite(firstT) || !Number.isFinite(lastT) || lastT <= firstT) {
    return { available: false, reason: 'The time column does not span a positive interval, so there is no trace to draw.' };
  }
  const span = lastT - firstT;
  // One bin per two samples at most: a band built from more bins than samples is dots, not a trace.
  const binCount = Math.min(targetBins, Math.max(2, Math.floor(n / 2)));
  const bins = Array.from({ length: binCount }, () => ({ min: Infinity, max: -Infinity }));
  for (let i = 0; i < n; i += 1) {
    const t = time[i];
    const v = speed[i];
    if (!Number.isFinite(t) || !Number.isFinite(v)) continue;
    const idx = Math.min(binCount - 1, Math.max(0, Math.floor(((t - firstT) / span) * (binCount - 1))));
    if (v < bins[idx].min) bins[idx].min = v;
    if (v > bins[idx].max) bins[idx].max = v;
  }
  const points = [];
  for (let i = 0; i < binCount; i += 1) {
    const b = bins[i];
    if (!Number.isFinite(b.min)) continue;
    points.push({ t: round(firstT + (span * i) / (binCount - 1), 3), min: round(b.min, 3), max: round(b.max, 3) });
  }

  const braking = [];
  if (longG) {
    const m = Math.min(longG.length, time.length, speed.length);
    let start = null;
    for (let i = 0; i < m; i += 1) {
      const decel = longG[i];
      const v = speed[i];
      const on = Number.isFinite(decel) && Number.isFinite(v) && decel <= -0.3 && v >= 3;
      if (on && start === null) start = time[i];
      if (!on && start !== null) {
        if (Number.isFinite(time[i]) && time[i] > start) braking.push({ from: round(start, 2), to: round(time[i], 2) });
        start = null;
      }
    }
    if (start !== null) braking.push({ from: round(start, 2), to: round(lastT, 2) });
  }

  return {
    available: true,
    points,
    from: round(firstT, 3),
    to: round(lastT, 3),
    min: round(minV, 2),
    max: round(maxV, 2),
    braking,
    brakingRule: 'shaded where longitudinal acceleration is at or below -0.30 g with speed above 3 m/s',
  };
}

/**
 * Build the page's view of one parsed file.
 *
 * @param {object} dataset output of parseCsv/parseVbo
 * @param {object} meta {name, sizeBytes, encoding}
 */
export function buildResult(dataset, meta) {
  const { columns, rowCount } = dataset;
  const byKey = new Map();
  for (const col of columns) {
    if (col.key && !byKey.has(col.key)) byKey.set(col.key, col);
  }

  const timeCol = byKey.get('time') ?? null;
  const time = timeCol ? timeCol.values : null;
  const timeInfo = time ? timeFacts(time, rowCount) : null;

  const channels = [];
  const unrecognized = [];
  const ignored = [];
  for (const col of columns) {
    if (!col.key) {
      if (col.ignored) ignored.push({ raw: col.raw, reason: col.problem });
      else unrecognized.push({ raw: col.raw, reason: col.problem ?? 'not a channel name this page knows' });
      continue;
    }
    if (col.key === 'time') {
      const s = statsOf(col.values);
      channels.push({
        key: 'time',
        label: 'Time',
        raw: col.raw,
        unit: 's',
        statedUnit: col.statedUnit,
        scale: col.scale,
        unitStated: col.unitStated,
        state: timeInfo?.quality === 'non_monotonic' ? 'WARNING' : 'VALID',
        min: round(s.min, 3),
        max: round(s.max, 3),
        mean: round(s.mean, 3),
        coverage: round(rowCount ? (s.n / rowCount) * 100 : 0, 1),
        note: timeInfo?.quality === 'non_monotonic' ? 'time steps backwards somewhere in this file' : null,
      });
      continue;
    }
    const { state, stats, coverage } = channelState(col, rowCount);
    channels.push({
      key: col.key,
      label: col.raw,
      raw: col.raw,
      unit: col.unit,
      statedUnit: col.statedUnit,
      scale: col.scale,
      unitStated: col.unitStated,
      state,
      min: round(stats.min, 3),
      max: round(stats.max, 3),
      mean: round(stats.mean, 3),
      std: round(stats.std, 3),
      coverage: round(coverage, 1),
      note: col.unitStated ? null : `no unit in the file; read as ${col.unit}`,
    });
  }

  const latCol = byKey.get('lat_g') ?? null;
  const lonCol = byKey.get('long_g') ?? null;
  const speedCol = byKey.get('speed') ?? null;

  return {
    meta: {
      name: meta.name,
      sizeBytes: meta.sizeBytes,
      encoding: meta.encoding,
      format: dataset.format,
      delimiter: dataset.delimiter === '\t' ? 'tab' : dataset.delimiter,
      headerLineNumber: dataset.headerLineNumber,
      unitsRowFound: dataset.unitsRowFound,
      rows: rowCount,
      columnsTotal: columns.length,
      nonNumericRows: dataset.nonNumericRows ?? 0,
    },
    session: {
      samples: rowCount,
      durationSec: timeInfo ? round(timeInfo.durationSec, 2) : null,
      rateHz: timeInfo ? round(timeInfo.rateHz, 2) : null,
      timeQuality: timeInfo?.quality ?? 'not_available',
      duplicateTimestamps: timeInfo?.duplicates ?? 0,
      backwardsSteps: timeInfo?.backwards ?? 0,
      channelsRecognized: channels.filter((c) => c.key !== 'time').length,
      channelsTotal: columns.length,
    },
    channels,
    unrecognized,
    ignored,
    envelope: envelopeOf(latCol?.values ?? null, lonCol?.values ?? null, rowCount),
    trace: traceOf(speedCol?.values ?? null, lonCol?.values ?? null, time, rowCount),
    notes: [],
  };
}

export { G_ACCEL };
