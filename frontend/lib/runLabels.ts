/**
 * SL-11: a quarter-car road profile (STEP, ISO-B, ...) is not a circuit. The
 * report header and the global status bar both render through this helper so
 * the two can never label the same run differently.
 */
export type TrackLikeKind = "Road Profile" | "Track";

const ROAD_PROFILE_TOKENS = [
  "STEP",
  "ISO",
  "BUMP",
  "CHIRP",
  "SINE",
  "SINUSOID",
  "RANDOM",
  "PSD",
  "POTHOLE",
  "SPEED BUMP",
  "ROAD",
];

export function classifyTrackLike(ref?: string | null): TrackLikeKind {
  const value = String(ref ?? "").toUpperCase();
  if (!value) return "Track";
  return ROAD_PROFILE_TOKENS.some((token) => value.includes(token)) ? "Road Profile" : "Track";
}

export function describeTrackLike(ref?: string | null): { kind: TrackLikeKind; value: string } {
  const value = String(ref ?? "").trim();
  return { kind: classifyTrackLike(value), value: value || "—" };
}
