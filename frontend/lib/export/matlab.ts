/**
 * lib/export/matlab.ts
 *
 * Shared pieces of the MATLAB (.m) exports.
 *
 * The generic writer walks a flat result bag: top-level numbers become scalars,
 * top-level arrays of numbers become vectors. That is enough for the pages whose
 * payload is already a table of channels (full-car), and it is what produced a
 * 366-byte stub on /handling, whose payload is a list of point objects: no
 * top-level arrays, so the "Time Series & Arrays" header was printed over
 * nothing. Pages whose payload needs shaping build their own script instead
 * (lib/export/handlingMatlab.ts) and pass it to DataExport as buildScript.
 */

/** A named block of a script. A block with no lines is never written. */
export interface MatlabSection {
  title: string;
  lines: string[];
}

/** A MATLAB numeric vector, NaN kept as NaN so a gap is visible rather than filled. */
export function numVector(values: number[]): string {
  return `[${values.map((v) => (Number.isFinite(v) ? String(v) : "NaN")).join(", ")}]`;
}

/** A MATLAB single-quoted string, escaped. */
export function matlabString(value: string): string {
  return `'${value.replace(/'/g, "''")}'`;
}

/** Compose sections, dropping any that carry no lines, with a blank line between blocks. */
export function composeScript(header: string[], sections: MatlabSection[], footer: string[] = []): string {
  const out: string[] = [...header];
  for (const section of sections) {
    if (section.lines.length === 0) continue;
    out.push("%", `% --- ${section.title} ---`);
    out.push(...section.lines);
  }
  if (footer.length > 0) out.push("%", ...footer);
  return `${out.join("\n")}\n`;
}

/**
 * Section headers in a finished script that have nothing under them.
 *
 * The audit found a header followed by the end of the file. A test runs this
 * over every export so that can never ship again.
 */
export function emptySections(script: string): string[] {
  const lines = script.split("\n");
  const empty: string[] = [];
  for (let i = 0; i < lines.length; i++) {
    const header = /^%\s*---\s*(.+?)\s*---\s*$/.exec(lines[i]);
    if (!header) continue;
    const rest = lines.slice(i + 1).filter((l) => l.trim().length > 0);
    const next = rest[0];
    if (!next || /^%\s*---/.test(next)) empty.push(header[1]);
  }
  return empty;
}

/**
 * The note a quarter-car bag gets on its own. It is wrong for any other model,
 * which is why a caller that knows its model passes `modelNote` and overrides it.
 */
export const QUARTER_CAR_EIGEN_NOTE =
  "f_n_s / zeta_s / omega_n_s are coupled 4-state ODE eigenvalues (distinct from the uncoupled sqrt(k_w/m_s) preview).";

export interface GenericMatlabOptions {
  fileName?: string;
  /** One line naming the model the file came from. Omitted when the caller has nothing to say. */
  modelNote?: string;
  now?: Date;
}

/**
 * The flat-bag writer used by pages whose payload is already channel tables.
 * Kept exported so tests can show what it does with a payload it cannot flatten.
 */
export function genericMatlabScript(results: Record<string, unknown>, options: GenericMatlabOptions = {}): string {
  const now = options.now ?? new Date();
  const header = [
    "% SuspensionLab Simulation Export",
    `% Generated on: ${now.toISOString()}`,
  ];
  if (options.fileName) header.push(`% File: ${options.fileName}.m`);
  // Only a quarter-car bag earns the quarter-car note; every other model says
  // what it is through `modelNote`, or says nothing.
  const quarterCarEigen =
    typeof results.f_n_s === "number" || typeof results.zeta_s === "number" || typeof results.omega_n_s === "number";
  const note = options.modelNote ?? (quarterCarEigen ? QUARTER_CAR_EIGEN_NOTE : undefined);
  if (note) header.push(`% Model: ${note}`);

  const arrays: Record<string, number[]> = {};
  const scalars: Record<string, number | string> = {};

  for (const [key, value] of Object.entries(results)) {
    if (Array.isArray(value) && value.length > 0 && typeof value[0] === "number") {
      arrays[key] = value as number[];
    } else if (typeof value === "number" || typeof value === "string") {
      scalars[key] = value;
    }
  }

  const sections: MatlabSection[] = [
    {
      title: "Parameters & KPIs",
      lines: Object.entries(scalars).map(([key, value]) =>
        typeof value === "string" ? `${key} = ${matlabString(value)};` : `${key} = ${value};`
      ),
    },
    {
      title: "Time Series & Arrays",
      lines: Object.entries(arrays).map(([key, value]) => `${key} = ${numVector(value)};`),
    },
  ];

  const footer: string[] = [];
  if (arrays["time"]) {
    const toPlot = ["z_s", "ddz_s", "susp_travel", "a_y", "yaw_rate"].filter((v) => arrays[v]);
    if (toPlot.length > 0) {
      footer.push("% --- Basic Visualization ---", "figure('Name', 'SuspensionLab Results', 'Color', 'w');");
      toPlot.forEach((v, idx) => {
        footer.push(`subplot(${toPlot.length}, 1, ${idx + 1});`);
        footer.push(`plot(time, ${v}, 'LineWidth', 1.5);`);
        footer.push("grid on;");
        footer.push(`ylabel('${v.replace(/_/g, "\\_")}');`);
        if (idx === toPlot.length - 1) footer.push("xlabel('Time (s)');");
      });
    }
  }

  return composeScript(header, sections, footer);
}
