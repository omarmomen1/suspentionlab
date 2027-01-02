/**
 * Which axle drives, on every page that takes a vehicle.
 *
 * The manifest carried 35 quantities and none of them said which axle the engine drives, so the
 * lap engine applied a rear-drive traction limit to every car and no page could tell an
 * all-wheel-drive car from a front-wheel-drive one. ApexSim now reads a drive layout; every other
 * page does not, and this file is where each of them says so in its own words instead of leaving a
 * reader to infer it from a number that came back unchanged.
 *
 * Two rules this file exists to keep:
 *
 *  - A page that reads a drive layout says what it changes and what it must not change.
 *    Steady-state lateral grip does not depend on the driven axle, so a page that returned the
 *    same peak lateral g for two layouts was right, and only its silence was wrong.
 *  - A page that does not read one says that it does not. Silence on a page whose numbers a drive
 *    layout could plausibly move is what made the original run look like an ignored input.
 *
 * tests/driveLayoutSurfaces.test.ts holds this list to the pages: every page that takes a vehicle
 * must be here, and a page that is marked as reading a layout must actually read one.
 */

export type DriveLayout = "FWD" | "RWD" | "AWD";

export interface DriveSurfaceNote {
  /** True when the page's own numbers are computed from the drive layout. */
  uses: boolean;
  /** What the page does about drive layout, in one sentence a reader can check against the page. */
  line: string;
}

const NOT_READ =
  "This page does not read a drive layout: nothing on it says which axle drives, so a front-, " +
  "rear- and all-wheel-drive car give the same numbers here.";

/** Keyed by the `pageId` the studio shell is given, which is the route's own id. */
export const DRIVE_LAYOUT_SURFACES: Record<string, DriveSurfaceNote> = {
  apexsim: {
    uses: true,
    line:
      "Drive layout is an input here: it decides which axle's remaining grip limits the drive force " +
      "a corner can take, so it moves traction-limited exit speed and the lap time. It does not " +
      "move steady-state lateral grip, because the cornering limit is evaluated with no drive force " +
      "on the tyres: a skidpad run returns the same peak lateral g with the drive force on or off.",
  },
  handling: {
    uses: false,
    line:
      "This page does not read a drive layout, and for its numbers it does not need to: steady-state " +
      "lateral balance carries no drive force, so front-, rear- and all-wheel-drive cars balance the " +
      "same way here. Traction-limited exit, where the layout does matter, is not computed on this page.",
  },
  "lap-sim": {
    uses: false,
    line:
      "This page does not read a drive layout: its traction limit is one total force at the contact " +
      "patches, with no split between the axles, so front-, rear- and all-wheel-drive cars lap the " +
      "same here. ApexSim is the page that models which axle the drive force reaches.",
  },
  "full-car": {
    uses: false,
    line:
      "This page does not read a drive layout: it is a ride and load-transfer model with no drive " +
      "force in it, so the driven axle cannot change its numbers.",
  },
  "14dof": { uses: false, line: NOT_READ },
  "yaw-dynamics": { uses: false, line: NOT_READ },
  "digital-twin": { uses: false, line: NOT_READ },
  optimize: { uses: false, line: NOT_READ },
  "setup-sensitivity": { uses: false, line: NOT_READ },
  correlation: { uses: false, line: NOT_READ },
  evaluation: { uses: false, line: NOT_READ },
  investigate: { uses: false, line: NOT_READ },
  report: { uses: false, line: NOT_READ },
  timeline: { uses: false, line: NOT_READ },
};

/** The sentence the studio shell renders for a page, or null when the page takes no vehicle. */
export function driveLayoutLine(pageId: string): string | null {
  const note = DRIVE_LAYOUT_SURFACES[pageId];
  return note ? note.line : null;
}

// ── the manifest side ───────────────────────────────────────────────────

export interface DriveSpecIn {
  layout: DriveLayout;
  provenance: string;
  source_ref?: string | null;
  torque_split_front?: { value: number; unit: string; provenance: string; source_ref?: string | null } | null;
}

/**
 * State a drive layout on a manifest, stamped as the owner's own input for this run.
 *
 * A layout typed here is USER_INPUT, never a claim of measurement: the same rule every other
 * quantity follows (see tests/userInputProvenance.test.ts). FWD and RWD carry their split
 * implicitly and send none; AWD sends the front share only when the engineer typed one, and the
 * backend reports the resulting best-case bound when it is absent.
 */
export function applyDriveToManifest<T extends { drive?: DriveSpecIn | null }>(
  manifest: T,
  layout: DriveLayout,
  splitFront: number | null,
  source = "stated in the ApexSim setup rail"
): T {
  const split =
    layout === "AWD" && splitFront !== null && Number.isFinite(splitFront)
      ? {
          value: splitFront,
          unit: "1",
          provenance: "USER_INPUT",
          source_ref: source,
        }
      : null;
  return { ...manifest, drive: { layout, provenance: "USER_INPUT", source_ref: source, torque_split_front: split } };
}

/** How the layout reads in a number row: the layout and where it came from. */
export function driveLayoutLabel(drive: DriveSpecIn | null | undefined): string | null {
  if (!drive) return null;
  const names: Record<DriveLayout, string> = {
    FWD: "Front-wheel drive",
    RWD: "Rear-wheel drive",
    AWD: "All-wheel drive",
  };
  const split =
    drive.layout === "AWD"
      ? drive.torque_split_front
        ? ` · ${Math.round(drive.torque_split_front.value * 100)}% front`
        : " · split not stated"
      : "";
  return `${names[drive.layout] ?? drive.layout}${split}`;
}
