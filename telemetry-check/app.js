/**
 * Telemetry Check page.
 *
 * The file is handed to a worker as bytes and never leaves the tab. This module
 * only draws what the worker returns. No analytics, no third-party script, no
 * cookies: a page that promises "nothing is uploaded" cannot ship a tracker.
 */

const els = {
  dropzone: document.getElementById('dropzone'),
  choose: document.getElementById('choose'),
  input: document.getElementById('file-input'),
  status: document.getElementById('dropzone-status'),
  result: document.getElementById('result'),
  error: document.getElementById('error'),
  errorTitle: document.getElementById('error-title'),
  errorMessage: document.getElementById('error-message'),
  errorDetail: document.getElementById('error-detail'),
  errorPaid: document.getElementById('error-paid'),
  resultFile: document.getElementById('result-file'),
  resultSub: document.getElementById('result-sub'),
  sessionCard: document.getElementById('session-card'),
  envelopeChart: document.getElementById('envelope-chart'),
  envelopeCaption: document.getElementById('envelope-caption'),
  envelopeNumbers: document.getElementById('envelope-numbers'),
  envelopeNote: document.getElementById('envelope-note'),
  traceChart: document.getElementById('trace-chart'),
  traceCaption: document.getElementById('trace-caption'),
  traceNote: document.getElementById('trace-note'),
  inventoryBody: document.getElementById('inventory-body'),
  unrecognized: document.getElementById('unrecognized'),
};

const MAX_BYTES = 50 * 1024 * 1024;
const SVG_NS = 'http://www.w3.org/2000/svg';

const REFUSE_EXTENSIONS = {
  ld: 'MoTeC binary log (.ld): this page does not read that format.',
  ldx: 'MoTeC binary log (.ldx): this page does not read that format.',
  xrk: 'AiM Race Studio binary log (.xrk): this page does not read that format.',
  xrz: 'AiM Race Studio binary log (.xrz): this page does not read that format.',
  drk: 'AiM binary log (.drk): this page does not read that format.',
  ibt: 'iRacing telemetry (.ibt): simulator data, not a logged car.',
  mat: 'MATLAB data file (.mat): export the channels as CSV first.',
  mldatx: 'Simulink data file (.mldatx): export the signals as CSV first.',
  zip: 'Compressed archive: unzip it and drop the telemetry file itself.',
  gz: 'Compressed archive: unzip it and drop the telemetry file itself.',
};

const worker = new Worker(new URL('./parse-worker.js', import.meta.url), { type: 'module' });
let pending = null;
let jobId = 0;

worker.onmessage = (event) => {
  const msg = event.data ?? {};
  if (!pending || msg.id !== pending.id) return;
  const done = pending;
  pending = null;
  done.settle(msg);
};

worker.onerror = (event) => {
  if (!pending) return;
  const done = pending;
  pending = null;
  done.settle({ ok: false, error: { code: 'worker', message: `The reader failed: ${event.message ?? 'unknown error'}`, detail: null } });
};

function parseInWorker(bytes, name) {
  return new Promise((resolve) => {
    jobId += 1;
    pending = { id: jobId, settle: resolve };
    worker.postMessage({ id: jobId, bytes: bytes.buffer, name }, [bytes.buffer]);
  });
}

function formatBytes(n) {
  if (!Number.isFinite(n)) return '';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function fmt(v, digits = 2) {
  if (v === null || v === undefined || !Number.isFinite(v)) return '–';
  if (Math.abs(v) >= 10000) return v.toLocaleString('en-US', { maximumFractionDigits: 0 });
  return v.toFixed(digits).replace(/\.0+$/, '');
}

function el(tag, attrs = {}, text = null) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== null) node.textContent = text;
  return node;
}

function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  return node;
}

function showOnly(which) {
  els.dropzone.hidden = which !== 'drop';
  els.result.hidden = which !== 'result';
  els.error.hidden = which !== 'error';
}

function setStatus(text) {
  els.status.textContent = text ?? '';
}

function showError(error, opts = {}) {
  els.errorTitle.textContent = error.code === 'refused-format' ? 'This page does not read that format' : 'That file could not be read';
  els.errorMessage.textContent = error.message ?? '';
  els.errorDetail.textContent = error.detail ?? '';
  // The iRacing case carries its own, more specific next step, so the generic
  // "export it as CSV" line would only repeat it.
  els.errorDetail.hidden = !error.detail || Boolean(opts.paid);
  // One case gets a way forward rather than only a refusal: a simulator log the
  // page will never read, where the paid read is the honest next step.
  els.errorPaid.hidden = !opts.paid;
  showOnly('error');
  setStatus('');
}

