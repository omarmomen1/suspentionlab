// Lime-on-dark chart theme for the engineering result pages (wave 36+).
// One accent (lime). White and greys carry everything else. Status colours are
// reserved for verdicts, never for decoration.
import { darkLayout } from "../components/sim/theme";

export const LIME = "#C8F04B";
export const LIME_FILL = "rgba(200,240,75,0.14)";
export const INK = "#E5E7EB";
export const MUTED = "#8B93A1";
export const GRID = "rgba(255,255,255,0.07)";
export const OK = "#4AD991";
export const WARN = "#FFB84D";
export const FAULT = "#FF5C5C";

type Layout = Record<string, unknown>;

export function limeLayout(title: string, xTitle: string, yTitle: string, extra: Layout = {}) {
  return darkLayout({
    title: { text: title, font: { color: INK, size: 12 }, x: 0.01, xanchor: "left" },
    colorway: [LIME, INK, MUTED, OK, WARN],
    xaxis: { title: { text: xTitle }, gridcolor: GRID },
    yaxis: { title: { text: yTitle }, gridcolor: GRID },
    ...extra,
  });
}

// Plotly's own bundle ignores prefers-reduced-motion, so chart transitions stay off.
export const NO_MOTION = { transition: { duration: 0 } } as const;
