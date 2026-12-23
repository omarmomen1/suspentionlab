/**
 * Channel recognition for Telemetry Check.
 *
 * The vocabulary is the generated contract from the Python ontology
 * (frontend/lib/channelContract.json, copied here by scripts/sync-contract.mjs).
 * Matching is EXACT on the normalised header: no substring matching, no fuzzy
 * guessing. A header this page cannot place is reported as unrecognised, with
 * its raw text, instead of being mapped onto a channel it might not be.
 *
 * Two small tables below add what the contract does not carry. Every entry is a
 * spelling seen in a real export or in the vendor's own documentation, and each
 * one is exact: it either matches the whole normalised header or nothing.
 */

/** Extra exact aliases: normalised header -> contract channel key. */
export const EXTRA_ALIASES = {
  // AiM Race Studio / generic exports that run the words together.
  steerangle: 'steer_deg',
  throttlepos: 'throttle_pct',
  brakepress: 'brake_bar',
  brakepress_f: 'brake_bar',
  brake_press_f: 'brake_bar',
  brake_pressure: 'brake_bar',
  brakepressure: 'brake_bar',
  // Racelogic VBOX column names, non-standard channels.
  engine_speed: 'rpm',
  groundspeed: 'speed',
  // MoTeC i2 and several generic exporters write "Lat Accel" / "Long Accel".
  lat_accel: 'lat_g',
  long_accel: 'long_g',
  lon_accel: 'long_g',
  lat_acceleration: 'lat_g',
  long_acceleration: 'long_g',
  vert_accel: 'vert_g',
  lataccel_g: 'lat_g',
  lonaccel_g: 'long_g',
  longaccel_g: 'long_g',
};

/**
 * Units the contract does not list for a channel, with the factor to the
 * channel's canonical unit. Only used when the file states that unit.
 */
export const EXTRA_UNITS = {
  lat_g: { 'm/s2': 1 / 9.80665, 'm/s^2': 1 / 9.80665, 'ms2': 1 / 9.80665, g: 1 },
  long_g: { 'm/s2': 1 / 9.80665, 'm/s^2': 1 / 9.80665, 'ms2': 1 / 9.80665, g: 1 },
  vert_g: { 'm/s2': 1 / 9.80665, 'm/s^2': 1 / 9.80665, 'ms2': 1 / 9.80665, g: 1 },
  speed: { kmh: 1 / 3.6, kph: 1 / 3.6, mps: 1, 'm/s': 1, mph: 0.44704 },
  rpm: { '1/min': 1, rpms: 1 },
};

/** Unit spellings folded to the contract's own spelling before lookup. */
const UNIT_ALIASES = {
  kmh: 'km/h',
  kph: 'km/h',
  'km/hr': 'km/h',
  'kmh-1': 'km/h',
  mps: 'm/s',
  'm/sec': 'm/s',
  'm s-1': 'm/s',
  ms2: 'm/s2',
  'm/s^2': 'm/s2',
  'm/s²': 'm/s2',
  degs: 'deg/s',
  'deg/sec': 'deg/s',
  degpersecond: 'deg/s',
  rads: 'rad/s',
  'rad/sec': 'rad/s',
  c: '°C',
  degc: '°C',
  '°c': '°C',
  celsius: '°C',
  pct: '%',
  percent: '%',
  bar_a: 'bar',
  barg: 'bar',
  mms: 'mm',
  sec: 's',
  seconds: 's',
  ms: 'm/s',
};

export function normalizeToken(raw) {
  return String(raw ?? '')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
}

function normalizeUnit(raw) {
  if (raw == null) return null;
  const compact = String(raw).trim().toLowerCase().replace(/\s+/g, '');
  if (!compact) return null;
  return UNIT_ALIASES[compact] ?? compact;
}

/**
 * Split a header like "Speed (km/h)" or "Speed [km/h]" into a name and the unit
 * the file states for it. A header with no bracket states no unit, and the caller
 * must say so rather than assume one.
 */
export function splitHeaderUnit(rawHeader) {
  const raw = String(rawHeader ?? '').trim();
  const m = raw.match(/[\[(]\s*([^\])]+?)\s*[\])]\s*$/);
  if (!m || m.index === undefined) return { name: raw, unitRaw: null };
  return { name: raw.slice(0, m.index).trim(), unitRaw: m[1].trim() };
}