/* ── file intake ─────────────────────────────────────────────────────────── */

async function handleFile(file) {
  if (!file) return;
  const ext = (file.name.match(/\.([a-z0-9]+)$/i)?.[1] ?? '').toLowerCase();

  if (REFUSE_EXTENSIONS[ext]) {
    showError(
      { code: 'refused-format', message: REFUSE_EXTENSIONS[ext], detail: 'Export it as CSV from the tool that recorded it, then drop that CSV here.' },
      { paid: ext === 'ibt' },
    );
    return;
  }
  if (file.size > MAX_BYTES) {
    showError({
      code: 'too-large',
      message: `${file.name} is ${formatBytes(file.size)}; this page reads up to 50 MB.`,
      detail: 'Export a single lap, drop unused channels, or export at a lower rate.',
    });
    return;
  }
  if (file.size === 0) {
    showError({ code: 'empty', message: `${file.name} is empty.`, detail: null });
    return;
  }

  setStatus('reading the file…');
  els.choose.disabled = true;
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    const msg = await parseInWorker(bytes, file.name);
    if (msg.ok) {
      renderResult(msg.result);
      setStatus('');
    } else {
      showError(msg.error ?? { message: 'This file could not be read.' });
    }
  } catch (error) {
    showError({ code: 'failed', message: `This file could not be read: ${error?.message ?? error}`, detail: null });
  } finally {
    els.choose.disabled = false;
  }
}

els.choose.addEventListener('click', () => els.input.click());
els.input.addEventListener('change', () => {
  const file = els.input.files?.[0];
  els.input.value = '';
  handleFile(file);
});

els.dropzone.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    els.input.click();
  }
});

for (const type of ['dragenter', 'dragover']) {
  els.dropzone.addEventListener(type, (event) => {
    event.preventDefault();
    els.dropzone.classList.add('is-over');
  });
}
for (const type of ['dragleave', 'dragend']) {
  els.dropzone.addEventListener(type, () => els.dropzone.classList.remove('is-over'));
}
els.dropzone.addEventListener('drop', (event) => {
  event.preventDefault();
  els.dropzone.classList.remove('is-over');
  const file = event.dataTransfer?.files?.[0];
  handleFile(file);
});
// A file dropped anywhere else must not navigate away from the page.
window.addEventListener('dragover', (event) => event.preventDefault());
window.addEventListener('drop', (event) => event.preventDefault());

// Charts are sized from their container, so a rotation or a window resize has to
// redraw them: otherwise a phone keeps the desktop geometry, scaled down to nothing.
let resizeTimer = null;
window.addEventListener('resize', () => {
  if (!current || els.result.hidden) return;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    renderEnvelope(current);
    renderTrace(current);
  }, 150);
});

for (const button of document.querySelectorAll('[data-reset]')) {
  button.addEventListener('click', () => {
    current = null;
    showOnly('drop');
    setStatus('');
  });
}

/* ── rendering ───────────────────────────────────────────────────────────── */

let current = null;

function renderResult(result) {
  current = result;
  const { meta, session } = result;
  els.resultFile.textContent = meta.name;
  els.resultSub.textContent = [
    formatBytes(meta.sizeBytes),
    `${meta.format.toUpperCase()}${meta.delimiter && meta.delimiter !== 'whitespace' ? `, ${meta.delimiter}-separated` : ''}`,
    meta.encoding,
    meta.headerLineNumber ? `header on line ${meta.headerLineNumber}` : null,
    meta.parseMs ? `read in ${(meta.parseMs / 1000).toFixed(1)} s` : null,
  ]
    .filter(Boolean)
    .join(' · ');

  showOnly('result');
  renderSession(session);
  renderEnvelope(result);
  renderTrace(result);
  renderInventory(result);
  window.scrollTo({ top: 0, behavior: 'instant' in window ? 'instant' : 'auto' });
}

