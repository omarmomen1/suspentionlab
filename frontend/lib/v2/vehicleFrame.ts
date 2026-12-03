/**
 * lib/v2/vehicleFrame.ts
 *
 * Scene mapping for the 14-DOF vehicle view: which way each solver number moves
 * the drawing.
 *
 * Every sign here was measured against the frozen solver, not taken from a
 * comment. The measurement is quoted next to the sign it settles, and
 * tests/vehicleFrame.test.ts pins each one so a later edit cannot flip it
 * quietly.
 */

/** Hub height above the scene floor at zero travel, in metres. */
export const HUB_REST_Y = -0.14;

/**
 * Wheel hub height in the scene, in metres.
 *
 * `unsprung_travel_*_mm` is z_u * 1000, the hub's height above its static
 * position, and z_u is positive up. Measured on the frozen solver, everything
 * else at rest: one corner's z_u at +10 mm drops that corner's tyre load from
 * 2082 N to 0 N, and at -10 mm it raises it to 4882 N. A tyre can only push up,
 * so a load that falls to zero means the hub has risen away from the road, and a
 * load that climbs means the hub has dropped onto it. Positive travel is the hub
 * above static (tyre extended, corner unloaded, suspension in droop); negative
 * travel is the hub below static (tyre squashed, corner loaded, suspension
 * compressed).
 *
 * The scene keeps the chassis at static ride height: only pitch and roll are
 * drawn, because the payload carries no heave channel. With the body fixed, the
 * wheel has to be drawn at its travel relative to the arch, which is the
 * direction the suspension actually moves: a compressed corner tucks its wheel
 * up into the arch and a drooping corner hangs it down. Drawing z_u itself
 * instead, in the ground frame, would drop the loaded wheel while the body stood
 * still, and at x8 that drawn gap would open by 8 mm for every 1 mm of real
 * compression, which contradicts the compression the panel is showing.
 *
 * So the sign is flipped against the channel: negative travel, the loaded
 * corner, draws the wheel up.
 */
export function hubY(travelMm: number, exaggeration: number): number {
  return HUB_REST_Y - (travelMm / 1000) * exaggeration;
}

/**
 * Body rotation in the scene, in radians, as [x, y, z].
 *
 * Pitch: solver `pitch_deg` is positive nose up, and the nose sits at -Z, so a
 * positive rotation about X lifts it. Sign kept.
 *
 * Roll: solver `roll_deg` is positive with the right side down. Measured on the
 * fixture lap at its roll peak (+0.653 deg) the right front corner carried
 * 3384 N against 1805 N on the left front, and a loaded outer corner is the side
 * the body leans onto. A positive rotation about Z lifts the +X side, which is
 * the car's right, so the drawing takes the opposite sign.
 */
export function bodyRotationRad(pitchDeg: number, rollDeg: number): [number, number, number] {
  const rad = Math.PI / 180;
  return [pitchDeg * rad, 0, -rollDeg * rad];
}

/**
 * Wheel spin for one frame, in radians, about the scene's X axis.
 *
 * Forward is -Z. A positive rotation about X carries the top of the wheel toward
 * +Z, which is backwards, so a wheel rolling forward needs a negative X
 * rotation. Solver `wheel_speed_*_rads` is positive for forward rolling: drive
 * torque is positive and I_w * omega' = T_drive - T_brake - R_w * F_x. The
 * drawing therefore negates it.
 */
export function wheelSpinRad(wheelSpeedRads: number, deltaS: number): number {
  return -wheelSpeedRads * deltaS;
}
