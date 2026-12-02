// Lime-on-dark chart theme for the engineering result pages (wave 36+).
// One accent (lime). White and greys carry everything else. Status colours are
// reserved for verdicts, never for decoration.
import { darkLayout } from "../components/sim/theme";

export const LIME = "#C8F04B";
export const LIME_FILL = "rgba(200,240,75,0.14)";
export const INK = "#E5E7EB";
export const MUTED = "#8B93A1";
export const GRID = "rgba(255,255,255,0.07)";
// Success is lime and a caution has no hue: there is no green or amber in the chart palette.
export const OK = LIME;
export const WARN = "#E5E7EB";
export const GREY_2 = "#9CA3AF";
export const GREY_3 = "#6B7280";
/** Series four and beyond differ by dash and weight. Pass SERIES_DASH[i] as line.dash. */
export const SERIES_DASH = ["solid", "solid", "solid", "dash", "dot", "dashdot"] as const;
export const FAULT = "#FF5C5C";

type Layout = Record<string, unknown>;

export function limeLayout(title: string, xTitle: string, yTitle: string, extra: Layout = {}) {
  return darkLayout({
    title: { text: title, font: { color: INK, size: 12 }, x: 0.01, xanchor: "left" },
    colorway: [LIME, INK, GREY_2, GREY_3, MUTED, WARN],
    xaxis: { title: { text: xTitle }, gridcolor: GRID },
    yaxis: { title: { text: yTitle }, gridcolor: GRID },
    ...extra,
  });
}

// Plotly's own bundle ignores prefers-reduced-motion, so chart transitions stay off.
export const NO_MOTION = { transition: { duration: 0 } } as const;