function renderSession(session) {
  const facts = [
    ['Samples', fmt(session.samples, 0), ''],
    ['Duration', session.durationSec === null ? '–' : fmt(session.durationSec, 2), session.durationSec === null ? '' : 's'],
    ['Sample rate', session.rateHz === null ? '–' : fmt(session.rateHz, 1), session.rateHz === null ? '' : 'Hz'],
    ['Channels read', `${session.channelsRecognized}`, `of ${session.channelsTotal}`],
    ['Time axis', session.timeQuality === 'monotonic' ? 'monotonic' : session.timeQuality === 'duplicates' ? 'has duplicates' : session.timeQuality === 'non_monotonic' ? 'steps back' : 'flat', ''],
  ];
  els.sessionCard.replaceChildren(
    ...facts.map(([label, value, unit]) => {
      const wrap = el('div', { class: 'session-fact' });
      wrap.append(el('dt', {}, label));
      const dd = el('dd');
      dd.append(document.createTextNode(value));
      if (unit) dd.append(el('small', {}, unit));
      wrap.append(dd);
      return wrap;
    }),
  );
}

function envelopeSvg(env, width) {
  const W = Math.max(320, width || 760);
  const narrow = W < 520;
  // A g-g plot is a square: sizing the box off the width keeps the figure from
  // sitting small in the middle of a wide panel.
  const H = narrow ? Math.round(W * 0.95) : Math.max(420, Math.min(620, Math.round(W * 0.92)));
  const pad = narrow ? 26 : 44;
  const plot = Math.min(W - pad * 2, H - pad * 2);
  const cx = pad + (W - pad * 2) / 2;
  const cy = pad + (H - pad * 2) / 2;
  const peak = Math.max(env.peaks.resultant ?? 0, 1);
  const R = Math.ceil((peak + 0.15) * 2) / 2;
  const scale = plot / 2 / R;
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Measured friction envelope: lateral acceleration against longitudinal acceleration' });

  // Rings, labelled up the 45 degree diagonal so they do not sit on either axis.
  // On a narrow screen the grid goes and the peaks stay: the numbers are what has
  // to survive at 390, and the rings are the thing that can give.
  for (const ring of narrow ? [] : env.rings) {
    svg.append(svgEl('circle', { class: 'ring', cx, cy, r: ring * scale }));
    const label = svgEl('text', {
      class: 'ring-label',
      x: cx + ring * scale * 0.707 + 4,
      y: cy - ring * scale * 0.707 - 2,
    });
    label.textContent = `${ring.toFixed(1)} g`;
    svg.append(label);
  }

  // Axes.
  svg.append(svgEl('line', { class: 'axis', x1: pad, y1: cy, x2: W - pad, y2: cy }));
  svg.append(svgEl('line', { class: 'axis', x1: cx, y1: pad, x2: cx, y2: H - pad }));

  // Scatter, drawn as one path of short segments: 20k circles would crawl.
  const pts = env.points;
  let d = '';
  for (let i = 0; i < pts.lat.length; i += 1) {
    const x = cx + pts.lat[i] * scale;
    const y = cy - pts.lon[i] * scale;
    d += `M${x.toFixed(1)} ${y.toFixed(1)}l0.9 0`;
  }
  svg.append(svgEl('path', { class: 'scatter', d, stroke: 'currentColor', 'stroke-width': 1.6, 'stroke-linecap': 'round', fill: 'none', style: 'color: var(--measured)' }));

  // Envelope line: the largest measured resultant in each 5 degree direction.
  if (env.envelope.length > 2) {
    const poly = env.envelope
      .slice()
      .sort((a, b) => a.angle - b.angle)
      .map((p) => {
        const rad = (p.angle * Math.PI) / 180;
        return `${(cx + Math.cos(rad) * p.r * scale).toFixed(1)},${(cy - Math.sin(rad) * p.r * scale).toFixed(1)}`;
      })
      .join(' ');
    svg.append(svgEl('polygon', { class: 'envelope', points: poly }));
  }

  // Peak marker.
  const px = cx + env.peaks.atLat * scale;
  const py = cy - env.peaks.atLon * scale;
  svg.append(svgEl('circle', { class: 'peak', cx: px, cy: py, r: 3.4 }));
  const peakRight = px < cx + plot / 2 - 120;
  const peakLabel = svgEl('text', {
    class: 'tick',
    x: peakRight ? px + 8 : px - 8,
    y: py - 16,
    'text-anchor': peakRight ? 'start' : 'end',
  });
  peakLabel.textContent = `${env.peaks.resultant.toFixed(2)} g peak`;
  svg.append(peakLabel);

  // Axis labels.
  const left = svgEl('text', { class: 'tick', x: pad, y: H - 12 });
  left.textContent = `${(-R).toFixed(1)} g`;
  const right = svgEl('text', { class: 'tick', x: W - pad - 30, y: H - 12 });
  right.textContent = `+${R.toFixed(1)} g`;
  const axisTitle = svgEl('text', { class: 'tick', x: W - pad - 96, y: cy + 16 });
  axisTitle.textContent = 'lateral g →';
  const vertTitle = svgEl('text', { class: 'tick', x: cx + 8, y: pad + 2 });
  vertTitle.textContent = 'longitudinal g';
  svg.append(left, right);
  // On a phone the axis titles would sit on top of the data, so the caption
  // carries them instead.
  if (!narrow) svg.append(axisTitle, vertTitle);

  return svg;
}