/**
 * Build the lookup once per parse. `contract` is the parsed channelContract.json.
 */
export function buildIndex(contract) {
  const channels = new Map();
  for (const [key, entry] of Object.entries(contract.channels)) {
    channels.set(key, entry);
  }
  const byAlias = new Map();
  for (const [key, entry] of channels) {
    for (const alias of Object.keys(entry.aliases)) byAlias.set(alias, key);
    for (const alias of entry.exact_aliases ?? []) byAlias.set(alias, key);
  }
  for (const [alias, key] of Object.entries(EXTRA_ALIASES)) {
    if (channels.has(key) && !byAlias.has(alias)) byAlias.set(alias, key);
  }
  return { channels, byAlias };
}

/** True when this normalised header names a channel we know. */
export function isKnownHeader(rawHeader, index) {
  return index.byAlias.has(normalizeToken(splitHeaderUnit(rawHeader).name));
}

/**
 * Match one header (and its stated unit, if the file gives one) to a channel.
 *
 * Returns {key, unit, scale, unitStated, problem}. `key` is null when the header
 * names nothing we know, or names a channel with a unit that channel cannot be
 * read in; `problem` then says which, in words the page can show.
 */
export function matchHeader(rawHeader, index, statedUnit = null) {
  const { name, unitRaw } = splitHeaderUnit(rawHeader);
  const norm = normalizeToken(name);
  const key = index.byAlias.get(norm) ?? null;
  if (!key) {
    return { key: null, unit: null, scale: 1, unitStated: false, problem: 'not a channel name this page knows' };
  }
  const entry = index.channels.get(key);
  const unitToken = normalizeUnit(unitRaw ?? statedUnit);
  const extra = EXTRA_UNITS[key] ?? {};

  if (unitToken) {
    const factor = entry.units?.[unitToken] ?? extra[unitToken];
    if (factor === undefined) {
      return {
        key: null,
        unit: unitToken,
        scale: 1,
        unitStated: true,
        problem: `unit "${unitRaw ?? statedUnit}" is not a unit this channel can be read in`,
      };
    }
    return { key, unit: entry.unit, scale: factor, unitStated: true, problem: null };
  }

  // No unit stated anywhere. The alias itself sometimes carries one
  // ("speed_kmh"), so use that factor, and tell the page the unit was assumed.
  const aliasScale = entry.aliases?.[norm] ?? 1;
  return { key, unit: entry.unit, scale: aliasScale, unitStated: false, problem: null };
}

/** Human label for a channel key, e.g. lat_g -> "Lateral acceleration". */
export const CHANNEL_LABELS = {
  time: 'Time',
  distance: 'Distance',
  speed: 'Speed',
  lat_g: 'Lateral acceleration',
  long_g: 'Longitudinal acceleration',
  vert_g: 'Vertical acceleration',
  damper_fl: 'Damper FL travel',
  damper_fr: 'Damper FR travel',
  damper_rl: 'Damper RL travel',
  damper_rr: 'Damper RR travel',
  rh_fl: 'Ride height FL',
  rh_fr: 'Ride height FR',
  rh_rl: 'Ride height RL',
  rh_rr: 'Ride height RR',
  steer_deg: 'Steering angle',
  brake_bar: 'Brake pressure',
  throttle_pct: 'Throttle',
  rpm: 'Engine speed',
  gear: 'Gear',
  yaw_rate: 'Yaw rate',
  roll_rate: 'Roll rate',
  pitch_rate: 'Pitch rate',
  gps_lat: 'GPS latitude',
  gps_lon: 'GPS longitude',
  gps_alt: 'GPS altitude',
  lap_number: 'Lap number',
  sector: 'Sector',
  wsp_fl: 'Wheel speed FL',
  wsp_fr: 'Wheel speed FR',
  wsp_rl: 'Wheel speed RL',
  wsp_rr: 'Wheel speed RR',
  p_tire_fl: 'Tyre pressure FL',
  p_tire_fr: 'Tyre pressure FR',
  p_tire_rl: 'Tyre pressure RL',
  p_tire_rr: 'Tyre pressure RR',
  t_tire_fl: 'Tyre temperature FL',
  t_tire_fr: 'Tyre temperature FR',
  t_tire_rl: 'Tyre temperature RL',
  t_tire_rr: 'Tyre temperature RR',
};

export function channelLabel(key) {
  return CHANNEL_LABELS[key] ?? key;
}