function renderEnvelope(result) {
  const env = result.envelope;
  els.envelopeChart.replaceChildren();
  els.envelopeNumbers.replaceChildren();
  if (!env.available) {
    els.envelopeCaption.textContent = 'not available in this file';
    els.envelopeNote.textContent = env.reason;
    return;
  }
  els.envelopeChart.append(envelopeSvg(env, els.envelopeChart.clientWidth));
  const narrow = els.envelopeChart.clientWidth < 520;
  els.envelopeCaption.textContent = [
    narrow ? 'lateral g across, longitudinal g up' : null,
    `${fmt(env.plottedFrom, 0)} samples`,
    `${fmt(env.coverage, 1)}% of the file carries both channels`,
  ]
    .filter(Boolean)
    .join(' · ');
  const numbers = [
    ['Peak lateral', fmt(env.peaks.lat, 2), 'g'],
    ['Peak longitudinal', fmt(env.peaks.lon, 2), 'g'],
    ['Peak combined', fmt(env.peaks.resultant, 2), 'g'],
  ];
  els.envelopeNumbers.replaceChildren(
    ...numbers.map(([label, value, unit]) => {
      const wrap = el('div');
      wrap.append(el('div', { class: 'number-label' }, label));
      const v = el('div', { class: 'number-value' });
      v.append(document.createTextNode(value));
      v.append(el('span', { class: 'unit' }, unit));
      wrap.append(v);
      return wrap;
    }),
  );
  els.envelopeNote.textContent = env.stride > 1
    ? `Every sample with both channels is counted in the peaks and the envelope line. The scatter draws every ${env.stride}${env.stride === 2 ? 'nd' : env.stride === 3 ? 'rd' : 'th'} one so the plot stays readable.`
    : 'Every sample in the file is plotted.';
}

function traceSvg(trace, width) {
  const W = Math.max(320, width || 760);
  const H = W < 520 ? 260 : 250;
  const padL = W < 520 ? 44 : 52;
  const padR = 12;
  const padT = 14;
  const padB = 30;
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Speed over time' });
  const span = trace.to - trace.from || 1;
  const vMax = Math.max(trace.max, 1);
  const x = (t) => padL + ((t - trace.from) / span) * (W - padL - padR);
  const y = (v) => H - padB - (v / (vMax * 1.08)) * (H - padT - padB);

  // Braking zones first and quiet: a tint behind the data, never the loudest mark.
  for (const zone of trace.braking) {
    svg.append(svgEl('rect', { class: 'brake-zone', x: x(zone.from), y: padT, width: Math.max(1, x(zone.to) - x(zone.from)), height: H - padT - padB }));
  }

  // One closed min/max band: the top edge is the highest sample in each pixel
  // column, the bottom edge the lowest, so the shape of the lap survives the
  // decimation. The upper edge is stroked, so the trace reads as a line.
  if (trace.points.length > 0) {
    const pts = trace.points;
    let d = '';
    for (let i = 0; i < pts.length; i += 1) d += `${i === 0 ? 'M' : 'L'}${x(pts[i].t).toFixed(1)} ${y(pts[i].max).toFixed(1)}`;
    for (let i = pts.length - 1; i >= 0; i -= 1) d += `L${x(pts[i].t).toFixed(1)} ${y(pts[i].min).toFixed(1)}`;
    d += 'Z';
    svg.append(svgEl('path', { class: 'trace-band', d }));

    let edge = '';
    for (let i = 0; i < pts.length; i += 1) edge += `${i === 0 ? 'M' : 'L'}${x(pts[i].t).toFixed(1)} ${y(pts[i].max).toFixed(1)}`;
    svg.append(svgEl('path', { class: 'trace-edge', d: edge }));
  }

  svg.append(svgEl('line', { class: 'axis', x1: padL, y1: H - padB, x2: W - padR, y2: H - padB }));

  const yTop = svgEl('text', { class: 'tick', x: 4, y: y(trace.max) + 4 });
  yTop.textContent = `${Math.round(trace.max)} km/h`;
  const yZero = svgEl('text', { class: 'tick', x: 4, y: H - padB });
  yZero.textContent = '0';
  const xFrom = svgEl('text', { class: 'tick', x: padL, y: H - 10 });
  xFrom.textContent = `${fmt(trace.from, 1)} s`;
  const xTo = svgEl('text', { class: 'tick', x: W - padR - 46, y: H - 10 });
  xTo.textContent = `${fmt(trace.to, 1)} s`;
  svg.append(yTop, yZero, xFrom, xTo);
  return svg;
}

function renderTrace(result) {
  const trace = result.trace;
  els.traceChart.replaceChildren();
  if (!trace.available) {
    els.traceCaption.textContent = 'not available in this file';
    els.traceNote.textContent = trace.reason;
    return;
  }
  // Speed is carried in m/s by the channel contract; the trace is read in km/h
  // because that is what a driver reads, and the caption says so.
  const kmh = {
    ...trace,
    points: trace.points.map((p) => ({ t: p.t, min: p.min * 3.6, max: p.max * 3.6 })),
    min: trace.min * 3.6,
    max: trace.max * 3.6,
  };
  els.traceChart.append(traceSvg(kmh, els.traceChart.clientWidth));
  els.traceCaption.textContent = `km/h, converted from the unit in the file · ${trace.braking.length} braking zone${trace.braking.length === 1 ? '' : 's'}`;
  els.traceNote.textContent = `Braking zones ${trace.brakingRule}.`;
}

function renderInventory(result) {
  const rows = result.channels.map((ch) => {
    const tr = el('tr');
    tr.append(el('td', { 'data-label': 'Column' }, ch.raw));
    tr.append(el('td', { 'data-label': 'Read as' }, ch.key === 'time' ? 'time' : ch.key));
    // Show the unit the file stated and the unit the page reads it in, when they
    // differ: "km/h → m/s" is the honest way to say a conversion happened.
    const stated = ch.statedUnit && ch.statedUnit.toLowerCase() !== String(ch.unit ?? '').toLowerCase() ? ch.statedUnit : null;
    const unitCell = el('td', { 'data-label': 'Unit' }, stated ? `${stated} → ${ch.unit}` : (ch.unit ?? '–'));
    if (!ch.unitStated && ch.key !== 'time') unitCell.append(el('span', { class: 'inline-note' }, ' (assumed)'));
    tr.append(unitCell);
    tr.append(el('td', { class: 'num', 'data-label': 'Min' }, fmt(ch.min, 3)));
    tr.append(el('td', { class: 'num', 'data-label': 'Max' }, fmt(ch.max, 3)));
    tr.append(el('td', { class: 'num', 'data-label': 'Mean' }, fmt(ch.mean, 3)));
    tr.append(el('td', { class: 'num', 'data-label': 'Present' }, `${fmt(ch.coverage, 1)}%`));
    const state = el('td', { 'data-label': 'State' });
    const cls = ch.state === 'VALID' ? 'state-valid' : ch.state === 'DEAD' ? 'state-dead' : 'state-gappy';
    state.append(el('span', { class: `state ${cls}` }, ch.state.toLowerCase()));
    if (ch.note) state.append(el('span', { class: 'inline-note' }, ` ${ch.note}`));
    tr.append(state);
    return tr;
  });
  els.inventoryBody.replaceChildren(...rows);

  const un = result.unrecognized;
  els.unrecognized.replaceChildren();
  if (un.length > 0) {
    const head = el('p', {}, `${un.length} column${un.length === 1 ? '' : 's'} named nothing this page knows. They are listed, not guessed:`);
    const list = el('ul');
    for (const item of un) {
      const li = el('li');
      li.append(el('code', {}, item.raw));
      li.append(document.createTextNode(`: ${item.reason}`));
      list.append(li);
    }
    els.unrecognized.append(head, list);
  }
  if (result.ignored.length > 0) {
    const note = el('p', {}, `${result.ignored.length} standard Racelogic channel${result.ignored.length === 1 ? '' : 's'} are present and not shown here (${result.ignored.map((i) => i.raw).slice(0, 6).join(', ')}${result.ignored.length > 6 ? ', …' : ''}).`);
    els.unrecognized.append(note);
  }
}

showOnly('drop');
